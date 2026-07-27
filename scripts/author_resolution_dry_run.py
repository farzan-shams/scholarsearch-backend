import argparse
import random

from sqlalchemy import func

from app.database import SessionLocal
from app.models.author import Author
from app.models.paper_author import PaperAuthor
from app.ingestion.author_resolution import _shares_a_coauthor

MAX_GROUP_SIZE_DEFAULT = 15

def _duplicate_orcids(db):
    return (
        db.query(Author.orcid, func.count(Author.id))
        .filter(Author.orcid.isnot(None))
        .group_by(Author.orcid)
        .having(func.count(Author.id) > 1)
        .all()
    )

def _name_collision_groups(db, max_group_size):
    counts = (
        db.query(Author.display_name, func.count(Author.id))
        .group_by(Author.display_name)
        .having(func.count(Author.id) > 1)
        .all()
    )
    groups, skipped = [], 0
    for name, count in counts:
        if count > max_group_size:
            skipped += 1
        else:
            groups.append(name)
        return groups, skipped

def _one_paper_id_for_author(db, author_id):
    row = db.query(PaperAuthor.paper_id).filter(PaperAuthor.author_id == author_id).first()
    return row[0] if row else None

def _coauthor_names_on_paper(db, paper_id, exclude_author_id):
    rows = (
        db.query(Author.display_name)
        .join(PaperAuthor, PaperAuthor.author_id == Author.id)
        .filter(PaperAuthor.paper_id == paper_id)
        .filter(Author.id != exclude_author_id)
        .all()
    )
    return [name for(name,) in rows]

def run(sample_size: int | None, max_group_size: int):
    db = SessionLocal()
    try:
        print("Checking for ORCID collisions (should be zero)...\n")
        dup_orcids = _duplicate_orcids(db)
        for orcid, count in dup_orcids:
            print(f"[ORCID DUPLICATE] orcid={orcid!r} appears in {count} seperate Author rows")
        print(f"\nORCID check: {len(dup_orcids)} duplicated orcid(s) found.\n")
        groups, skipped = _name_collision_groups(db, max_group_size)
        if sample_size and sample_size < len(groups):
            groups = random.sample(groups, sample_size)

        print(
            f"Testing {len(groups)} name-collision group(s)"
            f"({skipped} skipped for exceeding --max-group-size={max_group_size})...\n"
        )

        pairs_checked = 0
        possible_merges = 0
        for name in groups:
            candidates = db.query(Author).filter(Author.display_name == name).all()
            for source in candidates:
                paper_id = _one_paper_id_for_author(db, source.id)
                if paper_id is None:
                    continue
                incoming_co_authors = _coauthor_names_on_paper(db, paper_id, source.id)
                if not incoming_co_authors:
                    continue
                for target in candidates:
                    if target.id == source.id:
                        continue
                    pairs_checked += 1
                    if _shares_a_coauthor(db, target.id, incoming_co_authors):
                        possible_merges += 1
                        print(
                            f"[POSSIBLE MERGE] {name!r}: author {source.id} (via paper {paper_id}) "
                            f"would corroborate-match author {target.id}"
                        )

        print(
            f"\nCorroboration check: {pairs_checked} pair(s) checked across "
            f"{len(groups)} name-collision group(s); {possible_merges} would-merge case(s) flagged.\n"
        )

        if possible_merges > 0:
            print(
                "Review the flagges pairs above manually. A flagged pair means these two existing "
                "Author rows would be treated as the same person if this authorship arrived again"
                "at ingestion time. That's correct if they really are the same person (e.g. "
                "duplicate rows predating this guard); it's a fase positive if they've genuinely "
                "different people who happen to share both a name and a co-author name."
            )
        else:
            print(
                "No corroborated merges found on this pass. Note this only rules out false "
                "positives on the groups tested, not false negatives: co_author_name is matched "
                "by exactly display_name string, so a genuine shared co-author formatted differently "
                "across sources (e.g. 'J.Smith' vs 'John Smith') would silently fail to "
                "corroborate. That risk isn't covered by this script."
            )

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sample", type=int, default=None, help="Test a random sample of name-collision groups instead of all of them",
    )
    parser.add_argument(
        "--max-group-size", type=int, default=MAX_GROUP_SIZE_DEFAULT, help="Skip display-name groups with more than this many existing Author rows "
        "(very common name get expensive pariwise -- default %(default)s)",
    )
    args = parser.parse_args()
    run(sample_size=args.sample, max_group_size=args.max_group_size)
                    