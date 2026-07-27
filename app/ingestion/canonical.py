from dataclasses import dataclass, field


@dataclass
class CanonicalInstitution:
    name: str | None
    country_code: str | None
    ror_id: str | None


@dataclass
class CanonicalAuthor:
    display_name: str | None
    orcid: str | None
    order: int
    institutions: list[CanonicalInstitution]


@dataclass
class CanonicalWork:

    source: str  
    external_id: str | None  

    title: str | None
    abstract: str | None
    year: int | None
    doi: str | None
    citation_count: int | None

    venue_name: str | None
    venue_type: str | None

    authors: list[CanonicalAuthor]


    referenced_works: list[str]

    oa_pdf_url: str | None

    extra_external_ids: dict[str, str] = field(default_factory=dict)

    referenced_dois: list[str] = field(default_factory=list)