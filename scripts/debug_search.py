import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
 
import app.models  # noqa: F401
from app.database import SessionLocal
from app.models.paper import Paper
from sqlalchemy import func, text
from app.search.query_builder import build_search_tsquery
from app.search.service import search_papers
 
db = SessionLocal()
 
import inspect
 
print("=== Step 0: verify the actual code running ===")
print("--- build_search_tsquery source ---")
print(inspect.getsource(build_search_tsquery))
print("--- search_papers source ---")
print(inspect.getsource(search_papers))
print()
 
print("=== Step 1: what does build_search_tsquery produce? ===")
tsquery_str = build_search_tsquery("quantum computing")
print(repr(tsquery_str))
print()
 
print("=== Step 2: raw SQL count (known to be 9806) ===")
raw_count = db.execute(
    text("SELECT COUNT(*) FROM papers WHERE search_vector @@ to_tsquery('english', :q)"),
    {"q": tsquery_str}
).scalar()
print("Raw SQL count with our exact tsquery string:", raw_count)
print()
 
print("=== Step 3: SQLAlchemy ORM count, same filter, no limit ===")
tsquery = func.to_tsquery("english", tsquery_str)
orm_count = (
    db.query(Paper)
    .filter(Paper.search_vector.op("@@")(tsquery))
    .count()
)
print("ORM count:", orm_count)
print()
 
print("=== Step 4: print the SQL SQLAlchemy generates (parameterized) ===")
q = (
    db.query(Paper, func.ts_rank(Paper.search_vector, tsquery).label("rank"))
    .filter(Paper.search_vector.op("@@")(tsquery))
    .order_by(text("rank DESC"))
    .limit(20)
)
print(str(q.statement))
print("Bind params would include tsquery_str:", repr(tsquery_str))
print()
 
print("=== Step 5: call search_papers() directly and check result count ===")
results = search_papers(db, "quantum computing")
print("search_papers() returned:", len(results), "results")
 
db.close()