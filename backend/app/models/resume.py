from sqlalchemy import ForeignKey, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from app.db.base import Base


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"),
        nullable=False
    )

    file_path: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    parsed_content: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    parsed_data: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True
    )

    embedding = mapped_column(Vector(1536), nullable=True)

    candidate = relationship(
        "Candidate",
        back_populates="resumes"
    )

    items = relationship(
        "ResumeItem",
        back_populates="resume",
        cascade="all, delete-orphan"
    )