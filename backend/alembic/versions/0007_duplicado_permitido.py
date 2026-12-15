"""Agrega duplicado_permitido en documentos para controlar doble validacion

Revision ID: 0007_duplicado_permitido
Revises: 0006_motivo_y_abierto_en
Create Date: 2026-12-15 16:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_duplicado_permitido"
down_revision: Union[str, Sequence[str], None] = "0006_motivo_y_abierto_en"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documentos",
        sa.Column(
            "duplicado_permitido",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )


def downgrade() -> None:
    op.drop_column("documentos", "duplicado_permitido")
