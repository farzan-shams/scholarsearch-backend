import os
import sys
import time
import argparse

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.models
from app.database import SessionLocal
from app.ingestion.semantic_scholar_mapper import map_semantic_scholar_work
from app.ingestion.ingest_core import ingest_canonical_work, link_citations_by_doi
from app.ingestion.mapper import extract_doi

load_dotenv()


S2_API_KEY = os.getenv("S2_API_KEY")

COMMIT_BATCH_SIZE = 50
FIELDS = "paperId,title,abstract,year,venue,publicationVenue,externalIds,citationCount,openAccessPdf,authors"


def fetch_page(query: str, token: str | None, client: httpx.Client) -> dict:
    params = {"query": query, "fields": FIELDS}
    if token:
        params["token"] = token
    headers = {"x-api-key": S2_API_KEY} if S2_API_KEY else {}

    backoff = [5, 15, 30]
    last_error = None
    for attempt in range(len(backoff) + 1):
        try:
            response = client.get(
                "https://api.semanticscholar.org/graph/v1/paper/search/bulk",
                params=params,
                headers=headers,
                timeout=30,
            )
            if response.status_code == 429 and attempt < len(backoff):
                wait = backoff[attempt]
                print(f"  [rate limited] waiting {wait}s...")
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPStatusError, httpx.TransportError) as e:
            last_error = e
            if attempt < len(backoff):
                wait = backoff[attempt]
                print(f"  [fetch error: {e}] retrying in {wait}s...")
                time.sleep(wait)
                continue

    raise last_error


REFERENCE_BATCH_SIZE = 100  


def fetch_references_batch(paper_ids: list[str], client: httpx.Client) -> dict[str, list[str]]:
    if not paper_ids:
        return {}

    headers = {"x-api-key": S2_API_KEY} if S2_API_KEY else {}
    backoff = [5, 15, 30]

    for attempt in range(len(backoff) + 1):
        try:
            response = client.post(
                "https://api.semanticscholar.org/graph/v1/paper/batch",
                params={"fields": "references.externalIds"},
                json={"ids": paper_ids},
                headers=headers,
                timeout=60,
            )
            if response.status_code == 429 and attempt < len(backoff):
                wait = backoff[attempt]
                print(f"    [rate limited on reference batch] waiting {wait}s...")
                time.sleep(wait)
                continue
            response.raise_for_status()
            results = response.json()
            break
        except (httpx.HTTPStatusError, httpx.TransportError) as e:
            if attempt < len(backoff):
                time.sleep(backoff[attempt])
                continue
            print(f"    [reference batch fetch failed: {e}] -- continuing without references for this batch")
            return {}
    else:
        return {}

    output: dict[str, list[str]] = {}
    for entry in results or []:
        if not entry:
            continue  
        pid = entry.get("paperId")
        if not pid:
            continue
        dois = []
        for ref in entry.get("references") or []:
            ref_doi = extract_doi((ref.get("externalIds") or {}).get("DOI"))
            if ref_doi:
                dois.append(ref_doi)
        output[pid] = dois

    return output


def flush_reference_batch(pending: list[tuple[str, object]], db, client: httpx.Client, debug_refs: bool) -> int:
    if not pending:
        return 0

    s2_ids = [pid for pid, _ in pending]
    refs_by_id = fetch_references_batch(s2_ids, client)

    total_added = 0
    for s2_id, paper in pending:
        title_preview = (paper.title or "")[:50]

        if s2_id not in refs_by_id:
            if debug_refs:
                print(f"    (debug) {title_preview!r}: NOT returned by batch endpoint (missing/not found)")
            continue

        dois = refs_by_id[s2_id]
        added = link_citations_by_doi(db, paper, dois) if dois else 0
        total_added += added
        if debug_refs:
            print(f"    (debug) {title_preview!r}: {len(dois)} reference(s) with a DOI, {added} linked locally")

    db.commit()
    return total_added


def run_ingestion(query: str, limit: int, debug_refs: bool = False, fetch_references: bool = True) -> None:
    db = SessionLocal()
    client = httpx.Client()

    token = None
    total_fetched = 0
    total_created = 0
    total_merged = 0
    total_skipped_no_oa = 0
    total_skipped_existing = 0
    total_malformed = 0
    total_citation_edges = 0
    pending_commits = 0
    pending_reference_fetches: list[tuple[str, object]] = []
    venue_cache: dict = {}

    print(f"Starting Semantic Scholar ingestion for query: {query!r} (limit: {limit})")
    if not S2_API_KEY:
        print("No S2_API_KEY set -- using shared unauthenticated rate limits, expect this to be slow.")
    print()

    try:
        while total_fetched < limit:
            try:
                page = fetch_page(query, token, client)
            except Exception as e:
                print(f"\n[FATAL] Giving up on this page after retries: {e}")
                print("Committing progress made so far and stopping.")
                break

            results = page.get("data", [])

            if not results:
                print("No more results from Semantic Scholar - stopping.")
                break

            for work in results:
                if total_fetched >= limit:
                    break
                total_fetched += 1

                title_preview = (work.get("title") or "(no title)")[:70]

                try:
                    mapped = map_semantic_scholar_work(work)
                    paper, action = ingest_canonical_work(db, mapped, venue_cache=venue_cache)
                except Exception as exc:
                    import traceback
                    traceback.print_exc()
                    total_malformed += 1
                    print(f"  [MALFORMED] {work.get('paperId')} - {exc}")
                    db.rollback()
                    continue

                if action == "created":
                    total_created += 1
                    pending_commits += 1
                    print(f"  [CREATED] {title_preview!r}")
                elif action.startswith("merged"):
                    total_merged += 1
                    pending_commits += 1
                    print(f"  [MERGED via {action.split(':', 1)[1]}] {title_preview!r}")
                elif action == "no_oa_pdf":
                    total_skipped_no_oa += 1
                elif action == "already_ingested":
                    total_skipped_existing += 1
                else:
                    total_malformed += 1
                    print(f"  [SKIP - {action}] {title_preview!r}")

                if fetch_references and paper is not None and (action == "created" or action.startswith("merged")):
                    s2_paper_id = work.get("paperId")
                    if s2_paper_id:
                        pending_reference_fetches.append((s2_paper_id, paper))

                if len(pending_reference_fetches) >= REFERENCE_BATCH_SIZE:
                    total_citation_edges += flush_reference_batch(pending_reference_fetches, db, client, debug_refs)
                    pending_reference_fetches = []
                    time.sleep(1.0)  

                if pending_commits >= COMMIT_BATCH_SIZE:
                    db.commit()
                    pending_commits = 0

            token = page.get("token")
            if not token:
                print("Reached the last page of results from Semantic Scholar.")
                break

            time.sleep(1.0) 

        if pending_reference_fetches:
            total_citation_edges += flush_reference_batch(pending_reference_fetches, db, client, debug_refs)
            pending_reference_fetches = []

        if pending_commits > 0:
            db.commit()

    finally:
        db.close()
        client.close()

    print()
    print("=== Ingestion summary ===")
    print(f"Total fetched:             {total_fetched}")
    print(f"Created (new papers):      {total_created}")
    print(f"Merged into existing:      {total_merged}")
    print(f"Skipped (no OA PDF):       {total_skipped_no_oa}")
    print(f"Skipped (already ingested):{total_skipped_existing}")
    print(f"Malformed (errored):       {total_malformed}")
    print(f"Citation edges linked:     {total_citation_edges}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest papers from Semantic Scholar by search query.")
    parser.add_argument("query", help="Search query, e.g. 'machine learning'")
    parser.add_argument("--limit", type=int, default=200, help="Max number of papers to ingest (default: 200)")
    parser.add_argument("--debug-refs", action="store_true", help="Print how many references were extracted per paper")
    parser.add_argument(
        "--no-fetch-references", action="store_true",
        help="Skip the per-paper reference fetch entirely (faster, no citation-graph coverage from this run)",
    )
    args = parser.parse_args()

    run_ingestion(args.query, args.limit, args.debug_refs, fetch_references=not args.no_fetch_references)