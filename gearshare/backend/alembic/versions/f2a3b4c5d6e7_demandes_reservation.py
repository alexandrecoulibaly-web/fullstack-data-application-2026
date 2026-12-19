"""Allow pending and rejected reservation requests.

Revision ID: f2a3b4c5d6e7
Revises: d4e5f6a7b8c9
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.drop_constraint("statut_valide", type_="check")
        batch_op.create_check_constraint(
            "statut_valide",
            "statut IN ('en_attente', 'active', 'refusee', 'annulee', 'terminee')",
        )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE reservations SET statut = 'annulee' "
            "WHERE statut IN ('en_attente', 'refusee')"
        )
    )
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.drop_constraint("statut_valide", type_="check")
        batch_op.create_check_constraint(
            "statut_valide",
            "statut IN ('active', 'annulee', 'terminee')",
        )
