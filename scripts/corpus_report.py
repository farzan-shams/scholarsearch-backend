"""
Read-only corpus health snapshot for Phase 5E validation. Safe to run while
ingestion is in progress -- numbers are just a point-in-time snapshot, not a
final tally, if something is still writing.

Usage:
    python -m scripts.corpus_report
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, distinct

from app.database import SessionLocal
from app.models.paper import Paper
from app.models.author import Author
from app.models.institution import Institution
from app.models.external_id import ExternalId
from app.models.oa_location import OaLocation
from app.models.citation import Citation

ORIGIN_SOURCES = ["openalex", "semantic_scholar", "kaggle_arxiv"]


def run():
    db = SessionLocal()
    try:
        total_papers = db.query(Paper).count()
        total_authors = db.query(Author).count()
        total_institutions = db.query(Institution).count()
        total_citations = db.query(Citation).count()

        print("=== Corpus snapshot ===")
        print(f"Total papers:         {total_papers}")
        print(f"Total authors:        {total_authors}")
        print(f"Total institutions:   {total_institutions}")
        print(f"Total citation edges: {total_citations}")

        print("\n=== Papers per origin source ===")
        for source in ORIGIN_SOURCES:
            count = (
                db.query(func.count(distinct(ExternalId.paper_id)))
                .filter(ExternalId.source == source)
                .scalar()
            )
            print(f"  {source:20s}: {count}")

        print("\n=== Cross-source coverage (real signal of resolver merges working) ===")
        two_plus = (
            db.query(ExternalId.paper_id)
            .filter(ExternalId.source.in_(ORIGIN_SOURCES))
            .group_by(ExternalId.paper_id)
            .having(func.count(distinct(ExternalId.source)) >= 2)
            .count()
        )
        all_three = (
            db.query(ExternalId.paper_id)
            .filter(ExternalId.source.in_(ORIGIN_SOURCES))
            .group_by(ExternalId.paper_id)
            .having(func.count(distinct(ExternalId.source)) == 3)
            .count()
        )
        print(f"  Papers with 2+ origin sources: {two_plus}")
        print(f"  Papers with all 3 origin sources: {all_three}")

        print("\n=== OA coverage ===")
        with_oa = db.query(func.count(distinct(OaLocation.paper_id))).scalar()
        pct = (100 * with_oa / total_papers) if total_papers else 0
        print(f"  Papers with at least one OA location: {with_oa} / {total_papers} ({pct:.1f}%)")

        print("\n=== Exact-duplicate-title check (dedupe.py relevance check) ===")
        dup_rows = (
            db.query(Paper.normalized_title, func.count(Paper.id))
            .group_by(Paper.normalized_title)
            .having(func.count(Paper.id) > 1)
            .order_by(func.count(Paper.id).desc())
            .limit(20)
            .all()
        )
        print(f"  Groups of papers sharing an identical normalized_title: {len(dup_rows)} (showing up to 20)")
        for title, count in dup_rows:
            print(f"    {count}x  {title[:80]!r}")

    finally:
        db.close()


if __name__ == "__main__":
    run()