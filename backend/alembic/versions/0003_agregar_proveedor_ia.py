"""Agrega columna proveedor_ia a la tabla documentos

Revision ID: 0003_agregar_proveedor_ia
Revises: 0002_agregar_costo_usd
Create Date: 2026-12-15 13:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_agregar_proveedor_ia"
down_revision: Union[str, Sequence[str], None] = "0002_agregar_costo_usd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documentos",
        sa.Column("proveedor_ia", sa.String(length=40), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("documentos", "proveedor_ia")
