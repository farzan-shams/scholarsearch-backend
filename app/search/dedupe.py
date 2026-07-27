import re

from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.author import Author
from app.models.paper_author import PaperAuthor

_PUNCTUATION_RE = re.compile(r"[^a-z0-9\s]")
_WHITESPACE_RE = re.compile(r"\s+")

YEAR_TOLERANCE = 1


def normalize_title(title: str) -> str:
    lowered = title.lower()
    no_punct = _PUNCTUATION_RE.sub(" ", lowered)
    collapsed = _WHITESPACE_RE.sub(" ", no_punct).strip()
    return collapsed


def _extract_surname(display_name: str | None) -> str | None:
    if not display_name:
        return None
    parts = display_name.strip().split()
    return parts[-1].lower() if parts else None


def _first_author_surname(db: Session, paper_id) -> str | None:
    row = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id == paper_id)
        .order_by(PaperAuthor.author_order.asc())
        .first()
    )
    return _extract_surname(row[0]) if row else None


def dedupe_results(db: Session, results: list[tuple[Paper, float | None]]) -> list[tuple[Paper, float | None]]:
    
    seen: list[tuple[str, int | None, str | None]] = []
    deduped = []

    for paper, score in results:
        key = normalize_title(paper.title)
        year = paper.year
        surname = _first_author_surname(db, paper.id)

        is_duplicate = False
        for seen_key, seen_year, seen_surname in seen:
            if key != seen_key:
                continue
            if year and seen_year and abs(year - seen_year) > YEAR_TOLERANCE:
                continue
            if surname and seen_surname and surname != seen_surname:
                continue
            is_duplicate = True
            break

        if is_duplicate:
            continue

        seen.append((key, year, surname))
        deduped.append((paper, score))

    return deduped