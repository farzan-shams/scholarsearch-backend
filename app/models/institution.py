from sqlalchemy import Column, String, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base

class Institution(Base):
    __tablename__ = "institutions"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    name = Column(String, nullable=False)

    country_code = Column(String(2), nullable=True)

    ror_id = Column(String, unique=True, nullable=True)

    def __repr__(self):
        return f"<Institution id={self.id} name={self.name!r}>"