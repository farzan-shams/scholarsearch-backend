from email.utils import parsedate_to_datetime

from app.ingestion.canonical import CanonicalWork, CanonicalAuthor
from app.ingestion.mapper import extract_doi


def _reconstruct_author_name(parsed: list) -> str | None:
    """authors_parsed entries look like ["Last", "First", "Suffix"]."""
    if not parsed:
        return None
    last = (parsed[0] or "").strip()
    first = (parsed[1] or "").strip() if len(parsed) > 1 else ""
    name = f"{first} {last}".strip()
    return name or None


def _extract_year(record: dict) -> int | None:
    versions = record.get("versions") or []
    if versions:
        created = versions[0].get("created")
        if created:
            try:
                return parsedate_to_datetime(created).year
            except (TypeError, ValueError):
                pass
    update_date = record.get("update_date")
    if update_date:
        try:
            return int(update_date[:4])
        except (ValueError, TypeError):
            pass
    return None


def map_kaggle_arxiv_record(record: dict) -> CanonicalWork:
    arxiv_id = record.get("id")

    raw_doi = extract_doi(record.get("doi"))

    doi = raw_doi or (f"10.48550/arXiv.{arxiv_id}" if arxiv_id else None)

    authors = []
    for index, parsed in enumerate(record.get("authors_parsed") or []):
        display_name = _reconstruct_author_name(parsed)
        if not display_name:
            continue
        authors.append(CanonicalAuthor(
            display_name=display_name,
            orcid=None,       
            order=index + 1,
            institutions=[],  
        ))

    abstract = record.get("abstract")
    if abstract:
        abstract = " ".join(abstract.split())  

    title = (record.get("title") or "").strip() or None
    journal_ref = (record.get("journal-ref") or "").strip() or None

    return CanonicalWork(
        source="kaggle_arxiv",
        external_id=arxiv_id,
        title=title,
        abstract=abstract,
        year=_extract_year(record),
        doi=doi,
        citation_count=None,  
        venue_name=journal_ref,
        venue_type=None,
        authors=authors,
        referenced_works=[],  
        oa_pdf_url=f"https://arxiv.org/pdf/{arxiv_id}" if arxiv_id else None,
        extra_external_ids={"arxiv": arxiv_id} if arxiv_id else {},
    )