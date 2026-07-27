from app.ingestion.canonical import CanonicalWork, CanonicalAuthor
from app.ingestion.mapper import extract_doi


def map_semantic_scholar_work(work: dict) -> CanonicalWork:
    external_ids = work.get("externalIds") or {}
    doi = extract_doi(external_ids.get("DOI"))

    extra_external_ids = {}
    if external_ids.get("MAG"):
        extra_external_ids["mag"] = str(external_ids["MAG"])
    if external_ids.get("PubMed"):
        extra_external_ids["pmid"] = str(external_ids["PubMed"])

    open_access_pdf = work.get("openAccessPdf") or {}
    oa_pdf_url = open_access_pdf.get("url")

    publication_venue = work.get("publicationVenue") or {}
    venue_name = publication_venue.get("name") or work.get("venue") or None
    venue_type = publication_venue.get("type")

    authors = []
    for index, author_info in enumerate(work.get("authors") or []):
        authors.append(CanonicalAuthor(
            display_name=author_info.get("name"),
            orcid=None,  
            order=index + 1,
            institutions=[],  
        ))

    referenced_dois = []
    for ref in work.get("references") or []:
        ref_external_ids = ref.get("externalIds") or {}
        ref_doi = extract_doi(ref_external_ids.get("DOI"))
        if ref_doi:
            referenced_dois.append(ref_doi)

    return CanonicalWork(
        source="semantic_scholar",
        external_id=work.get("paperId"),
        title=work.get("title"),
        abstract=work.get("abstract"),
        year=work.get("year"),
        doi=doi,
        citation_count=work.get("citationCount"),
        venue_name=venue_name,
        venue_type=venue_type,
        authors=authors,
        referenced_works=[],  
        oa_pdf_url=oa_pdf_url,
        extra_external_ids=extra_external_ids,
        referenced_dois=referenced_dois,
    )