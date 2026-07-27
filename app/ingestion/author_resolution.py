from sqlalchemy.orm import Session
from sqlalchemy import text

from app.models.author import Author
from app.models.paper_author import PaperAuthor


def get_or_create_author_with_corroboration(
    db: Session,
    display_name: str,
    orcid: str | None,
    co_author_names: list[str],
) -> Author:
    
    if orcid:
        existing = db.query(Author).filter(Author.orcid == orcid).first()
        if existing:
            return existing
        
    db.execute(text("SELECT pg_advisory_lock(hashtext(:name)::bigint)"), {"name": display_name})

    try:
        name_matches = db.query(Author).filter(Author.display_name == display_name).all()

        for candidate in name_matches:
            if _shares_a_coauthor(db, candidate.id, co_author_names):
                return candidate
            
        new_author = Author(display_name=display_name, orcid=orcid)
        db.add(new_author)
        db.flush()
        return new_author
    finally:
        db.execute(text("SELECT pg_advisory_unlock(hashtext(:name)::bigint)"), {"name": display_name})


def _shares_a_coauthor(db: Session, existing_author_id, co_author_names: list[str]) -> bool:
    if not co_author_names:
        return False

    papers_with_existing_author = db.query(PaperAuthor.paper_id).filter(
        PaperAuthor.author_id == existing_author_id
    )

    rows = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id.in_(papers_with_existing_author))
        .filter(Author.id != existing_author_id)
        .all()
    )
    existing_coauthor_names = {name for (name,) in rows}

    return bool(existing_coauthor_names.intersection(co_author_names))