from sqlalchemy import func, text, case
from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.venue import Venue
from app.models.author import Author
from app.models.paper_author import PaperAuthor
from app.search.query_builder import build_search_tsquery
from app.search.builders import PAPER_RESULT_EAGER_LOAD


def search_papers(
        db: Session,
        query_text: str | None,
        year_min: int | None = None,
        year_max: int | None = None,
        has_doi: bool | None = None,
        min_citations: int | None = None,
        venue: str | None = None,
        sort_by: str = "relevance",
        offset: int = 0,
        limit: int = 20,
)->list[tuple[Paper, float | None]]:
    
    browse_mode = query_text is None
    if browse_mode:
        q = db.query(Paper).options(*PAPER_RESULT_EAGER_LOAD)
    else:
        tsquery_str = build_search_tsquery(query_text)
        if tsquery_str is None:
            return []
        
        tsquery = func.to_tsquery("english", tsquery_str)
        rank = func.ts_rank(Paper.search_vector, tsquery).label("rank")

        q = (
            db.query(Paper, rank)
            .filter(Paper.search_vector.op("@@")(tsquery))
            .options(*PAPER_RESULT_EAGER_LOAD)
        )

    if year_min is not None:
        q = q.filter(Paper.year >= year_min)
    if year_max is not None:
        q = q.filter(Paper.year <= year_max)
    if has_doi is True:
        q = q.filter(Paper.doi.isnot(None))
    elif has_doi is False:
        q = q.filter(Paper.doi.is_(None))
    if min_citations is not None:
        q = q.filter(Paper.citation_count >= min_citations)
    if venue:
        q = q.join(Venue, Paper.venue_id == Venue.id).filter(Venue.name.ilike(f"%{venue}%"))    

    if sort_by == "citations":
        q = q.order_by(Paper.citation_count.desc().nullslast())
    elif sort_by == "recency":
        q = q.order_by(Paper.year.desc().nullslast())
    elif browse_mode:
        q = q.order_by(Paper.citation_count.desc().nullslast())
    else:
        q = q.order_by(text("rank DESC"))

    q = q.offset(offset).limit(limit)

    if browse_mode:
        return [(paper, None) for paper in q.all()]

    return q.all()

def count_papers(
        db: Session,
        query_text: str | None,
        year_min: int | None = None,
        year_max: int | None = None,
        has_doi: bool | None = None,
        min_citations: int | None = None,
        venue: str | None = None,
) -> int:
    
    browse_mode = query_text is None
    
    if browse_mode:
        q = db.query(func.count(Paper.id))
    else:
        tsquery_str = build_search_tsquery(query_text)
        if tsquery_str is None:
            return 0
        tsquery = func.to_tsquery("english", tsquery_str)
        q = db.query(func.count(Paper.id)).filter(
            Paper.search_vector.op("@@")(tsquery)
        )
    
    if year_min is not None:
        q = q.filter(Paper.year >= year_min)
    if year_max is not None:
        q = q.filter(Paper.year <= year_max)
    if has_doi is True:
        q = q.filter(Paper.doi.isnot(None))
    elif has_doi is False:
        q = q.filter(Paper.doi.is_(None))
    if min_citations is not None:
        q = q.filter(Paper.citation_count >= min_citations)
    if venue:
        q = q.join(Venue, Paper.venue_id == Venue.id).filter(
            Venue.name.ilike(f"%{venue}%")
        )
 
    return q.scalar() or 0

def suggest_titles(db: Session, partial_query: str, limit: int = 8) -> list[Paper]:

    cleaned = partial_query.strip()
    if not cleaned:
        return []
    
    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    starts_with_pattern = f"{escaped}%"
    contains_pattern = f"%{escaped}%"

    priority = case(
        (Paper.title.ilike(starts_with_pattern), 0),
        else_=1,
    )

    results = (

        db.query(Paper)
        .filter(Paper.title.ilike(contains_pattern))
        .order_by(priority, Paper.citation_count.desc().nullslast())
        .limit(limit)
        .all()
    )

    return results

def get_search_facets(
        db: Session,
        query_text: str | None,
        year_min: int | None = None,
        year_max: int | None = None,
        has_doi: bool | None = None,
        min_citations: int | None = None,
        venue: str | None = None,
        top_n: int = 5,
        year_lookback: int = 15,
) -> dict:

    browse_mode = query_text is None

    paper_ids_q = db.query(Paper.id)

    if not browse_mode:
        tsquery_str = build_search_tsquery(query_text)
        if tsquery_str is None:
            return {"top_authors": [], "top_venues": [], "year_histogram": []}
        tsquery = func.to_tsquery("english", tsquery_str)
        paper_ids_q = paper_ids_q.filter(Paper.search_vector.op("@@")(tsquery))

    if year_min is not None:
        paper_ids_q = paper_ids_q.filter(Paper.year >= year_min)
    if year_max is not None:
        paper_ids_q = paper_ids_q.filter(Paper.year <= year_max)
    if has_doi is True:
        paper_ids_q = paper_ids_q.filter(Paper.doi.isnot(None))
    elif has_doi is False:
        paper_ids_q = paper_ids_q.filter(Paper.doi.is_(None))
    if min_citations is not None:
        paper_ids_q = paper_ids_q.filter(Paper.citation_count >= min_citations)
    if venue:
        paper_ids_q = paper_ids_q.join(Venue, Paper.venue_id == Venue.id).filter(
            Venue.name.ilike(f"%{venue}%")
        )

    paper_ids_subq = paper_ids_q.subquery()

    top_authors_rows = (
        db.query(
            Author.id,
            Author.display_name,
            func.count(func.distinct(PaperAuthor.paper_id)).label("paper_count"),
        )
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .join(paper_ids_subq, paper_ids_subq.c.id == PaperAuthor.paper_id)
        .group_by(Author.id, Author.display_name)
        .order_by(text("paper_count DESC"))
        .limit(top_n)
        .all()
    )

    top_venues_rows = (
        db.query(Venue.name, func.count(func.distinct(Paper.id)).label("paper_count"))
        .join(Paper, Paper.venue_id == Venue.id)
        .join(paper_ids_subq, paper_ids_subq.c.id == Paper.id)
        .group_by(Venue.name)
        .order_by(text("paper_count DESC"))
        .limit(top_n)
        .all()
    )

    year_rows = (
        db.query(Paper.year, func.count(Paper.id).label("count"))
        .join(paper_ids_subq, paper_ids_subq.c.id == Paper.id)
        .filter(Paper.year.isnot(None))
        .group_by(Paper.year)
        .order_by(Paper.year.desc())
        .limit(year_lookback)
        .all()
    )
    year_rows_sorted = sorted(year_rows, key=lambda r: r.year)

    return {
        "top_authors": [
            {"id": str(r.id), "name": r.display_name, "paper_count": r.paper_count}
            for r in top_authors_rows
        ],
        "top_venues": [
            {"name": r.name, "paper_count": r.paper_count} for r in top_venues_rows
        ],
        "year_histogram": [
            {"year": r.year, "count": r.count} for r in year_rows_sorted
        ],
    }