import difflib
import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.external_id import ExternalId
from app.models.author import Author
from app.models.paper_author import PaperAuthor
from app.ingestion.canonical import CanonicalWork, CanonicalAuthor

TITLE_SIMILARITY_THRESHOLD = 0.85
YEAR_TOLERANCE = 1
FUZZY_CANDIDATE_LIMIT = 5


def normalize_title(title: str) -> str:
    
    return re.sub(r"[^a-z0-9\s]", "", title.lower())


def _extract_surname(display_name: str | None) -> str | None:
    if not display_name:
        return None
    parts = display_name.strip().split()
    return parts[-1].lower() if parts else None


def _first_author_surname_from_canonical(authors: list[CanonicalAuthor]) -> str | None:
    if not authors:
        return None
    first = min(authors, key=lambda a: a.order)
    return _extract_surname(first.display_name)


def _first_author_surname_for_existing_paper(db: Session, paper_id) -> str | None:
    row = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id == paper_id)
        .order_by(PaperAuthor.author_order.asc())
        .first()
    )
    return _extract_surname(row[0]) if row else None


def resolve_existing_paper(
    db: Session,
    work: CanonicalWork,
    exclude_paper_id=None,
) -> tuple[Paper | None, str]:
    
    if work.external_id:
        q = db.query(ExternalId).filter(
            ExternalId.source == work.source, ExternalId.external_id == work.external_id
        )
        if exclude_paper_id is not None:
            q = q.filter(ExternalId.paper_id != exclude_paper_id)
        existing = q.first()
        if existing:
            return existing.paper, "exact_source_id"

    if work.doi:
        q = db.query(Paper).filter(func.lower(Paper.doi) == work.doi.lower())
        if exclude_paper_id is not None:
            q = q.filter(Paper.id != exclude_paper_id)
        existing_paper = q.first()
        if existing_paper:
            return existing_paper, "doi"

    for id_type, id_value in work.extra_external_ids.items():
        q = db.query(ExternalId).filter(
            ExternalId.source == id_type, ExternalId.external_id == id_value
        )
        if exclude_paper_id is not None:
            q = q.filter(ExternalId.paper_id != exclude_paper_id)
        existing = q.first()
        if existing:
            return existing.paper, f"secondary_id:{id_type}"

    if work.title and not work.doi:
        normalized = normalize_title(work.title)
        q = db.query(Paper).filter(Paper.normalized_title.op("%")(normalized))
        if exclude_paper_id is not None:
            q = q.filter(Paper.id != exclude_paper_id)
        candidates = (
            q.order_by(func.similarity(Paper.normalized_title, normalized).desc())
            .limit(FUZZY_CANDIDATE_LIMIT)
            .all()
        )

        incoming_surname = _first_author_surname_from_canonical(work.authors)

        for candidate in candidates:
            title_sim = difflib.SequenceMatcher(
                None, normalized, candidate.normalized_title or ""
            ).ratio()
            if title_sim < TITLE_SIMILARITY_THRESHOLD:
                continue

            if work.year and candidate.year and abs(work.year - candidate.year) > YEAR_TOLERANCE:
                continue

            candidate_surname = _first_author_surname_for_existing_paper(db, candidate.id)
            if incoming_surname and candidate_surname and incoming_surname != candidate_surname:
                continue

            return candidate, "fuzzy_title"

    return None, "no_match"