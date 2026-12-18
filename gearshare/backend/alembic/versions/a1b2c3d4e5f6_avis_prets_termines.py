"""Add review persistence and reservation closure fields.

Revision ID: a1b2c3d4e5f6
Revises: c1c722c2828c
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "c1c722c2828c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "avis",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("reservation_id", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.Integer(), nullable=False),
        sa.Column("commentaire", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("note BETWEEN 1 AND 5", name="ck_avis_note_1_5"),
        sa.ForeignKeyConstraint(
            ["reservation_id"],
            ["reservations.id"],
            name="fk_avis_reservation_id_reservations",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reservation_id", name="uq_avis_reservation_id"),
    )
    op.add_column(
        "items",
        sa.Column("avis_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "items",
        sa.Column("avis_total_notes", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("items", sa.Column("avis_average", sa.Numeric(3, 1), nullable=True))
    op.add_column(
        "reservations",
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("avis")
    op.drop_column("reservations", "closed_at")
    op.drop_column("items", "avis_average")
    op.drop_column("items", "avis_total_notes")
    op.drop_column("items", "avis_count")
