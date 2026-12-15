"""Agrega motivo en correcciones y abierto_en en documentos

Revision ID: 0006_motivo_y_abierto_en
Revises: 0005_estado_rechazado
Create Date: 2026-12-15 15:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_motivo_y_abierto_en"
down_revision: Union[str, Sequence[str], None] = "0005_estado_rechazado"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documentos",
        sa.Column("abierto_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "correcciones",
        sa.Column(
            "motivo",
            sa.String(length=30),
            nullable=False,
            server_default="lectura_ia",
        ),
    )
    op.create_check_constraint(
        "ck_correcciones_motivo",
        "correcciones",
        "motivo IN ('lectura_ia', 'error_documento')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_correcciones_motivo", "correcciones", type_="check")
    op.drop_column("correcciones", "motivo")
    op.drop_column("documentos", "abierto_en")
