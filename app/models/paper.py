import uuid
from datetime import datetime

from sqlalchemy import Column, String, Integer, Text, DateTime, ForeignKey, text, Computed
from sqlalchemy.dialects.postgresql import UUID, TSVECTOR
from sqlalchemy.orm import relationship

from app.database import Base

class Paper(Base):
    __tablename__ = "papers"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    title = Column(Text, nullable=False)
    abstract = Column(Text, nullable=True)

    year = Column(Integer, nullable=True)

    doi = Column(String(255), unique=True, nullable=True, index=True)

    venue_id = Column(UUID(as_uuid=True), ForeignKey("venues.id"), nullable=True)

    citation_count = Column(Integer, nullable=True, default=0)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    contributor_text = Column(Text, nullable=True)

    search_vector = Column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(abstract, '')), 'B') || "
            "setweight(to_tsvector('english', coalesce(contributor_text, '')), 'C')",
            persisted=True,
        ),
        nullable=True,
    )

    normalized_title = Column(
        Text,
        Computed(
            "regexp_replace(lower(coalesce(title, '')), '[^a-z0-9\\s]', '', 'g')",
            persisted=True,
        ),
        nullable=True,
    )

    venue = relationship("Venue", back_populates="papers")
 
    author_links = relationship(
        "PaperAuthor",
        back_populates="paper",
        cascade="all, delete-orphan",
    )
 
    external_ids = relationship(
        "ExternalId",
        back_populates="paper",
        cascade="all, delete-orphan",
    )
 
    oa_locations = relationship(
        "OaLocation",
        back_populates="paper",
        cascade="all, delete-orphan",
    )
 
    def __repr__(self):
        return f"<Paper title={self.title!r} year={self.year}>"