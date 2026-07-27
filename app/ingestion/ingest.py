import uuid

from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.author import Author
from app.models.venue import Venue
from app.models.paper_author import PaperAuthor
from app.models.institution import Institution
from app.models.paper_author_institution import PaperAuthorInstitution
from app.models.external_id import ExternalId
from app.models.citation import Citation
from app.models.oa_location import OaLocation
from app.ingestion.mapper import map_openalex_work


def get_or_create_author(db: Session, display_name: str, orcid: str | None) -> Author:
  
    if orcid:
        existing = db.query(Author).filter(Author.orcid == orcid).first()
        if existing:
            return existing

    existing = db.query(Author).filter(Author.display_name == display_name).first()
    if existing:
        return existing

    new_author = Author(display_name=display_name, orcid=orcid)
    db.add(new_author)
    db.flush()  
    return new_author


def get_or_create_venue(db: Session, name: str | None, venue_type: str | None, cache: dict | None = None) -> Venue | None:

    if not name:
        return None

    if cache is not None and name in cache:
        return cache[name]

    existing = db.query(Venue).filter(Venue.name == name).first()
    if existing:
        if cache is not None:
            cache[name] = existing
        return existing

    new_venue = Venue(name=name, venue_type=venue_type)
    db.add(new_venue)
    db.flush()
    if cache is not None:
        cache[name] = new_venue
    return new_venue


def get_or_create_institution(
    db: Session, name: str | None, country_code: str | None, ror_id: str | None
) -> Institution | None:
   
    if not name:
        return None

    if ror_id:
        existing = db.query(Institution).filter(Institution.ror_id == ror_id).first()
        if existing:
            return existing

    existing = db.query(Institution).filter(Institution.name == name).first()
    if existing:
        return existing

    new_institution = Institution(name=name, country_code=country_code, ror_id=ror_id)
    db.add(new_institution)
    db.flush()
    return new_institution


def build_contributor_text(author_names: list[str], institution_names: list[str]) -> str:

    unique_institutions = list(dict.fromkeys(institution_names))  
    parts = author_names + unique_institutions
    return " ".join(part for part in parts if part)


def backfill_paper_contributors(db: Session, paper: Paper, raw_work: dict) -> None:
  
    mapped = map_openalex_work(raw_work)

    existing_links_by_order = {
        link.author_order: link for link in paper.author_links
    }

    author_names_for_search = []
    institution_names_for_search = []

    links_added_this_call: set[tuple] = set()

    for author_data in mapped.authors:
        if not author_data.display_name:
            continue

        author_names_for_search.append(author_data.display_name)

        paper_author = existing_links_by_order.get(author_data.order)
        if paper_author is None:

            continue

        for inst_data in author_data.institutions:
            if not inst_data.name:
                continue

            institution = get_or_create_institution(
                db, inst_data.name, inst_data.country_code, inst_data.ror_id
            )
            if institution is None:
                continue

            institution_names_for_search.append(inst_data.name)

            link_key = (paper_author.id, institution.id)
            if link_key in links_added_this_call:
                continue  

  
            already_linked = (
                db.query(PaperAuthorInstitution)
                .filter(
                    PaperAuthorInstitution.paper_author_id == paper_author.id,
                    PaperAuthorInstitution.institution_id == institution.id,
                )
                .first()
            )
            if already_linked:
                continue

            db.add(PaperAuthorInstitution(
                paper_author_id=paper_author.id,
                institution_id=institution.id,
            ))
            links_added_this_call.add(link_key)

    paper.contributor_text = build_contributor_text(
        author_names_for_search, institution_names_for_search
    )


def ingest_work(db: Session, raw_work: dict) -> Paper | None:

    mapped = map_openalex_work(raw_work)

    if not mapped.external_id or not mapped.title:
        return None

    if not mapped.oa_pdf_url:
        return None

    already_exists = (
        db.query(ExternalId)
        .filter(ExternalId.source == mapped.source, ExternalId.external_id == mapped.external_id)
        .first()
    )
    if already_exists:
        return None

    venue = get_or_create_venue(db, mapped.venue_name, mapped.venue_type)

    paper = Paper(
        title=mapped.title,
        abstract=mapped.abstract,
        year=mapped.year,
        doi=mapped.doi,
        venue_id=venue.id if venue else None,
        citation_count=mapped.citation_count,
    )
    db.add(paper)
    db.flush()  

    db.add(ExternalId(
        paper_id=paper.id,
        source=mapped.source,
        external_id=mapped.external_id,
    ))

    for id_type, id_value in mapped.extra_external_ids.items():
        db.add(ExternalId(
            paper_id=paper.id,
            source=id_type,
            external_id=id_value,
        ))

    db.add(OaLocation(
        paper_id=paper.id,
        pdf_url=mapped.oa_pdf_url,
        source=f"{mapped.source}_best_oa_location",
    ))

    linked_author_ids = set()
    author_names_for_search = []
    institution_names_for_search = []
    links_added_this_call: set[tuple] = set()

    for author_data in mapped.authors:
        if not author_data.display_name:
            continue  

        author = get_or_create_author(db, author_data.display_name, author_data.orcid)

        if author.id in linked_author_ids:
            continue  
        linked_author_ids.add(author.id)

        paper_author = PaperAuthor(
            paper_id=paper.id,
            author_id=author.id,
            author_order=author_data.order,
        )
        db.add(paper_author)
        db.flush() 

        author_names_for_search.append(author_data.display_name)


        for inst_data in author_data.institutions:
            if not inst_data.name:
                continue
            institution = get_or_create_institution(
                db, inst_data.name, inst_data.country_code, inst_data.ror_id
            )
            if institution is None:
                continue

            institution_names_for_search.append(inst_data.name)

            link_key = (paper_author.id, institution.id)
            if link_key in links_added_this_call:
                continue

            db.add(PaperAuthorInstitution(
                paper_author_id=paper_author.id,
                institution_id=institution.id,
            ))
            links_added_this_call.add(link_key)


    paper.contributor_text = build_contributor_text(
        author_names_for_search, institution_names_for_search
    )
    link_citations(db, paper, mapped.referenced_works)

    return paper

def link_citations(db: Session, citing_paper: Paper, referenced_works: list[str]) -> int:
   
    if not referenced_works:
        return 0

    existing_cited_ids = {
        row.cited_paper_id
        for row in db.query(Citation.cited_paper_id)
        .filter(Citation.citing_paper_id == citing_paper.id)
        .all()
    }

    added = 0
    for ref_external_id in referenced_works:
        ext = (
            db.query(ExternalId)
            .filter(ExternalId.source == "openalex", ExternalId.external_id == ref_external_id)
            .first()
        )
        if ext is None:
            continue
        if ext.paper_id == citing_paper.id or ext.paper_id in existing_cited_ids:
            continue

        db.add(Citation(citing_paper_id=citing_paper.id, cited_paper_id=ext.paper_id))
        existing_cited_ids.add(ext.paper_id)
        added += 1

    return added


def link_citations_bulk(
    db: Session,
    citing_paper_id: uuid.UUID,
    referenced_works: list[str],
    external_id_map: dict[str, uuid.UUID],
) -> int:
   
    if not referenced_works:
        return 0

    existing_cited_ids = {
        row.cited_paper_id
        for row in db.query(Citation.cited_paper_id)
        .filter(Citation.citing_paper_id == citing_paper_id)
        .all()
    }

    added = 0
    for ref_external_id in referenced_works:
        cited_paper_id = external_id_map.get(ref_external_id)
        if cited_paper_id is None:
            continue
        if cited_paper_id == citing_paper_id or cited_paper_id in existing_cited_ids:
            continue

        db.add(Citation(citing_paper_id=citing_paper_id, cited_paper_id=cited_paper_id))
        existing_cited_ids.add(cited_paper_id)
        added += 1

    return added