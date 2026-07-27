import uuid

from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.citation import Citation
from app.search.builders import PAPER_RESULT_EAGER_LOAD


def get_references(db: Session, paper_id: uuid.UUID, limit: int = 100) -> list[Paper]:
    return (
        db.query(Paper)
        .join(Citation, Citation.cited_paper_id == Paper.id)
        .filter(Citation.citing_paper_id == paper_id)
        .order_by(Paper.citation_count.desc().nullslast())
        .options(*PAPER_RESULT_EAGER_LOAD)
        .limit(limit)
        .all()
    )


def get_cited_by(db: Session, paper_id: uuid.UUID, limit: int = 100) -> list[Paper]:
    return (
        db.query(Paper)
        .join(Citation, Citation.citing_paper_id == Paper.id)
        .filter(Citation.cited_paper_id == paper_id)
        .order_by(Paper.citation_count.desc().nullslast())
        .options(*PAPER_RESULT_EAGER_LOAD)
        .limit(limit)
        .all()
    )