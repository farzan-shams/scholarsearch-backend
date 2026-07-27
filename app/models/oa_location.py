from sqlalchemy import Column, String, ForeignKey, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
 
from app.database import Base

class OaLocation(Base):
    __tablename__ = "oa_locations"
 
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
 
    paper_id = Column(UUID(as_uuid=True), ForeignKey("papers.id"), nullable=False)
 
    pdf_url = Column(String(1000), nullable=False)

    source = Column(String(50), nullable=True)
 
    paper = relationship("Paper", back_populates="oa_locations")
 
    def __repr__(self):
        return f"<OaLocation paper_id={self.paper_id} pdf_url={self.pdf_url!r}>"