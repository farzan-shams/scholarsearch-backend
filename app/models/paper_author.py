from sqlalchemy import Column, Integer, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
 
from app.database import Base

class PaperAuthor(Base):
    __tablename__ = "paper_authors"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    paper_id = Column(UUID(as_uuid=True), ForeignKey("papers.id"), nullable=False)
    author_id = Column(UUID(as_uuid=True), ForeignKey("authors.id"), nullable=False)

    author_order = Column(Integer, nullable=True)

    __table_args__ = (
        UniqueConstraint("paper_id", "author_id", name="uq_paper_authors_paper_author"),
    )

    paper = relationship("Paper", back_populates="author_links")
    author = relationship("Author", back_populates="paper_links")
    institution_links = relationship(
        "PaperAuthorInstitution", back_populates="paper_author", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<PaperAuthor paper_id={self.paper_id} author_id={self.author_id} order={self.author_order}>"