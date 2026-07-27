import os
import sys
import time
import argparse

import httpx
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.models
from app.database import SessionLocal
from app.ingestion.ingest import ingest_work

load_dotenv()

API_KEY = os.getenv("OPENALEX_API_KEY")
MAILTO = os.getenv("OPENALEX_MAILTO", "farzanshams117@gmail.com")

PER_PAGE = 100
COMMIT_BATCH_SIZE = 50

def fetch_works_page(query:str, cursor: str, client: httpx.Client) -> dict:

    params = {
        "filter": f"title.search:{query}",
        "per_page": PER_PAGE,
        "cursor": cursor,
        "api_key": API_KEY,
        "mailto": MAILTO,
    }
    response = client.get("https://api.openalex.org/works", params=params, timeout=30)
    response.raise_for_status()
    return response.json()

def run_ingestion(query: str, limit: int) -> None:
    
    if not API_KEY:
        raise RuntimeError("OPENALEX_API_KEY not in .env")
    
    db = SessionLocal()
    client = httpx.Client()

    cursor = "*"
    total_fetched = 0
    total_inserted = 0
    total_skipped = 0
    total_malformed = 0
    pending_commits = 0

    print(f"Starting ingestion for query: {query!r} (limit: {limit})")
    print()

    try:
        while total_fetched < limit:
            page = fetch_works_page(query, cursor, client)
            results = page.get("results", [])

            if not results:
                print("No more results from OpenAlex - stopping.")
                break
            
            for work in results:
                if total_fetched >= limit:
                    break
                total_fetched += 1

                title_preview = (work.get("title") or "(no title)")[:70]
                year = work.get("publication_year")
                oa_id = work.get("id")

                if not oa_id or not work.get("title"):
                    total_malformed += 1
                    print(f"  [MALFORMED - missing id/title, skipped] {oa_id}")
                    continue

                try:
                    paper = ingest_work(db, work)
                except Exception as exc:
                    import traceback
                    traceback.print_exc()
                    total_malformed += 1
                    print(f"  [MALFORMED] {oa_id} - {exc}")
                    db.rollback()
                    continue

                if paper is None:
                    total_skipped += 1
                    print(f"  [SKIP - already ingested] {title_preview!r} ({year})")
                else:
                    total_inserted += 1
                    pending_commits += 1
                    print(f"  [INSERTED] {title_preview!r} ({year}) - {oa_id}")
                
                if pending_commits >= COMMIT_BATCH_SIZE:
                    db.commit()
                    pending_commits = 0

            next_cursor = page.get("meta", {}).get("next_cursor")
            if not next_cursor:
                print("Reached the last page of results from OpenAlex.")
                break
            cursor = next_cursor

            time.sleep(0.2)
        
        if pending_commits > 0:
            db.commit()

    finally:
        db.close()
        client.close()
    
    print()
    print("=== Ingestion summary ===")
    print(f"Total fetched from OpenAlex: {total_fetched}")
    print(f"Inserted (new papers):       {total_inserted}")
    print(f"Skipped (already existed):   {total_skipped}")
    print(f"Malformed (errored, logged): {total_malformed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest papers from OpenAlex by titel search.")
    parser.add_argument("query", help="Search query, e.g. 'machine learning'")
    parser.add_argument("--limit", type=int, default=200, help="Max number of papers to ingest(default: 200)")
    args = parser.parse_args()

    run_ingestion(args.query, args.limit)
                

