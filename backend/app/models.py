from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class OrigenDocumento(str, Enum):
    FOTO = "foto"
    PDF = "pdf"
    XML = "xml"


class EstadoDocumento(str, Enum):
    PROCESANDO = "procesando"
    POR_REVISAR = "por_revisar"
    LISTO = "listo"
    VALIDADO = "validado"
    ERROR = "error"
    DESCARTADO = "descartado"
    REQUIERE_NUEVA_FOTO = "requiere_nueva_foto"
    RECHAZADO = "rechazado"


class MotivoCorreccion(str, Enum):
    LECTURA_IA = "lectura_ia"
    ERROR_DOCUMENTO = "error_documento"


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(50), nullable=False, default="administracion")
    acepto_privacidad_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    documentos: Mapped[list["Documento"]] = relationship(
        back_populates="usuario",
    )
    correcciones: Mapped[list["Correccion"]] = relationship(
        back_populates="usuario",
    )


class Documento(Base):
    __tablename__ = "documentos"
    __table_args__ = (
        CheckConstraint(
            "origen IN ('foto', 'pdf', 'xml')",
            name="ck_documentos_origen",
        ),
        CheckConstraint(
            "estado IN ('procesando', 'por_revisar', 'listo', 'validado', 'error', 'descartado', 'requiere_nueva_foto', 'rechazado')",
            name="ck_documentos_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuarios.id"),
        nullable=False,
        index=True,
    )
    origen: Mapped[str] = mapped_column(String(20), nullable=False)
    ruta_archivo: Mapped[str] = mapped_column(String(500), nullable=False)
    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=EstadoDocumento.PROCESANDO.value,
    )
    mensaje_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    duplicado_de: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("documentos.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    duplicado_permitido: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    # Trazabilidad del ciclo de vida de IA
    proveedor_ia: Mapped[str | None] = mapped_column(String(40), nullable=True)
    modelo_ia: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version_prompt: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tokens_entrada: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_salida: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latencia_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    costo_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 8), nullable=True)

    subido_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    abierto_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    validado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="documentos")
    documento_original: Mapped["Documento | None"] = relationship(
        "Documento",
        remote_side="Documento.id",
        foreign_keys=[duplicado_de],
    )
    campos: Mapped[list["Campo"]] = relationship(
        back_populates="documento",
        cascade="all, delete-orphan",
    )
    items: Mapped[list["Item"]] = relationship(
        back_populates="documento",
        cascade="all, delete-orphan",
    )


class Campo(Base):
    __tablename__ = "campos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    documento_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("documentos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    valor_ia: Mapped[str | None] = mapped_column(Text, nullable=True)
    confianza: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    valor_final: Mapped[str | None] = mapped_column(Text, nullable=True)
    corregido: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    documento: Mapped["Documento"] = relationship(back_populates="campos")
    correcciones: Mapped[list["Correccion"]] = relationship(
        back_populates="campo",
        cascade="all, delete-orphan",
    )


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    documento_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("documentos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    monto: Mapped[int] = mapped_column(Integer, nullable=False)

    documento: Mapped["Documento"] = relationship(back_populates="items")


class Correccion(Base):
    __tablename__ = "correcciones"
    __table_args__ = (
        CheckConstraint(
            "motivo IN ('lectura_ia', 'error_documento')",
            name="ck_correcciones_motivo",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campo_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("campos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usuario_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuarios.id"),
        nullable=False,
        index=True,
    )
    valor_anterior: Mapped[str | None] = mapped_column(Text, nullable=True)
    valor_nuevo: Mapped[str | None] = mapped_column(Text, nullable=True)
    motivo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=MotivoCorreccion.LECTURA_IA.value,
        server_default=MotivoCorreccion.LECTURA_IA.value,
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    campo: Mapped["Campo"] = relationship(back_populates="correcciones")
    usuario: Mapped["Usuario"] = relationship(back_populates="correcciones")
