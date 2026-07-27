
import argparse
import random

from app.database import SessionLocal
from app.models.paper import Paper
from app.models.author import Author
from app.models.paper_author import PaperAuthor
from app.ingestion.canonical import CanonicalWork, CanonicalAuthor
from app.ingestion.resolver import resolve_existing_paper


def _first_author_display_name(db, paper_id) -> str | None:
    row = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id == paper_id)
        .order_by(PaperAuthor.author_order.asc())
        .first()
    )
    return row[0] if row else None


def _build_synthetic_work(db, paper: Paper, include_doi: bool) -> CanonicalWork:
    first_author_name = _first_author_display_name(db, paper.id)
    authors = (
        [CanonicalAuthor(display_name=first_author_name, orcid=None, order=1, institutions=[])]
        if first_author_name
        else []
    )
    return CanonicalWork(
        source="dry_run_synthetic",
        external_id=None,
        title=paper.title,
        abstract=None,
        year=paper.year,
        doi=paper.doi if include_doi else None,
        citation_count=None,
        venue_name=None,
        venue_type=None,
        authors=authors,
        referenced_works=[],
        oa_pdf_url=None,
        extra_external_ids={},
    )


def run(sample_size: int | None):
    db = SessionLocal()
    try:
        papers = db.query(Paper).all()
        if sample_size and sample_size < len(papers):
            papers = random.sample(papers, sample_size)

        print(f"Checking {len(papers)} papers...\n")

        doi_false_positives = 0
        for paper in papers:
            if not paper.doi:
                continue
            work = _build_synthetic_work(db, paper, include_doi=True)
            matched, reason = resolve_existing_paper(db, work, exclude_paper_id=paper.id)
            if matched is not None and reason == "doi":
                doi_false_positives += 1
                print(f"[DOI DUPLICATE] {paper.title!r} shares a DOI with {matched.title!r}")

        print(f"\nDOI check: {doi_false_positives} existing duplicate(s) found.\n")

        fuzzy_false_positives = 0
        for paper in papers:
            work = _build_synthetic_work(db, paper, include_doi=False)
            matched, reason = resolve_existing_paper(db, work, exclude_paper_id=paper.id)
            if matched is not None and reason == "fuzzy_title":
                fuzzy_false_positives += 1
                print(
                    f"[POSSIBLE FALSE POSITIVE] {paper.title!r} (year {paper.year}) "
                    f"matched to {matched.title!r} (year {matched.year})"
                )

        print(f"\nFuzzy-title check: {fuzzy_false_positives} possible false positive(s) "
              f"out of {len(papers)} papers checked.")

        if fuzzy_false_positives > 0:
            print("\nReview the flagged pairs above manually. If any are genuinely different "
                  "papers, tighten TITLE_SIMILARITY_THRESHOLD or the author-surname check in "
                  "resolver.py before this is used on live writes.")
        else:
            print("\nNo false positives found on this pass. Still recommend a manual skim of "
                  "a few genuinely similar-titled papers (surveys, follow-up papers, etc.) "
                  "before enabling this on real writes.")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=None, help="Test a random sample instead of the full corpus")
    args = parser.parse_args()
    run(sample_size=args.sample)