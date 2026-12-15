"""Agrega duplicado_de y estados descartado y requiere_nueva_foto

Revision ID: 0004_duplicados_y_estados
Revises: 0003_agregar_proveedor_ia
Create Date: 2026-12-15 13:55:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_duplicados_y_estados"
down_revision: Union[str, Sequence[str], None] = "0003_agregar_proveedor_ia"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "documentos",
        "estado",
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
    )
    op.drop_constraint("ck_documentos_estado", "documentos", type_="check")
    op.create_check_constraint(
        "ck_documentos_estado",
        "documentos",
        "estado IN ('procesando', 'por_revisar', 'listo', 'validado', 'error', 'descartado', 'requiere_nueva_foto')",
    )

    op.add_column(
        "documentos",
        sa.Column("duplicado_de", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_documentos_duplicado_de",
        "documentos",
        "documentos",
        ["duplicado_de"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_documentos_duplicado_de", "documentos", ["duplicado_de"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_documentos_duplicado_de", table_name="documentos")
    op.drop_constraint("fk_documentos_duplicado_de", "documentos", type_="foreignkey")
    op.drop_column("documentos", "duplicado_de")

    op.drop_constraint("ck_documentos_estado", "documentos", type_="check")
    op.create_check_constraint(
        "ck_documentos_estado",
        "documentos",
        "estado IN ('procesando', 'por_revisar', 'listo', 'validado', 'error')",
    )
    op.alter_column(
        "documentos",
        "estado",
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
