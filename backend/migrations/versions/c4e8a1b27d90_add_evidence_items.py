"""add evidence item tables

Revision ID: c4e8a1b27d90
Revises: 357c5f89bda6
Create Date: 2026-12-07 15:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy.vector

revision: str = "c4e8a1b27d90"
down_revision: Union[str, Sequence[str], None] = "357c5f89bda6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.alter_column("resumes", "file_path", existing_type=sa.String(length=500), nullable=True)
    op.create_table(
        "resume_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("resume_id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=1536), nullable=False),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_resume_items_id"), "resume_items", ["id"], unique=False)
    op.create_index(op.f("ix_resume_items_resume_id"), "resume_items", ["resume_id"], unique=False)
    op.create_table(
        "job_requirements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=1536), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_requirements_id"), "job_requirements", ["id"], unique=False)
    op.create_index(op.f("ix_job_requirements_job_id"), "job_requirements", ["job_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_job_requirements_job_id"), table_name="job_requirements")
    op.drop_index(op.f("ix_job_requirements_id"), table_name="job_requirements")
    op.drop_table("job_requirements")
    op.drop_index(op.f("ix_resume_items_resume_id"), table_name="resume_items")
    op.drop_index(op.f("ix_resume_items_id"), table_name="resume_items")
    op.drop_table("resume_items")
    op.alter_column("resumes", "file_path", existing_type=sa.String(length=500), nullable=False)
