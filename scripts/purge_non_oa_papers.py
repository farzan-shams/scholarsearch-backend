
import argparse
from sqlalchemy import select

from app.database import SessionLocal
from app.models.paper import Paper
from app.models.oa_location import OaLocation
from app.models.citation import Citation
from app.models.saved_paper import SavedPaper

BATCH_SIZE = 500


def run(confirm: bool):
    db = SessionLocal()
    try:
        oa_paper_ids = select(OaLocation.paper_id)
        target_papers = (
            db.query(Paper.id, Paper.title)
            .filter(~Paper.id.in_(oa_paper_ids))
            .all()
        )
        target_ids = [p.id for p in target_papers]

        print(f"Papers with NO open-access PDF: {len(target_ids)}")
        if target_papers:
            print("Sample of papers that would be removed:")
            for p in target_papers[:10]:
                print(f"  - {p.title}")

        if not confirm:
            print("\nDry run only -- no changes made.")
            print("Take a full pg_dump backup, then re-run with --confirm to actually delete.")
            return

        print("\nDeleting in batches (citations -> saved_papers -> papers)...")

        for i in range(0, len(target_ids), BATCH_SIZE):
            batch = target_ids[i : i + BATCH_SIZE]

            db.query(Citation).filter(
                Citation.citing_paper_id.in_(batch)
            ).delete(synchronize_session=False)
            db.query(Citation).filter(
                Citation.cited_paper_id.in_(batch)
            ).delete(synchronize_session=False)

            db.query(SavedPaper).filter(
                SavedPaper.paper_id.in_(batch)
            ).delete(synchronize_session=False)

            papers_in_batch = db.query(Paper).filter(Paper.id.in_(batch)).all()
            for paper in papers_in_batch:
                db.delete(paper)

            db.commit()
            print(f"  deleted {min(i + BATCH_SIZE, len(target_ids))}/{len(target_ids)}")

        print(f"\nDone. Removed {len(target_ids)} papers with no open-access PDF.")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm", action="store_true", help="Actually delete (default is dry run)")
    args = parser.parse_args()
    run(confirm=args.confirm)