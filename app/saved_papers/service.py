import uuid

from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.saved_paper import SavedPaper
from app.search.builders import PAPER_RESULT_EAGER_LOAD


def is_saved(db: Session, user_id: uuid.UUID, paper_id: uuid.UUID) -> bool:
    return (
        db.query(SavedPaper)
        .filter(SavedPaper.user_id == user_id, SavedPaper.paper_id == paper_id)
        .first()
        is not None
    )


def save_paper(db: Session, user_id: uuid.UUID, paper_id: uuid.UUID) -> None:
    if is_saved(db, user_id, paper_id):
        return  # idempotent: already saved, no-op

    link = SavedPaper(user_id=user_id, paper_id=paper_id)
    db.add(link)
    db.commit()


def unsave_paper(db: Session, user_id: uuid.UUID, paper_id: uuid.UUID) -> None:
    db.query(SavedPaper).filter(
        SavedPaper.user_id == user_id, SavedPaper.paper_id == paper_id
    ).delete()
    db.commit()


def count_saved_papers(db: Session, user_id: uuid.UUID) -> int:
    return db.query(SavedPaper).filter(SavedPaper.user_id == user_id).count()


def get_saved_papers(
    db: Session, user_id: uuid.UUID, limit: int, offset: int
) -> list[Paper]:
    rows = (
        db.query(Paper)
        .join(SavedPaper, SavedPaper.paper_id == Paper.id)
        .filter(SavedPaper.user_id == user_id)
        .order_by(SavedPaper.created_at.desc())
        .options(*PAPER_RESULT_EAGER_LOAD)
        .offset(offset)
        .limit(limit)
        .all()
    )
    return rows

def get_saved_paper_ids(db: Session, user_id: uuid.UUID) -> list[str]:
    rows = db.query(SavedPaper.paper_id).filter(SavedPaper.user_id == user_id).all()
    return [str(row[0]) for row in rows]