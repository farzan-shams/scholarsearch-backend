from sqlalchemy import Column, String, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
 
from app.database import Base

class ExternalId(Base):
    __tablename__ = "external_ids"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    paper_id = Column(UUID(as_uuid=True), ForeignKey("papers.id"), nullable=False)

    source = Column(String(50), nullable=False)

    external_id = Column(String(255), nullable=False)

    paper = relationship("Paper", back_populates="external_ids")

    __table_args__ = (

        UniqueConstraint("source", "external_id", name="uq_source_external_id"),
    )

    def __repr__(self):
        return f"<ExternalId source={self.source!r} external_id={self.external_id!r}>"