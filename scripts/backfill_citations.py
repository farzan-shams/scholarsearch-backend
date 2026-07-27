import os
import sys
import time
import uuid
import argparse

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.models
from app.database import SessionLocal
from app.models.paper import Paper
from app.models.external_id import ExternalId
from app.ingestion.ingest import link_citations_bulk

load_dotenv()

API_KEY = os.getenv("OPENALEX_API_KEY")
MAILTO = os.getenv("OPENALEX_MAILTO", "your_email_here@example.com")

BATCH_SIZE = 100
COMMIT_BATCH_SIZE = 100


def strip_openalex_prefix(external_id: str) -> str:
    prefix = "https://openalex.org/"
    if external_id.startswith(prefix):
        return external_id[len(prefix):]
    return external_id


def fetch_works_batch(bare_ids: list[str], client: httpx.Client) -> list[dict]:
    id_filter = "|".join(bare_ids)
    params = {
        "filter": f"openalex_id:{id_filter}",
        "per_page": BATCH_SIZE,
        "api_key": API_KEY,
        "mailto": MAILTO,
    }
    response = client.get("https://api.openalex.org/works", params=params, timeout=30)
    response.raise_for_status()
    return response.json().get("results", [])


def run_backfill(limit: int | None) -> None:
    if not API_KEY:
        raise RuntimeError("OPENALEX_API_KEY not set in .env — add it before running this script.")

    db = SessionLocal()

    print("Loading external ID map for all papers currently in the database...")
    external_id_map: dict[str, uuid.UUID] = {
        row.external_id: row.paper_id
        for row in db.query(ExternalId).filter(ExternalId.source == "openalex").all()
    }
    print(f"Loaded {len(external_id_map)} OpenAlex external IDs.")

    query = db.query(Paper)
    if limit:
        query = query.limit(limit)

    papers = query.all()
    total_to_process = len(papers)
    print(f"Found {total_to_process} papers to process for citations.")

    if total_to_process == 0:
        print("Nothing to do.")
        db.close()
        return

    paper_by_bare_id: dict[str, Paper] = {}
    for paper in papers:
        ext_id = (
            db.query(ExternalId)
            .filter(ExternalId.paper_id == paper.id, ExternalId.source == "openalex")
            .first()
        )
        if ext_id is None:
            continue
        bare_id = strip_openalex_prefix(ext_id.external_id)
        paper_by_bare_id[bare_id] = paper

    bare_ids = list(paper_by_bare_id.keys())
    print(f"{len(bare_ids)} of those have a usable OpenAlex external_id.")

    total_processed = 0
    total_citations_added = 0
    total_not_found = 0

    with httpx.Client() as client:
        for i in range(0, len(bare_ids), BATCH_SIZE):
            batch = bare_ids[i:i + BATCH_SIZE]
            batch_num = i // BATCH_SIZE + 1
            total_batches = -(-len(bare_ids) // BATCH_SIZE)
            print(f"Fetching batch {batch_num} of {total_batches} ({len(batch)} papers)...")

            try:
                works = fetch_works_batch(batch, client)
            except httpx.HTTPStatusError as exc:
                print(f"  [BATCH FAILED] {exc} - skipping this batch")
                continue

            found_ids_in_batch = set()
            for work in works:
                work_bare_id = strip_openalex_prefix(work.get("id", ""))
                found_ids_in_batch.add(work_bare_id)
                paper = paper_by_bare_id.get(work_bare_id)
                if paper is None:
                    continue

                referenced_works = work.get("referenced_works") or []

                try:
                    added = link_citations_bulk(db, paper.id, referenced_works, external_id_map)
                    total_citations_added += added
                    total_processed += 1
                except Exception as exc:
                    print(f"  [ERROR] {work_bare_id}: {exc}")
                    db.rollback()
                    continue

                if total_processed % COMMIT_BATCH_SIZE == 0:
                    db.commit()
                    print(f"  ...committed at {total_processed} papers processed, "
                          f"{total_citations_added} citation edges added so far")

            missing_in_batch = set(batch) - found_ids_in_batch
            total_not_found += len(missing_in_batch)

            db.commit()
            time.sleep(0.2)

    db.close()

    print()
    print("=== Citation backfill summary ===")
    print(f"Total papers targeted:       {total_to_process}")
    print(f"Successfully processed:      {total_processed}")
    print(f"Citation edges added:        {total_citations_added}")
    print(f"Not found in OpenAlex:       {total_not_found}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Max number of papers to process in this run (omit for all)"
    )
    args = parser.parse_args()
    run_backfill(args.limit)