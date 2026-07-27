from sqlalchemy.orm import selectinload, joinedload

from app.models.paper import Paper
from app.models.paper_author import PaperAuthor
from app.search.schemas import SearchResultOut, AuthorOut

PAPER_RESULT_EAGER_LOAD = (
    selectinload(Paper.author_links).joinedload(PaperAuthor.author),
    joinedload(Paper.venue),
)


def build_search_result(paper: Paper, score: float | None = None) -> SearchResultOut:
    authors_out = [
        AuthorOut(display_name=link.author.display_name, order=link.author_order)
        for link in sorted(paper.author_links, key=lambda l: (l.author_order or 999))
    ]

    return SearchResultOut(
        id=str(paper.id),
        title=paper.title,
        abstract=paper.abstract,
        year=paper.year,
        doi=paper.doi,
        citation_count=paper.citation_count,
        venue_name=paper.venue.name if paper.venue else None,
        authors=authors_out,
        relevance_score=float(score) if score is not None else None,
    )