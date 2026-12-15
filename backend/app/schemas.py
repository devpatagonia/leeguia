from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class TipoDocumento(str, Enum):
    GUIA_DESPACHO = "guia_despacho"
    FACTURA = "factura"


class CampoTexto(BaseModel):
    valor: str | None = Field(
        default=None,
        description="Valor extraido del campo como texto, o null si no aparece.",
    )
    confianza: int = Field(
        ...,
        ge=0,
        le=100,
        description="Nivel de confianza entero entre 0 y 100.",
    )
    bbox: list[int] | None = Field(
        default=None,
        description="Caja delimitadora opcional [ymin, xmin, ymax, xmax] normalizada de 0 a 1000.",
    )


class CampoEntero(BaseModel):
    valor: int | None = Field(
        default=None,
        description="Monto entero en pesos chilenos sin puntos ni simbolos, o null si no aparece.",
    )
    confianza: int = Field(
        ...,
        ge=0,
        le=100,
        description="Nivel de confianza entero entre 0 y 100.",
    )
    bbox: list[int] | None = Field(
        default=None,
        description="Caja delimitadora opcional [ymin, xmin, ymax, xmax] normalizada de 0 a 1000.",
    )


class CampoTipoDocumento(BaseModel):
    valor: TipoDocumento | None = Field(
        default=None,
        description="Tipo de documento: guia_despacho o factura.",
    )
    confianza: int = Field(
        ...,
        ge=0,
        le=100,
        description="Nivel de confianza entero entre 0 y 100.",
    )
    bbox: list[int] | None = Field(
        default=None,
        description="Caja delimitadora opcional [ymin, xmin, ymax, xmax] normalizada de 0 a 1000.",
    )


class ItemExtraido(BaseModel):
    descripcion: str = Field(..., description="Descripcion del producto o servicio.")
    cantidad: float = Field(..., description="Cantidad despachada o facturada.")
    monto: int = Field(..., description="Monto total de la linea en pesos enteros.")


class ExtraccionDocumento(BaseModel):
    """Esquema estructurado que se solicita al modelo multimodal."""

    tipo_documento: CampoTipoDocumento
    rut_emisor: CampoTexto
    razon_social_emisor: CampoTexto
    folio: CampoTexto
    fecha_emision: CampoTexto
    rut_receptor: CampoTexto
    items: list[ItemExtraido] = Field(default_factory=list)
    neto: CampoEntero
    iva: CampoEntero
    total: CampoEntero


class SeveridadRegla(str, Enum):
    ERROR = "error"
    ADVERTENCIA = "advertencia"


class ResultadoRegla(BaseModel):
    regla: str
    campo: str
    aprobada: bool
    severidad: SeveridadRegla
    mensaje: str
    valor_actual: str | int | None = None
    valor_sugerido: str | int | None = None


class ResumenValidacion(BaseModel):
    valida: bool
    errores: list[ResultadoRegla]
    advertencias: list[ResultadoRegla]
    resultados: list[ResultadoRegla]
    campos_baja_confianza: list[str]
    estado_sugerido: Literal["listo", "por_revisar"]


class MetadatosExtraccion(BaseModel):
    proveedor: str = "gemini"
    modelo_ia: str
    version_prompt: str
    latencia_ms: int
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    costo_usd: float | None = None
    uso_respaldo: bool = False


class ResultadoExtraccionIA(BaseModel):
    datos: ExtraccionDocumento
    metadatos: MetadatosExtraccion


class RespuestaExtraccionPrueba(BaseModel):
    datos: ExtraccionDocumento
    validacion: ResumenValidacion
    metadatos: MetadatosExtraccion
