"""Agrega el estado rechazado para documentos con error del proveedor

Revision ID: 0005_estado_rechazado
Revises: 0004_duplicados_y_estados
Create Date: 2026-12-15 14:40:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005_estado_rechazado"
down_revision: Union[str, Sequence[str], None] = "0004_duplicados_y_estados"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_documentos_estado", "documentos", type_="check")
    op.create_check_constraint(
        "ck_documentos_estado",
        "documentos",
        "estado IN ('procesando', 'por_revisar', 'listo', 'validado', 'error', 'descartado', 'requiere_nueva_foto', 'rechazado')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_documentos_estado", "documentos", type_="check")
    op.create_check_constraint(
        "ck_documentos_estado",
        "documentos",
        "estado IN ('procesando', 'por_revisar', 'listo', 'validado', 'error', 'descartado', 'requiere_nueva_foto')",
    )
