from pydantic import BaseModel

class AuthorOut(BaseModel):
    display_name: str
    order: int

class SuggestionOut(BaseModel):
    id: str
    title: str

class SearchResultOut(BaseModel):
    id: str
    title: str
    abstract: str | None
    year: int | None
    doi: str | None
    citation_count: int | None
    venue_name: str | None
    authors: list[AuthorOut]
    relevance_score: float | None

class SearchResponseOut(BaseModel):
    query: str
    total_results: int
    page: int
    total_pages: int
    results: list[SearchResultOut]

class AuthorFacet(BaseModel):
    id: str
    name: str
    paper_count: int

class VenueFacet(BaseModel):
    name: str
    paper_count: int

class YearFacet(BaseModel):
    year: int
    count: int

class SearchFacetsOut(BaseModel):
    top_authors: list[AuthorFacet]
    top_venues: list[VenueFacet]
    year_histogram: list[YearFacet]