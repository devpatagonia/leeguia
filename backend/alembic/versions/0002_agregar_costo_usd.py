"""Agrega columna costo_usd a la tabla documentos

Revision ID: 0002_agregar_costo_usd
Revises: 0001_esquema_inicial
Create Date: 2026-12-15 12:25:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_agregar_costo_usd"
down_revision: Union[str, Sequence[str], None] = "0001_esquema_inicial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documentos",
        sa.Column("costo_usd", sa.Numeric(precision=12, scale=8), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("documentos", "costo_usd")
