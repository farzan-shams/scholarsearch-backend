
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func

from app.database import SessionLocal
from app.models.paper import Paper
from app.ingestion.resolver import normalize_title


def check(title: str):
    db = SessionLocal()
    try:
        normalized = normalize_title(title)
        candidates = (
            db.query(Paper)
            .filter(Paper.normalized_title.op("%")(normalized))
            .order_by(func.similarity(Paper.normalized_title, normalized).desc())
            .limit(5)
            .all()
        )
        if not candidates:
            print("No trigram-similar titles found at all -- genuinely novel, resolver behaved correctly.")
            return

        print(f"Found {len(candidates)} trigram-similar existing paper(s):\n")
        for c in candidates:
            sim = db.query(func.similarity(Paper.normalized_title, normalized)).filter(Paper.id == c.id).scalar()
            print(f"  sim={sim:.2f}  year={c.year}  doi={c.doi}")
            print(f"    {c.title!r}\n")
    finally:
        db.close()


if __name__ == "__main__":
    check(sys.argv[1])