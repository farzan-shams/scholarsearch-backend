from sqlalchemy import Column, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
 
from app.database import Base

class Citation(Base):
    __tablename__ = "citations"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    citing_paper_id = Column(UUID(as_uuid=True), ForeignKey("papers.id"), nullable=False)

    cited_paper_id = Column(UUID(as_uuid=True), ForeignKey("papers.id"), nullable=False)

    __table_args__ = (

        UniqueConstraint("citing_paper_id", "cited_paper_id", name="uq_citation_pair"),
    )

    def __repr__(self):
        return f"<Citation {self.citing_paper_id} -> {self.cited_paper_id}>"