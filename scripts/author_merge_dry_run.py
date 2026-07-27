import argparse
import random

from sqlalchemy import func

from app.database import SessionLocal
from app.models.author import Author
from app.models.paper_author import PaperAuthor
from app.ingestion.author_resolution import get_or_create_author_with_corroboration


def _real_coauthor_names(db, author_id) -> set[str]:
    papers_with_author = db.query(PaperAuthor.paper_id).filter(
        PaperAuthor.author_id == author_id
    )
    rows = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id.in_(papers_with_author))
        .filter(Author.id != author_id)
        .all()
    )
    return {name for (name,) in rows if name}


def _single_paper_coauthor_names(db, author_id) -> set[str]:
    
    paper_id_row = (
        db.query(PaperAuthor.paper_id)
        .filter(PaperAuthor.author_id == author_id)
        .first()
    )
    if not paper_id_row:
        return set()
    rows = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id == paper_id_row[0])
        .filter(Author.id != author_id)
        .all()
    )
    return {name for (name,) in rows if name}


def _duplicate_names(db, sample_size):
    dup_names = (
        db.query(Author.display_name)
        .group_by(Author.display_name)
        .having(func.count(Author.id) > 1)
        .all()
    )
    names = [n for (n,) in dup_names]
    if sample_size and sample_size < len(names):
        names = random.sample(names, sample_size)
    return names


def run(sample_size: int | None):
    db = SessionLocal()
    try:
        dup_names = _duplicate_names(db, sample_size)
        print(f"Found {len(dup_names)} duplicate-name group(s) to test.\n")

        correct_merges = 0
        wrong_merges = 0
        missed_merges = 0
        correct_new_authors = 0
        unwanted_merges = 0
        orcid_direct_matches = 0
        orcid_mismatches = 0
        realistic_correct_merges = 0
        realistic_wrong_merges = 0
        fake_coauthors = ["Zzyzx Nonexistent Researcher"]

        for name in dup_names:
            candidates = db.query(Author).filter(Author.display_name == name).all()
            if len(candidates) < 2:
                continue
            candidate_ids = {c.id for c in candidates}
            coauthors_by_id = {c.id: _real_coauthor_names(db, c.id) for c in candidates}

            for target in candidates:
                real_coauthors = coauthors_by_id[target.id]
                if not real_coauthors:
                    continue
                result = get_or_create_author_with_corroboration(
                    db, display_name=name, orcid=None, co_author_names=list(real_coauthors)
                )
                if result.id == target.id:
                    correct_merges += 1
                elif result.id in candidate_ids:
                    wrong_merges += 1
                    print(f"[WRONG MERGE] {name!r}: expected merge into {target.id}, "
                          f"got {result.id} instead")
                else:
                    missed_merges += 1
                    print(f"[MISSED MERGE] {name!r}: real co-author overlap with {target.id} "
                          f"existed but a new author ({result.id}) was created instead")
                db.rollback()
                break  

            for target in candidates:
                real_paper_coauthors = _single_paper_coauthor_names(db, target.id)
                if not real_paper_coauthors:
                    continue
                result = get_or_create_author_with_corroboration(
                    db, display_name=name, orcid=None, co_author_names=list(real_paper_coauthors)
                )
                if result.id == target.id:
                    realistic_correct_merges += 1
                elif result.id in candidate_ids:
                    realistic_wrong_merges += 1
                    print(f"[REALISTIC WRONG MERGE] {name!r}: expected merge into {target.id}, "
                          f"got {result.id} instead (single-paper-sized co-author list)")
                db.rollback()
                break

            result = get_or_create_author_with_corroboration(
                db, display_name=name, orcid=None, co_author_names=fake_coauthors
            )
            if result.id in candidate_ids:
                unwanted_merges += 1
                print(f"[UNWANTED MERGE] {name!r}: merged into {result.id} with no real corroboration")
            else:
                correct_new_authors += 1
            db.rollback()

            orcid_candidate = next((c for c in candidates if c.orcid), None)
            if orcid_candidate:
                result = get_or_create_author_with_corroboration(
                    db, display_name=name, orcid=orcid_candidate.orcid, co_author_names=fake_coauthors
                )
                if result.id == orcid_candidate.id:
                    orcid_direct_matches += 1
                else:
                    orcid_mismatches += 1
                    print(f"[ORCID MISMATCH] {name!r}: orcid {orcid_candidate.orcid} "
                          f"did not resolve to author {orcid_candidate.id}")
                db.rollback()

        print(f"\nCorrect merges (real co-author overlap):   {correct_merges}")
        print(f"Wrong merges (merged into unrelated candidate): {wrong_merges}")
        print(f"Missed merges (should've matched, didn't):   {missed_merges}")
        print(f"Correct new-author creations (no overlap):   {correct_new_authors}")
        print(f"Unwanted merges with no corroboration:       {unwanted_merges}")
        print(f"ORCID direct matches:                        {orcid_direct_matches}")
        print(f"ORCID mismatches:                            {orcid_mismatches}")
        print(f"\n[Realistic, single-paper-sized co-author list -- matches production input]")
        print(f"Correct merges:                               {realistic_correct_merges}")
        print(f"Wrong merges:                                 {realistic_wrong_merges}")

        if wrong_merges or missed_merges or unwanted_merges or orcid_mismatches:
            print("\nReview the flagged cases above -- author_resolution.py's corroboration "
                  "logic may need adjustment before more multi-source ingestion runs.")
        else:
            print("\nNo false merges, missed merges, or ORCID mismatches found on this pass.")

    finally:
        db.rollback()  
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=None,
                         help="Test a random sample of duplicate-name groups instead of all of them")
    args = parser.parse_args()
    run(sample_size=args.sample)