import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.paper import Paper
from app.models.author import Author
from app.models.paper_author import PaperAuthor
from app.models.citation import Citation
from app.database import SessionLocal
 
db = SessionLocal()

paper1 = Paper(title="Attention Is All You Need", year=2017)
paper2 = Paper(title="A Survey of Transformer Models", year=2021)
db.add_all([paper1, paper2])
db.commit()

author1 = Author(display_name="Ashish Vaswani")
author2 = Author(display_name="Noam Shazeer")
db.add_all([author1, author2])
db.commit()

db.add(PaperAuthor(paper_id=paper1.id, author_id=author1.id, author_order=1))
db.add(PaperAuthor(paper_id=paper1.id, author_id=author2.id, author_order=2))
db.commit()

db.add(Citation(citing_paper_id=paper2.id, cited_paper_id=paper1.id))
db.commit()

fetched_paper = db.query(Paper).filter(Paper.title == "Attention Is All You Need").first()
print("Paper:", fetched_paper.title, "| Year:", fetched_paper.year)

print("Authors of this paper, in order:")
for link in sorted(fetched_paper.author_links, key=lambda l: l.author_order):
    print(f"  {link.author_order}. {link.author.display_name}")

print()
print("Does any paper cite this one?")
citing = db.query(Citation).filter(Citation.cited_paper_id == fetched_paper.id).all()
for c in citing:
    citing_paper = db.query(Paper).filter(Paper.id == c.citing_paper_id).first()
    print(f"  Yes - cited by: {citing_paper.title}")
 
db.close()
print()
print("Sanity check complete - schema and relationships work correctly.")