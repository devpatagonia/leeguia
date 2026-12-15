"""Esquema inicial de LeeGuia

Revision ID: 0001_esquema_inicial
Revises:
Create Date: 2026-12-14 20:25:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_esquema_inicial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("rol", sa.String(length=50), nullable=False),
        sa.Column("acepto_privacidad_en", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_usuarios_email", "usuarios", ["email"], unique=True)

    op.create_table(
        "documentos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("origen", sa.String(length=20), nullable=False),
        sa.Column("ruta_archivo", sa.String(length=500), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("mensaje_error", sa.Text(), nullable=True),
        sa.Column("modelo_ia", sa.String(length=100), nullable=True),
        sa.Column("version_prompt", sa.String(length=50), nullable=True),
        sa.Column("tokens_entrada", sa.Integer(), nullable=True),
        sa.Column("tokens_salida", sa.Integer(), nullable=True),
        sa.Column("latencia_ms", sa.Integer(), nullable=True),
        sa.Column(
            "subido_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("validado_en", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "origen IN ('foto', 'pdf', 'xml')",
            name="ck_documentos_origen",
        ),
        sa.CheckConstraint(
            "estado IN ('procesando', 'por_revisar', 'listo', 'validado', 'error')",
            name="ck_documentos_estado",
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_documentos_usuario_id", "documentos", ["usuario_id"], unique=False)

    op.create_table(
        "campos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("documento_id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("valor_ia", sa.Text(), nullable=True),
        sa.Column("confianza", sa.Integer(), nullable=True),
        sa.Column("bbox", sa.JSON(), nullable=True),
        sa.Column("valor_final", sa.Text(), nullable=True),
        sa.Column(
            "corregido",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["documento_id"],
            ["documentos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_campos_documento_id", "campos", ["documento_id"], unique=False)

    op.create_table(
        "items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("documento_id", sa.Integer(), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("monto", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["documento_id"],
            ["documentos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_items_documento_id", "items", ["documento_id"], unique=False)

    op.create_table(
        "correcciones",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("campo_id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("valor_anterior", sa.Text(), nullable=True),
        sa.Column("valor_nuevo", sa.Text(), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["campo_id"],
            ["campos.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_correcciones_campo_id", "correcciones", ["campo_id"], unique=False)
    op.create_index("ix_correcciones_usuario_id", "correcciones", ["usuario_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_correcciones_usuario_id", table_name="correcciones")
    op.drop_index("ix_correcciones_campo_id", table_name="correcciones")
    op.drop_table("correcciones")

    op.drop_index("ix_items_documento_id", table_name="items")
    op.drop_table("items")

    op.drop_index("ix_campos_documento_id", table_name="campos")
    op.drop_table("campos")

    op.drop_index("ix_documentos_usuario_id", table_name="documentos")
    op.drop_table("documentos")

    op.drop_index("ix_usuarios_email", table_name="usuarios")
    op.drop_table("usuarios")
