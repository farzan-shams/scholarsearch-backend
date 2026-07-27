from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base

class PaperAuthorInstitution(Base):
    __tablename__ = "paper_author_institutions"

    paper_author_id = Column(
        UUID(as_uuid=True), ForeignKey("paper_authors.id"), primary_key=True
    )
    institution_id = Column(
        UUID(as_uuid=True), ForeignKey("institutions.id"), primary_key=True
    )

    paper_author = relationship("PaperAuthor", back_populates="institution_links")
    institution = relationship("Institution")
 
    def __repr__(self):
        return (
            f"<PaperAuthorInstitution paper_author_id={self.paper_author_id} "
            f"institution_id={self.institution_id}>"
        )