from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.paper import Paper
from app.models.author import Author
from app.models.institution import Institution
from app.models.external_id import ExternalId
from app.models.oa_location import OaLocation
from app.models.citation import Citation
from app.models.paper_author import PaperAuthor
from app.models.paper_author_institution import PaperAuthorInstitution
from app.ingestion.canonical import CanonicalWork
from app.ingestion.resolver import resolve_existing_paper
from app.ingestion.ingest import (
    get_or_create_venue,
    get_or_create_institution,
    build_contributor_text,
)
from app.ingestion.author_resolution import get_or_create_author_with_corroboration


def ingest_canonical_work(db: Session, work: CanonicalWork, venue_cache: dict | None = None) -> tuple[Paper | None, str]:
    
    if not work.external_id or not work.title:
        return None, "invalid"

    matched_paper, reason = resolve_existing_paper(db, work)

    if matched_paper is not None:
        if reason == "exact_source_id":
            return matched_paper, "already_ingested"

        _merge_into_existing(db, matched_paper, work, venue_cache)
        _rebuild_contributor_text(db, matched_paper)
        return matched_paper, f"merged:{reason}"

    if not work.oa_pdf_url:
        return None, "no_oa_pdf"

    paper = _create_new_paper(db, work, venue_cache)
    return paper, "created"


def _create_new_paper(db: Session, work: CanonicalWork, venue_cache: dict | None = None) -> Paper:
    venue = get_or_create_venue(db, work.venue_name, work.venue_type, cache=venue_cache)

    paper = Paper(
        title=work.title,
        abstract=work.abstract,
        year=work.year,
        doi=work.doi,
        venue_id=venue.id if venue else None,
        citation_count=work.citation_count,
    )
    db.add(paper)
    db.flush()

    _add_external_ids(db, paper, work)
    _add_oa_location(db, paper, work)

    author_names, institution_names = _link_authors(db, paper, work)
    paper.contributor_text = build_contributor_text(author_names, institution_names)

    if work.referenced_works:
        link_citations_by_source(db, paper, work.source, work.referenced_works)

    if work.referenced_dois:
        link_citations_by_doi(db, paper, work.referenced_dois)

    return paper


def _merge_into_existing(db: Session, paper: Paper, work: CanonicalWork, venue_cache: dict | None = None) -> None:
    _add_external_ids(db, paper, work)
    _add_oa_location(db, paper, work)

    if paper.abstract is None and work.abstract:
        paper.abstract = work.abstract

    if paper.doi is None and work.doi:
        doi_taken_by_another = (
            db.query(Paper).filter(Paper.doi == work.doi, Paper.id != paper.id).first()
        )
        if doi_taken_by_another is None:
            paper.doi = work.doi

    if paper.venue_id is None and work.venue_name:
        venue = get_or_create_venue(db, work.venue_name, work.venue_type, cache=venue_cache)
        if venue:
            paper.venue_id = venue.id


    _link_authors(db, paper, work)

    if work.referenced_works:
        link_citations_by_source(db, paper, work.source, work.referenced_works)

    if work.referenced_dois:
        link_citations_by_doi(db, paper, work.referenced_dois)


def _add_external_ids(db: Session, paper: Paper, work: CanonicalWork) -> None:
    ids_to_add = dict(work.extra_external_ids)
    if work.external_id:
        ids_to_add[work.source] = work.external_id

    for source, external_id in ids_to_add.items():
        if not external_id:
            continue
        existing = (
            db.query(ExternalId)
            .filter(ExternalId.source == source, ExternalId.external_id == external_id)
            .first()
        )
        if existing:
            continue
        db.add(ExternalId(paper_id=paper.id, source=source, external_id=external_id))


def _add_oa_location(db: Session, paper: Paper, work: CanonicalWork) -> None:
    if not work.oa_pdf_url:
        return
    already_have = (
        db.query(OaLocation)
        .filter(OaLocation.paper_id == paper.id, OaLocation.pdf_url == work.oa_pdf_url)
        .first()
    )
    if already_have:
        return
    db.add(OaLocation(
        paper_id=paper.id,
        pdf_url=work.oa_pdf_url,
        source=f"{work.source}_best_oa_location",
    ))


def _link_authors(db: Session, paper: Paper, work: CanonicalWork) -> tuple[list[str], list[str]]:

    existing_links_by_author_id = {link.author_id: link for link in paper.author_links}
    next_order = max((link.author_order for link in paper.author_links), default=0) + 1

    author_names = []
    institution_names = []
    links_added_this_call: set[tuple] = set()

    all_names_in_this_work = [a.display_name for a in work.authors if a.display_name]

    for author_data in work.authors:
        if not author_data.display_name:
            continue

        co_author_names = [n for n in all_names_in_this_work if n != author_data.display_name]
        author = get_or_create_author_with_corroboration(
            db, author_data.display_name, author_data.orcid, co_author_names
        )
        author_names.append(author_data.display_name)

        paper_author = existing_links_by_author_id.get(author.id)
        if paper_author is None:
            paper_author = PaperAuthor(paper_id=paper.id, author_id=author.id, author_order=next_order)
            db.add(paper_author)
            db.flush()
            existing_links_by_author_id[author.id] = paper_author
            next_order += 1

        for inst_data in author_data.institutions:
            if not inst_data.name:
                continue
            institution = get_or_create_institution(
                db, inst_data.name, inst_data.country_code, inst_data.ror_id
            )
            if institution is None:
                continue
            institution_names.append(inst_data.name)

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
            db.add(PaperAuthorInstitution(paper_author_id=paper_author.id, institution_id=institution.id))
            links_added_this_call.add(link_key)

    return author_names, institution_names


def _rebuild_contributor_text(db: Session, paper: Paper) -> None:

    author_names = [
        name for (name,) in
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id == paper.id)
        .all()
    ]
    institution_names = [
        name for (name,) in
        db.query(Institution.name)
        .join(PaperAuthorInstitution, PaperAuthorInstitution.institution_id == Institution.id)
        .join(PaperAuthor, PaperAuthor.id == PaperAuthorInstitution.paper_author_id)
        .filter(PaperAuthor.paper_id == paper.id)
        .all()
    ]
    paper.contributor_text = build_contributor_text(author_names, institution_names)


def link_citations_by_source(db: Session, citing_paper: Paper, source: str, referenced_works: list[str]) -> int:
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
            .filter(ExternalId.source == source, ExternalId.external_id == ref_external_id)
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


def link_citations_by_doi(db: Session, citing_paper: Paper, referenced_dois: list[str]) -> int:
    existing_cited_ids = {
        row.cited_paper_id
        for row in db.query(Citation.cited_paper_id)
        .filter(Citation.citing_paper_id == citing_paper.id)
        .all()
    }

    added = 0
    for ref_doi in referenced_dois:
        cited_paper = db.query(Paper).filter(func.lower(Paper.doi) == ref_doi.lower()).first()
        if cited_paper is None:
            continue
        if cited_paper.id == citing_paper.id or cited_paper.id in existing_cited_ids:
            continue

        db.add(Citation(citing_paper_id=citing_paper.id, cited_paper_id=cited_paper.id))
        existing_cited_ids.add(cited_paper.id)
        added += 1

    return added