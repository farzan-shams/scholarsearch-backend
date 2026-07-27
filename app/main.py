import uuid

from fastapi import FastAPI, Depends, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import re
import httpx
from fastapi.responses import Response

from app.database import get_db
from app.models.paper import Paper
from app.models.oa_location import OaLocation
from app.papers.figures import extract_figures_from_pdf
from app.search.service import search_papers, suggest_titles, count_papers
from app.search.dedupe import dedupe_results
from app.search.schemas import SearchResponseOut, SuggestionOut, SearchResultOut, SearchFacetsOut
from app.search.builders import build_search_result, PAPER_RESULT_EAGER_LOAD
from app.search.service import get_search_facets
from app.auth.router import router as auth_router
from app.saved_papers.router import router as saved_papers_router
from app.citations.router import router as citations_router


app = FastAPI(
    title="ScholarSearch API",
    description="Search engine for academic papers.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(saved_papers_router)
app.include_router(citations_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/search", response_model=SearchResponseOut)
def search(
    q: str | None = Query(None, min_length=1, description="Search query text. Omit for browse mode (requires sort_by=citations)."),
    year_min: int | None = Query(None, description="Only include papers published in or after this year"),
    year_max: int | None = Query(None, description="Only include papers published in or before this year"),
    has_doi: bool | None = Query(None, description="Filter by whether the paper has a DOI"),
    min_citations: int | None = Query(None, ge=0, description="Only include papers with atleast this many citations"),
    venue: str | None = Query(None, description="Filter by venue name (partial, case-insensitive match)"),
    sort_by: str = Query("relevance", pattern="^(relevance|citations|recency)$"),
    dedupe: bool = Query(True, description="Collapse near-identical duplicate titles in the results"),
    limit: int = Query(20, ge=1, le=100, description="Max number of results to return"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    db: Session = Depends(get_db),
):
    
    if q is None and sort_by not in ("citations", "recency"):
        raise HTTPException(
            status_code=400,
            detail="Omitting q (browse mode) requires sort_by=citations or sort_by=recency, since there is no text relevance to sort by.",
        )

    offset = (page - 1) * limit

    total = count_papers(
        db,
        query_text = q,
        year_min = year_min,
        year_max = year_max,
        has_doi = has_doi,
        min_citations = min_citations,
        venue = venue,
    )

    results = search_papers(
        db, 
        query_text = q,
        year_min = year_min,
        year_max = year_max,
        has_doi = has_doi,
        min_citations=min_citations,
        venue=venue,
        sort_by=sort_by,
        limit = limit,
        offset = offset,
    )

    if dedupe:
        results = dedupe_results(db, results)

    output_results = [build_search_result(paper, score) for paper, score in results]
    total_pages = max(1, -(-total // limit))

    return SearchResponseOut(
        query = q if q is not None else "",
        page = page,
        total_results = total,
        total_pages = total_pages,
        results = output_results,
    )

@app.get("/search/facets", response_model=SearchFacetsOut)
def search_facets(
    q: str | None = Query(None, min_length=1),
    year_min: int | None = Query(None),
    year_max: int | None = Query(None),
    has_doi: bool | None = Query(None),
    min_citations: int | None = Query(None, ge=0),
    venue: str | None = Query(None),
    db: Session = Depends(get_db),
):
    facets = get_search_facets(
        db,
        query_text=q,
        year_min=year_min,
        year_max=year_max,
        has_doi=has_doi,
        min_citations=min_citations,
        venue=venue,
    )
    return SearchFacetsOut(**facets)

@app.get("/suggest", response_model=list[SuggestionOut])

def suggest(
    q: str = Query(..., min_length=1, description="Partial search text to autocomplete"),
    limit: int = Query(8, ge=1, le=20, description="Max number of suggestions to return"),
    db: Session = Depends(get_db)
):
    papers = suggest_titles(db, q, limit=limit)
    return [SuggestionOut(id=str(p.id), title=p.title) for p in papers]


@app.get("/papers/{paper_id}", response_model=SearchResultOut)

def get_paper(paper_id: str, db: Session = Depends(get_db)):

    try:
        parsed_id = uuid.UUID(paper_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid paper ID format.")
    
    paper = (
        db.query(Paper)
        .filter(Paper.id == parsed_id)
        .options(*PAPER_RESULT_EAGER_LOAD)
        .first()
    )
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found.")

    return build_search_result(paper, score=None)

@app.get("/papers/{paper_id}/figures")
def get_paper_figures(paper_id: str, db: Session = Depends(get_db)):
    try:
        parsed_id = uuid.UUID(paper_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid paper ID format.")

    oa_location = db.query(OaLocation).filter(OaLocation.paper_id == parsed_id).first()
    if oa_location is None:
        return {"figures": [], "has_oa_pdf": False}

    try:
        figures = extract_figures_from_pdf(oa_location.pdf_url)
    except Exception:
        
        return {"figures": [], "has_oa_pdf": True, "extraction_failed": True}

    return {"figures": figures, "has_oa_pdf": True}

def _safe_filename(title: str) -> str:
    cleaned = re.sub(r'[^\w\s-]', '', title).strip()
    cleaned = re.sub(r'\s+', '_', cleaned)
    return (cleaned[:100] or "paper")


@app.get("/papers/{paper_id}/download-info")
def get_download_info(paper_id: str, db: Session = Depends(get_db)):
    try:
        parsed_id = uuid.UUID(paper_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid paper ID format.")

    available = db.query(OaLocation).filter(OaLocation.paper_id == parsed_id).first() is not None
    return {"available": available}


@app.get("/papers/{paper_id}/download")
def download_paper(paper_id: str, db: Session = Depends(get_db)):
    try:
        parsed_id = uuid.UUID(paper_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid paper ID format.")

    paper = db.query(Paper).filter(Paper.id == parsed_id).first()
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found.")

    oa_location = db.query(OaLocation).filter(OaLocation.paper_id == parsed_id).first()
    if oa_location is None:
        raise HTTPException(status_code=404, detail="No open-access PDF is available for this paper.")

    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            response = client.get(oa_location.pdf_url)
            response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="Couldn't fetch the PDF from its source. Try the publisher link directly.",
        )

    filename = _safe_filename(paper.title) + ".pdf"
    return Response(
        content=response.content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )