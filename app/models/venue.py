from sqlalchemy import Column, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base

class Venue(Base):
    __tablename__ = "venues"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    name = Column(String(500), nullable=False)

    venue_type = Column(String(50), nullable=True)

    papers = relationship("Paper", back_populates="venue")

    def __repr__(self):
        return f"<Venue {self.name!r}>"