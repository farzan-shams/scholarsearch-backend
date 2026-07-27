import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.search.schemas import SearchResultOut
from app.search.builders import build_search_result
from app.citations import service

router = APIRouter(tags=["citations"])


def _parse_paper_id(paper_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(paper_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid paper ID format.")


@router.get("/papers/{paper_id}/references", response_model=list[SearchResultOut])
def get_paper_references(
    paper_id: str,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    parsed_id = _parse_paper_id(paper_id)
    papers = service.get_references(db, parsed_id, limit=limit)
    return [build_search_result(p, score=None) for p in papers]


@router.get("/papers/{paper_id}/cited-by", response_model=list[SearchResultOut])
def get_paper_cited_by(
    paper_id: str,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    parsed_id = _parse_paper_id(paper_id)
    papers = service.get_cited_by(db, parsed_id, limit=limit)
    return [build_search_result(p, score=None) for p in papers]