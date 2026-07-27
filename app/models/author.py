from sqlalchemy import Column, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class Author(Base):
    __tablename__ = "authors"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),

    )

    display_name = Column(String(500), nullable=False)

    orcid = Column(String(50), unique=True, nullable=True, index=True)

    paper_links = relationship(
        "PaperAuthor",
        back_populates="author",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Author {self.display_name!r}>"