"""
Read-only diagnostic (no writes, no DB). Checks whether Semantic Scholar's
/paper/search/bulk endpoint actually honors the nested `references.externalIds`
field request -- and if so, how many references in a sample carry a usable DOI.

Usage:
    python -m scripts.diagnose_s2_references "quantum computing"
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import time

import httpx

FIELDS = "paperId,title,references.externalIds"


def _fetch(query: str) -> dict:
    client = httpx.Client()
    backoff = [5, 15, 30]
    last_error = None
    for attempt in range(len(backoff) + 1):
        try:
            response = client.get(
                "https://api.semanticscholar.org/graph/v1/paper/search/bulk",
                params={"query": query, "fields": FIELDS},
                timeout=30,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPStatusError, httpx.TransportError) as e:
            last_error = e
            if attempt < len(backoff):
                wait = backoff[attempt]
                print(f"  [error: {e}] retrying in {wait}s... (attempt {attempt + 1}/{len(backoff) + 1})")
                time.sleep(wait)
    raise last_error


def run(query: str):
    data = _fetch(query)
    results = data.get("data", [])[:10]

    for work in results:
        print(f"\n{work.get('title')!r}")
        if "references" not in work:
            print("  'references' key MISSING from response entirely -- field not honored by this endpoint")
            continue

        refs = work.get("references")
        if refs is None:
            print("  'references' key present but null")
            continue

        print(f"  references field present, {len(refs)} entries")
        dois_found = sum(1 for r in refs if (r.get("externalIds") or {}).get("DOI"))
        print(f"  of which have a DOI: {dois_found}")
        if refs:
            print(f"  sample entry: {refs[0]}")


if __name__ == "__main__":
    run(sys.argv[1])