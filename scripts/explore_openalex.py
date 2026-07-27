import os
import json
import httpx
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("OPENALEX_API_KEY")
if not API_KEY:
    raise RuntimeError(
        "OPENALEX_API_KEY not found in .env"
    )

url = "https://api.openalex.org/works"
params = {
    "filter": "title.search:attention is all you need",
    "per_page": 5,
    "api_key": API_KEY,
    "mailto": "farzanshams117@gmail.com", 
}

response = httpx.get(url, params=params, timeout=10)
response.raise_for_status()
 
data = response.json()
 
print("=== Top-level response keys ===")
print(list(data.keys()))
print()
 
print("=== meta block (pagination info) ===")
print(json.dumps(data["meta"], indent=2))
print()
 
work = data["results"][0]

print("=== All results returned, for comparison (title / year / citations) ===")
for w in data["results"]:
    print(f"  - {w.get('title')!r} | year={w.get('publication_year')} | cited_by={w.get('cited_by_count')}")
print()
print("(Using the FIRST result below for detailed inspection - check above that")
print(" it's actually the paper you expect, not a loosely-related full-text match)")
print()
 
print("=== All top-level fields on this Work object ===")
print(list(work.keys()))
print()
 
print("=== Key fields we actually care about for our schema ===")
print("id:", work.get("id"))
print("title:", work.get("title"))
print("doi:", work.get("doi"))
print("publication_year:", work.get("publication_year"))
print("cited_by_count:", work.get("cited_by_count"))
print()
 
print("=== authorships (first 2 entries, full detail) ===")
print(json.dumps(work.get("authorships", [])[:2], indent=2))
print()
 
print("=== primary_location (venue lives in here) ===")
print(json.dumps(work.get("primary_location"), indent=2))
print()
 
print("=== abstract_inverted_index (first 15 word entries only) ===")
abstract_idx = work.get("abstract_inverted_index") or {}
preview = dict(list(abstract_idx.items())[:15])
print(json.dumps(preview, indent=2))

with open("scripts/sample_openalex_response.json", "w") as f:
    json.dump(work, f, indent=2)
print()
print("Full raw response saved to scripts/sample_openalex_response.json")