import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.paper import Paper
from app.auth.dependencies import get_current_user
from app.search.schemas import SearchResponseOut
from app.search.builders import build_search_result
from app.saved_papers import service

router = APIRouter(tags=["saved_papers"])


def _parse_paper_id(paper_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(paper_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid paper ID format.")


@router.post("/papers/{paper_id}/save")
def save_paper(
    paper_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    parsed_id = _parse_paper_id(paper_id)

    if db.query(Paper).filter(Paper.id == parsed_id).first() is None:
        raise HTTPException(status_code=404, detail="Paper not found.")

    service.save_paper(db, current_user.id, parsed_id)
    return {"status": "saved"}


@router.delete("/papers/{paper_id}/save")
def unsave_paper(
    paper_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    parsed_id = _parse_paper_id(paper_id)
    service.unsave_paper(db, current_user.id, parsed_id)
    return {"status": "unsaved"}

@router.get("/me/saved-paper-ids", response_model=list[str])
def list_saved_paper_ids(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.get_saved_paper_ids(db, current_user.id)

@router.get("/me/saved-papers", response_model=SearchResponseOut)
def list_saved_papers(
    limit: int = Query(20, ge=1, le=100),
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    offset = (page - 1) * limit

    total = service.count_saved_papers(db, current_user.id)
    papers = service.get_saved_papers(db, current_user.id, limit=limit, offset=offset)

    output_results = [build_search_result(paper) for paper in papers]
    total_pages = max(1, -(-total // limit))

    return SearchResponseOut(
        query="",
        page=page,
        total_results=total,
        total_pages=total_pages,
        results=output_results,
    )