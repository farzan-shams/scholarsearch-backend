

import os
import time

import httpx
from sqlalchemy import select

from app.database import SessionLocal
from app.models.paper import Paper
from app.models.oa_location import OaLocation
from app.models.external_id import ExternalId
from app.ingestion.mapper import map_openalex_work

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY")
OPENALEX_MAILTO = os.getenv("OPENALEX_MAILTO")

BATCH_SIZE = 100
COMMIT_BATCH_SIZE = 500
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = [2, 4, 8]


def fetch_works_batch(openalex_ids: list[str]) -> list[dict]:
    
    ids_filter = "|".join(oid.rsplit("/", 1)[-1] for oid in openalex_ids)
    params = {
        "filter": f"openalex_id:{ids_filter}",
        "per-page": BATCH_SIZE,
    }
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY
    if OPENALEX_MAILTO:
        params["mailto"] = OPENALEX_MAILTO

    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            with httpx.Client(timeout=30) as client:
                response = client.get("https://api.openalex.org/works", params=params)
                response.raise_for_status()
                return response.json().get("results", [])
        except (httpx.HTTPError, httpx.TransportError) as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                wait = RETRY_BACKOFF_SECONDS[attempt]
                print(f"  [retry] fetch failed ({e}), retrying in {wait}s...")
                time.sleep(wait)

    raise last_error


def run():
    db = SessionLocal()
    total_checked = 0
    total_added = 0
    total_skipped_no_pdf = 0

    try:
        subquery = select(OaLocation.paper_id)
        rows = (
            db.query(Paper.id, ExternalId.external_id)
            .join(ExternalId, ExternalId.paper_id == Paper.id)
            .filter(ExternalId.source == "openalex")
            .filter(~Paper.id.in_(subquery))
            .all()
        )

        print(f"Found {len(rows)} papers without an oa_location to check.")

        paper_id_by_external_id = {external_id: paper_id for paper_id, external_id in rows}
        all_external_ids = list(paper_id_by_external_id.keys())

        for i in range(0, len(all_external_ids), BATCH_SIZE):
            batch_ids = all_external_ids[i : i + BATCH_SIZE]

            try:
                works = fetch_works_batch(batch_ids)
            except Exception as e:
                print(f"  [error] batch {i // BATCH_SIZE} failed after retries: {e} — skipping batch, continuing.")
                continue

            for work in works:
                total_checked += 1
                mapped = map_openalex_work(work)
                paper_id = paper_id_by_external_id.get(mapped["external_id"])
                if paper_id is None:
                    continue

                if mapped.get("oa_pdf_url"):
                    db.add(OaLocation(
                        paper_id=paper_id,
                        pdf_url=mapped["oa_pdf_url"],
                        source="openalex_best_oa_location",
                    ))
                    total_added += 1
                else:
                    total_skipped_no_pdf += 1

            if total_checked % COMMIT_BATCH_SIZE < BATCH_SIZE:
                db.commit()

            print(f"  processed {min(i + BATCH_SIZE, len(all_external_ids))}/{len(all_external_ids)} "
                  f"— {total_added} OA locations added so far")

        db.commit()

    finally:
        db.close()

    print(f"\nDone. Checked {total_checked} papers, added {total_added} OA locations, "
          f"{total_skipped_no_pdf} had no open-access PDF available.")


if __name__ == "__main__":
    run()