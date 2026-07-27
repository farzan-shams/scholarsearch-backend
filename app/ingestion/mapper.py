from app.ingestion.abstract_utils import reconstruct_abstract
from app.ingestion.canonical import CanonicalWork, CanonicalAuthor, CanonicalInstitution

def extract_doi(raw_doi: str | None) -> str | None:

    if not raw_doi:
        return None
    prefix = "https://doi.org/"
    if raw_doi.startswith(prefix):
        return raw_doi[len(prefix):]
    return raw_doi

def map_author_order(author_position: str, index: int) -> int:

    if author_position == "first":
        return 1
    return index + 1

def map_openalex_work(work: dict) -> CanonicalWork:

    title = work.get("title") or work.get("display_name")

    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))

    doi = extract_doi(work.get("doi"))

    venue_name = None
    venue_type = None
    primary_location = work.get("primary_location") or {}
    source = primary_location.get("source")

    if source:
        venue_name = source.get("display_name")
        venue_type = source.get("type")

    best_oa_location = work.get("best_oa_location") or {}
    oa_pdf_url = best_oa_location.get("pdf_url")

    ids = work.get("ids") or {}
    extra_external_ids = {
        id_type: ids[id_type]
        for id_type in ("mag", "pmid")
        if ids.get(id_type)
    }

    authors = []
    for index, authorship in enumerate(work.get("authorships", [])):
        author_info = authorship.get("author") or {}

        institutions = [
            CanonicalInstitution(
                name=inst.get("display_name"),
                country_code=inst.get("country_code"),
                ror_id=inst.get("ror"),
            )
            for inst in (authorship.get("institutions") or [])
        ]

        authors.append(CanonicalAuthor(
            display_name=author_info.get("display_name"),
            orcid=author_info.get("orcid"),
            order=map_author_order(authorship.get("author_position", ""), index),
            institutions=institutions,
        ))

    return CanonicalWork(
        source="openalex",
        external_id=work.get("id"),
        title=title,
        abstract=abstract,
        year=work.get("publication_year"),
        doi=doi,
        citation_count=work.get("cited_by_count"),
        venue_name=venue_name,
        venue_type=venue_type,
        authors=authors,
        referenced_works=work.get("referenced_works") or [],
        oa_pdf_url=oa_pdf_url,
        extra_external_ids=extra_external_ids,
    )