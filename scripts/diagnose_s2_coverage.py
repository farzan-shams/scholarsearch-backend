
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx

from app.database import SessionLocal
from app.models.paper import Paper
from app.models.external_id import ExternalId
from app.ingestion.semantic_scholar_mapper import map_semantic_scholar_work

FIELDS = "paperId,title,abstract,year,venue,publicationVenue,externalIds,citationCount,openAccessPdf,authors"


def run(query: str):
    client = httpx.Client()
    response = client.get(
        "https://api.semanticscholar.org/graph/v1/paper/search/bulk",
        params={"query": query, "fields": FIELDS},
        timeout=30,
    )
    response.raise_for_status()
    results = response.json().get("data", [])[:100]

    has_doi = 0
    has_secondary = 0
    has_oa = 0
    sample_no_doi_titles = []

    for work in results:
        mapped = map_semantic_scholar_work(work)
        if mapped.doi:
            has_doi += 1
        if mapped.extra_external_ids:
            has_secondary += 1
        if mapped.oa_pdf_url:
            has_oa += 1
        if not mapped.doi and len(sample_no_doi_titles) < 5:
            sample_no_doi_titles.append(mapped.title)

    print(f"Semantic Scholar sample ({len(results)} records for {query!r}):")
    print(f"  has DOI:                      {has_doi}/{len(results)}")
    print(f"  has secondary ID (MAG/PMID):  {has_secondary}/{len(results)}")
    print(f"  has OA PDF:                   {has_oa}/{len(results)}")
    print(f"  sample titles with NO doi:    {sample_no_doi_titles}")

    db = SessionLocal()
    try:
        total_papers = db.query(Paper).count()
        with_doi = db.query(Paper).filter(Paper.doi.isnot(None)).count()
        with_secondary = db.query(ExternalId).filter(ExternalId.source.in_(["mag", "pmid"])).count()
        print(f"\nExisting corpus ({total_papers} papers):")
        print(f"  has DOI:                       {with_doi}/{total_papers}")
        print(f"  secondary ID rows (mag/pmid):  {with_secondary}")
    finally:
        db.close()


if __name__ == "__main__":
    run(sys.argv[1])