import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import io
import math
from pathlib import Path
import re
from typing import Literal
import uuid

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import obtener_usuario_actual
from app.config import Settings, get_settings
from app.db import get_db
from app.ia.extractor import (
    ErrorExtraccionIA,
    extraer_con_reintentos_y_respaldo,
)
from app.models import (
    Campo,
    Correccion,
    Documento,
    EstadoDocumento,
    Item,
    MotivoCorreccion,
    OrigenDocumento,
    Usuario,
)
from app.normalizacion import (
    normalizar_extraccion,
    normalizar_fecha,
    normalizar_folio,
    normalizar_monto,
    normalizar_rut,
)
from app.preprocesamiento import (
    ErrorFormatoNoSoportado,
    ErrorPreprocesamiento,
    MIME_TYPE_PDF,
    pdf_primera_pagina_a_png,
    preparar_imagen_para_ia,
    resolver_mime_type,
)
from app.reglas import evaluar_documento
from app.schemas import (
    CampoEntero,
    CampoTexto,
    CampoTipoDocumento,
    ExtraccionDocumento,
    ItemExtraido,
    ResultadoExtraccionIA,
    ResumenValidacion,
    TipoDocumento,
)
from app.xml_dte import ErrorXMLDTE, parsear_xml_dte

router = APIRouter(prefix="/documentos", tags=["Documentos"])

MAX_TAMANO_BYTES = 15 * 1024 * 1024  # 15 MB

NOMBRES_CAMPOS: tuple[str, ...] = (
    "tipo_documento",
    "rut_emisor",
    "razon_social_emisor",
    "folio",
    "fecha_emision",
    "rut_receptor",
    "neto",
    "iva",
    "total",
)

CAMPOS_ENTEROS = {"neto", "iva", "total"}

ESTADOS_IGNORADOS_DUPLICADO = {
    EstadoDocumento.DESCARTADO.value,
    EstadoDocumento.ERROR.value,
    EstadoDocumento.REQUIERE_NUEVA_FOTO.value,
    EstadoDocumento.RECHAZADO.value,
}

REGLAS_COHERENCIA_PROVEEDOR = {
    "rut_modulo_11",
    "iva_19_porciento",
    "neto_mas_iva_igual_total",
}

EXTENSIONES_MEDIA_TYPE = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".xml": "application/xml",
}


class DuplicadoInfoResponse(BaseModel):
    id: int
    tipo_documento: str | None = None
    folio: str | None = None
    subido_en: datetime
    estado: str


class CampoDocumentoResponse(BaseModel):
    id: int
    nombre: str
    valor_ia: str | None = None
    confianza: int | None = None
    bbox: list[int] | None = None
    valor_final: str | None = None
    valor_efectivo: str | None = None
    corregido: bool


class ItemDocumentoResponse(BaseModel):
    id: int
    descripcion: str
    cantidad: float
    monto: int


class CorreccionResponse(BaseModel):
    id: int
    campo_id: int
    campo_nombre: str
    usuario_id: int
    usuario_nombre: str | None = None
    valor_anterior: str | None = None
    valor_nuevo: str | None = None
    motivo: str = MotivoCorreccion.LECTURA_IA.value
    creado_en: datetime


class DocumentoResumenResponse(BaseModel):
    id: int
    usuario_nombre: str | None = None
    origen: str
    fuente: str
    estado: str
    mensaje_error: str | None = None
    duplicado_de: int | None = None
    duplicado_permitido: bool = False
    duplicado_info: DuplicadoInfoResponse | None = None
    tipo_documento: str | None = None
    rut_emisor: str | None = None
    razon_social_emisor: str | None = None
    folio: str | None = None
    fecha_emision: str | None = None
    neto: int | None = None
    iva: int | None = None
    total: int | None = None
    campos_corregidos: int = 0
    campos_dudosos: int = 0
    proveedor_ia: str | None = None
    modelo_ia: str | None = None
    costo_usd: float | None = None
    subido_en: datetime
    abierto_en: datetime | None = None
    validado_en: datetime | None = None
    tiempo_validacion_seg: float | None = None
    tiempo_validacion_min: float | None = None
    tiempo_atencion_seg: float | None = None
    tiempo_atencion_min: float | None = None


class ListaDocumentosResponse(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    total_paginas: int
    items: list[DocumentoResumenResponse]


class DocumentoDetalleResponse(BaseModel):
    id: int
    usuario_id: int
    usuario_nombre: str | None = None
    origen: str
    fuente: str
    estado: str
    mensaje_error: str | None = None
    duplicado_de: int | None = None
    duplicado_permitido: bool = False
    duplicado_info: DuplicadoInfoResponse | None = None
    proveedor_ia: str | None = None
    modelo_ia: str | None = None
    version_prompt: str | None = None
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    latencia_ms: int | None = None
    costo_usd: float | None = None
    subido_en: datetime
    abierto_en: datetime | None = None
    validado_en: datetime | None = None
    tiempo_validacion_seg: float | None = None
    tiempo_validacion_min: float | None = None
    tiempo_atencion_seg: float | None = None
    tiempo_atencion_min: float | None = None
    campos: list[CampoDocumentoResponse]
    items: list[ItemDocumentoResponse]
    validacion: ResumenValidacion | None = None
    correcciones: list[CorreccionResponse]


class CorreccionCampoRequest(BaseModel):
    valor: str | int | None = Field(
        ...,
        description="Nuevo valor corregido para el campo.",
    )
    motivo: Literal["lectura_ia", "error_documento"] | None = Field(
        default=None,
        description="Clasificacion de la correccion: lectura_ia o error_documento.",
    )


class ValidarDocumentoRequest(BaseModel):
    confirmar_duplicado: bool = Field(
        default=False,
        description="Debe enviarse en true para confirmar explicitamente un posible duplicado o re-validacion.",
    )


class PedirNuevaFotoRequest(BaseModel):
    motivo: str | None = Field(
        default=None,
        description="Motivo opcional por el cual se solicita una nueva foto.",
    )


class RechazarDocumentoRequest(BaseModel):
    motivo: str | None = Field(
        default=None,
        description="Motivo del rechazo (por ejemplo, error tributario del proveedor).",
    )


def ejecutar_extraccion_ia(
    imagen_bytes: bytes,
    mime_type: str,
    settings: Settings,
) -> ResultadoExtraccionIA:
    """Punto unico de invocacion del extractor con reintentos y respaldo (mockeable en pruebas)."""
    return extraer_con_reintentos_y_respaldo(
        imagen_bytes=imagen_bytes,
        mime_type=mime_type,
        settings=settings,
        max_intentos=3,
        espera_base_reintento=2.0,
    )


def _sanitizar_nombre_archivo(nombre: str | None, extension_defecto: str) -> str:
    base = Path(nombre or f"documento{extension_defecto}").name
    limpio = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("_")
    if not limpio:
        limpio = f"documento{extension_defecto}"
    if not Path(limpio).suffix:
        limpio += extension_defecto
    return limpio


def _guardar_archivo_upload(
    contenido: bytes,
    nombre_original: str | None,
    extension_defecto: str,
    settings: Settings,
) -> str:
    carpeta = settings.upload_path
    carpeta.mkdir(parents=True, exist_ok=True)
    sello = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    sufijo_id = uuid.uuid4().hex[:8]
    nombre_seguro = _sanitizar_nombre_archivo(nombre_original, extension_defecto)
    nombre_final = f"{sello}_{sufijo_id}_{nombre_seguro}"
    destino = carpeta / nombre_final
    destino.write_bytes(contenido)
    return nombre_final


def _valor_efectivo_campo(campo: Campo) -> str | None:
    if campo.valor_final is not None:
        return campo.valor_final
    return campo.valor_ia


def _normalizar_valor_campo_para_db(nombre: str, valor: str | int | None) -> str | None:
    if valor is None:
        return None
    if nombre in ("rut_emisor", "rut_receptor"):
        return normalizar_rut(str(valor))
    if nombre == "fecha_emision":
        return normalizar_fecha(str(valor))
    if nombre == "folio":
        return normalizar_folio(str(valor))
    if nombre in CAMPOS_ENTEROS:
        monto = normalizar_monto(valor)
        if monto is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El valor '{valor}' no es un monto entero valido para '{nombre}'.",
            )
        return str(monto)
    if nombre == "tipo_documento":
        limpio = str(valor).strip().lower()
        if limpio not in (TipoDocumento.GUIA_DESPACHO.value, TipoDocumento.FACTURA.value):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="tipo_documento debe ser 'guia_despacho' o 'factura'.",
            )
        return limpio
    texto = str(valor).strip()
    return texto or None


def _buscar_posible_duplicado(
    db: Session,
    documento_id_actual: int,
    rut_emisor: str | None,
    tipo_documento: str | None,
    folio: str | None,
) -> Documento | None:
    """Busca un documento previo activo con mismo rut_emisor, tipo_documento y folio."""
    rut_norm = normalizar_rut(rut_emisor) if rut_emisor else None
    folio_norm = normalizar_folio(folio) if folio else None
    tipo_norm = tipo_documento.strip().lower() if tipo_documento else None

    if not rut_norm or not tipo_norm or not folio_norm:
        return None

    candidatos = list(
        db.scalars(
            select(Documento)
            .where(
                Documento.id != documento_id_actual,
                Documento.estado.notin_(ESTADOS_IGNORADOS_DUPLICADO),
            )
            .options(selectinload(Documento.campos))
            .order_by(Documento.id.asc())
        ).all()
    )

    for doc in candidatos:
        mapa = {c.nombre: _valor_efectivo_campo(c) for c in doc.campos}
        c_rut = normalizar_rut(mapa.get("rut_emisor")) if mapa.get("rut_emisor") else None
        c_folio = normalizar_folio(mapa.get("folio")) if mapa.get("folio") else None
        c_tipo = (mapa.get("tipo_documento") or "").strip().lower() or None
        if c_rut == rut_norm and c_tipo == tipo_norm and c_folio == folio_norm:
            return doc

    return None


def _buscar_validado_mismo_documento(
    db: Session,
    documento: Documento,
) -> Documento | None:
    """Busca otro documento ya validado con igual rut_emisor, tipo_documento y folio."""
    mapa = {c.nombre: _valor_efectivo_campo(c) for c in documento.campos}
    rut_norm = normalizar_rut(mapa.get("rut_emisor")) if mapa.get("rut_emisor") else None
    folio_norm = normalizar_folio(mapa.get("folio")) if mapa.get("folio") else None
    tipo_norm = (mapa.get("tipo_documento") or "").strip().lower() or None

    if not rut_norm or not tipo_norm or not folio_norm:
        return None

    candidatos = list(
        db.scalars(
            select(Documento)
            .where(
                Documento.id != documento.id,
                Documento.estado == EstadoDocumento.VALIDADO.value,
            )
            .options(selectinload(Documento.campos))
            .order_by(Documento.id.asc())
        ).all()
    )

    for otro in candidatos:
        o_mapa = {c.nombre: _valor_efectivo_campo(c) for c in otro.campos}
        o_rut = normalizar_rut(o_mapa.get("rut_emisor")) if o_mapa.get("rut_emisor") else None
        o_folio = normalizar_folio(o_mapa.get("folio")) if o_mapa.get("folio") else None
        o_tipo = (o_mapa.get("tipo_documento") or "").strip().lower() or None
        if o_rut == rut_norm and o_tipo == tipo_norm and o_folio == folio_norm:
            return otro

    return None


def _construir_duplicado_info(documento: Documento) -> DuplicadoInfoResponse | None:
    orig = documento.documento_original
    if orig is None:
        return None
    mapa = {c.nombre: _valor_efectivo_campo(c) for c in orig.campos}
    return DuplicadoInfoResponse(
        id=orig.id,
        tipo_documento=mapa.get("tipo_documento"),
        folio=mapa.get("folio"),
        subido_en=orig.subido_en,
        estado=orig.estado,
    )


def _reconstruir_extraccion(documento: Documento) -> ExtraccionDocumento | None:
    """Reconstruye ExtraccionDocumento desde las filas de campos e items para evaluar reglas."""
    if not documento.campos:
        return None

    mapa: dict[str, Campo] = {c.nombre: c for c in documento.campos}

    def _conf(nombre: str) -> int:
        c = mapa.get(nombre)
        if c is None:
            return 0
        if c.corregido:
            return 100
        return int(c.confianza) if c.confianza is not None else 0

    def _bbox(nombre: str) -> list[int] | None:
        c = mapa.get(nombre)
        return c.bbox if c is not None else None

    def _val_txt(nombre: str) -> str | None:
        c = mapa.get(nombre)
        return _valor_efectivo_campo(c) if c is not None else None

    def _val_int(nombre: str) -> int | None:
        raw = _val_txt(nombre)
        return normalizar_monto(raw)

    tipo_raw = _val_txt("tipo_documento")
    tipo_enum: TipoDocumento | None = None
    if tipo_raw in (TipoDocumento.GUIA_DESPACHO.value, TipoDocumento.FACTURA.value):
        tipo_enum = TipoDocumento(tipo_raw)

    items = [
        ItemExtraido(
            descripcion=it.descripcion,
            cantidad=float(it.cantidad),
            monto=int(it.monto),
        )
        for it in documento.items
    ]

    extraccion = ExtraccionDocumento(
        tipo_documento=CampoTipoDocumento(
            valor=tipo_enum,
            confianza=_conf("tipo_documento"),
            bbox=_bbox("tipo_documento"),
        ),
        rut_emisor=CampoTexto(
            valor=_val_txt("rut_emisor"),
            confianza=_conf("rut_emisor"),
            bbox=_bbox("rut_emisor"),
        ),
        razon_social_emisor=CampoTexto(
            valor=_val_txt("razon_social_emisor"),
            confianza=_conf("razon_social_emisor"),
            bbox=_bbox("razon_social_emisor"),
        ),
        folio=CampoTexto(
            valor=_val_txt("folio"),
            confianza=_conf("folio"),
            bbox=_bbox("folio"),
        ),
        fecha_emision=CampoTexto(
            valor=_val_txt("fecha_emision"),
            confianza=_conf("fecha_emision"),
            bbox=_bbox("fecha_emision"),
        ),
        rut_receptor=CampoTexto(
            valor=_val_txt("rut_receptor"),
            confianza=_conf("rut_receptor"),
            bbox=_bbox("rut_receptor"),
        ),
        items=items,
        neto=CampoEntero(
            valor=_val_int("neto"),
            confianza=_conf("neto"),
            bbox=_bbox("neto"),
        ),
        iva=CampoEntero(
            valor=_val_int("iva"),
            confianza=_conf("iva"),
            bbox=_bbox("iva"),
        ),
        total=CampoEntero(
            valor=_val_int("total"),
            confianza=_conf("total"),
            bbox=_bbox("total"),
        ),
    )
    return normalizar_extraccion(extraccion)


def _persistir_campos_e_items(
    db: Session,
    documento: Documento,
    extraccion: ExtraccionDocumento,
) -> None:
    for nombre in NOMBRES_CAMPOS:
        bloque = getattr(extraccion, nombre)
        valor = bloque.valor
        if isinstance(valor, TipoDocumento):
            valor_str: str | None = valor.value
        elif valor is None:
            valor_str = None
        else:
            valor_str = str(valor)

        db.add(
            Campo(
                documento_id=documento.id,
                nombre=nombre,
                valor_ia=valor_str,
                confianza=int(bloque.confianza),
                bbox=bloque.bbox,
                valor_final=None,
                corregido=False,
            )
        )

    for item in extraccion.items:
        db.add(
            Item(
                documento_id=documento.id,
                descripcion=item.descripcion,
                cantidad=Decimal(str(item.cantidad)),
                monto=int(item.monto),
            )
        )


def _calcular_tiempos(documento: Documento) -> tuple[float | None, float | None]:
    if documento.validado_en is None or documento.subido_en is None:
        return None, None
    seg = max(0.0, (documento.validado_en - documento.subido_en).total_seconds())
    return round(seg, 2), round(seg / 60.0, 2)


def _calcular_tiempos_atencion(documento: Documento) -> tuple[float | None, float | None]:
    if documento.validado_en is None or documento.abierto_en is None:
        return None, None
    seg = max(0.0, (documento.validado_en - documento.abierto_en).total_seconds())
    return round(seg, 2), round(seg / 60.0, 2)


def _cargar_documento_completo(db: Session, documento_id: int) -> Documento | None:
    stmt = (
        select(Documento)
        .where(Documento.id == documento_id)
        .options(
            selectinload(Documento.usuario),
            selectinload(Documento.documento_original).selectinload(Documento.campos),
            selectinload(Documento.campos)
            .selectinload(Campo.correcciones)
            .selectinload(Correccion.usuario),
            selectinload(Documento.items),
        )
    )
    return db.scalar(stmt)


def _serializar_resumen(
    documento: Documento,
    umbral_confianza: int = 80,
) -> DocumentoResumenResponse:
    mapa = {c.nombre: _valor_efectivo_campo(c) for c in documento.campos}
    tiempo_seg, tiempo_min = _calcular_tiempos(documento)
    atencion_seg, atencion_min = _calcular_tiempos_atencion(documento)
    fuente = "xml" if documento.origen == OrigenDocumento.XML.value else "ia"
    campos_corregidos = sum(1 for c in documento.campos if c.corregido)

    campos_dudosos = 0
    if documento.estado == EstadoDocumento.POR_REVISAR.value and documento.campos:
        extraccion = _reconstruir_extraccion(documento)
        if extraccion is not None:
            validacion = evaluar_documento(extraccion, umbral_confianza=umbral_confianza)
            campos_marcados = {e.campo for e in validacion.errores} | set(
                validacion.campos_baja_confianza
            )
            campos_dudosos = len(campos_marcados)

    return DocumentoResumenResponse(
        id=documento.id,
        usuario_nombre=documento.usuario.nombre if documento.usuario else None,
        origen=documento.origen,
        fuente=fuente,
        estado=documento.estado,
        mensaje_error=documento.mensaje_error,
        duplicado_de=documento.duplicado_de,
        duplicado_permitido=documento.duplicado_permitido,
        duplicado_info=_construir_duplicado_info(documento),
        tipo_documento=mapa.get("tipo_documento"),
        rut_emisor=mapa.get("rut_emisor"),
        razon_social_emisor=mapa.get("razon_social_emisor"),
        folio=mapa.get("folio"),
        fecha_emision=mapa.get("fecha_emision"),
        neto=normalizar_monto(mapa.get("neto")),
        iva=normalizar_monto(mapa.get("iva")),
        total=normalizar_monto(mapa.get("total")),
        campos_corregidos=campos_corregidos,
        campos_dudosos=campos_dudosos,
        proveedor_ia=documento.proveedor_ia,
        modelo_ia=documento.modelo_ia,
        costo_usd=float(documento.costo_usd) if documento.costo_usd is not None else None,
        subido_en=documento.subido_en,
        abierto_en=documento.abierto_en,
        validado_en=documento.validado_en,
        tiempo_validacion_seg=tiempo_seg,
        tiempo_validacion_min=tiempo_min,
        tiempo_atencion_seg=atencion_seg,
        tiempo_atencion_min=atencion_min,
    )


def _serializar_detalle(
    documento: Documento,
    umbral_confianza: int,
) -> DocumentoDetalleResponse:
    extraccion = _reconstruir_extraccion(documento)
    validacion = (
        evaluar_documento(extraccion, umbral_confianza=umbral_confianza)
        if extraccion is not None
        else None
    )

    orden_campos = {n: i for i, n in enumerate(NOMBRES_CAMPOS)}
    campos_ordenados = sorted(
        documento.campos,
        key=lambda c: orden_campos.get(c.nombre, 999),
    )

    campos_resp = [
        CampoDocumentoResponse(
            id=c.id,
            nombre=c.nombre,
            valor_ia=c.valor_ia,
            confianza=c.confianza,
            bbox=c.bbox,
            valor_final=c.valor_final,
            valor_efectivo=_valor_efectivo_campo(c),
            corregido=c.corregido,
        )
        for c in campos_ordenados
    ]

    items_resp = [
        ItemDocumentoResponse(
            id=it.id,
            descripcion=it.descripcion,
            cantidad=float(it.cantidad),
            monto=int(it.monto),
        )
        for it in sorted(documento.items, key=lambda x: x.id)
    ]

    correcciones_todas: list[CorreccionResponse] = []
    for c in campos_ordenados:
        for corr in c.correcciones:
            correcciones_todas.append(
                CorreccionResponse(
                    id=corr.id,
                    campo_id=c.id,
                    campo_nombre=c.nombre,
                    usuario_id=corr.usuario_id,
                    usuario_nombre=corr.usuario.nombre if corr.usuario else None,
                    valor_anterior=corr.valor_anterior,
                    valor_nuevo=corr.valor_nuevo,
                    motivo=corr.motivo,
                    creado_en=corr.creado_en,
                )
            )
    correcciones_todas.sort(key=lambda x: (x.creado_en, x.id))

    tiempo_seg, tiempo_min = _calcular_tiempos(documento)
    atencion_seg, atencion_min = _calcular_tiempos_atencion(documento)
    fuente = "xml" if documento.origen == OrigenDocumento.XML.value else "ia"

    return DocumentoDetalleResponse(
        id=documento.id,
        usuario_id=documento.usuario_id,
        usuario_nombre=documento.usuario.nombre if documento.usuario else None,
        origen=documento.origen,
        fuente=fuente,
        estado=documento.estado,
        mensaje_error=documento.mensaje_error,
        duplicado_de=documento.duplicado_de,
        duplicado_permitido=documento.duplicado_permitido,
        duplicado_info=_construir_duplicado_info(documento),
        proveedor_ia=documento.proveedor_ia,
        modelo_ia=documento.modelo_ia,
        version_prompt=documento.version_prompt,
        tokens_entrada=documento.tokens_entrada,
        tokens_salida=documento.tokens_salida,
        latencia_ms=documento.latencia_ms,
        costo_usd=float(documento.costo_usd) if documento.costo_usd is not None else None,
        subido_en=documento.subido_en,
        abierto_en=documento.abierto_en,
        validado_en=documento.validado_en,
        tiempo_validacion_seg=tiempo_seg,
        tiempo_validacion_min=tiempo_min,
        tiempo_atencion_seg=atencion_seg,
        tiempo_atencion_min=atencion_min,
        campos=campos_resp,
        items=items_resp,
        validacion=validacion,
        correcciones=correcciones_todas,
    )


def _fecha_referencia_documento(documento: Documento) -> date:
    mapa = {c.nombre: _valor_efectivo_campo(c) for c in documento.campos}
    fecha_txt = mapa.get("fecha_emision")
    if fecha_txt:
        try:
            return date.fromisoformat(fecha_txt)
        except ValueError:
            pass
    return documento.subido_en.date()


def _filtrar_documentos(
    db: Session,
    q: str | None = None,
    estado: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> list[Documento]:
    stmt = (
        select(Documento)
        .options(
            selectinload(Documento.usuario),
            selectinload(Documento.documento_original).selectinload(Documento.campos),
            selectinload(Documento.campos),
            selectinload(Documento.items),
        )
        .order_by(Documento.subido_en.desc(), Documento.id.desc())
    )
    if estado:
        estados = [e.strip() for e in estado.split(",") if e.strip()]
        if len(estados) == 1:
            stmt = stmt.where(Documento.estado == estados[0])
        elif estados:
            stmt = stmt.where(Documento.estado.in_(estados))

    documentos = list(db.scalars(stmt).all())
    texto_busqueda = q.strip().lower() if q else ""

    filtrados: list[Documento] = []
    for doc in documentos:
        mapa = {c.nombre: _valor_efectivo_campo(c) for c in doc.campos}

        if texto_busqueda:
            candidatos = " ".join(
                str(mapa.get(k) or "")
                for k in ("razon_social_emisor", "rut_emisor", "folio")
            ).lower()
            if texto_busqueda not in candidatos:
                continue

        if fecha_desde is not None or fecha_hasta is not None:
            fecha_ref = _fecha_referencia_documento(doc)
            if fecha_desde is not None and fecha_ref < fecha_desde:
                continue
            if fecha_hasta is not None and fecha_ref > fecha_hasta:
                continue

        filtrados.append(doc)

    return filtrados


@router.post(
    "",
    response_model=DocumentoDetalleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Sube una foto o PDF, extrae con IA, aplica reglas, detecta duplicados y guarda",
)
async def crear_documento(
    archivo: UploadFile = File(
        ...,
        description="Imagen (JPEG, PNG o WEBP) o PDF de guia de despacho o factura.",
    ),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo subido esta vacio.",
        )

    if len(contenido) > MAX_TAMANO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el tamano maximo permitido de 15 MB.",
        )

    try:
        mime_resuelto = resolver_mime_type(archivo.content_type, archivo.filename)
    except ErrorFormatoNoSoportado as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    es_pdf = mime_resuelto == MIME_TYPE_PDF
    origen = OrigenDocumento.PDF.value if es_pdf else OrigenDocumento.FOTO.value
    extension_defecto = ".pdf" if es_pdf else ".jpg"

    settings = get_settings()
    nombre_guardado = _guardar_archivo_upload(
        contenido=contenido,
        nombre_original=archivo.filename,
        extension_defecto=extension_defecto,
        settings=settings,
    )

    documento = Documento(
        usuario_id=usuario.id,
        origen=origen,
        ruta_archivo=nombre_guardado,
        estado=EstadoDocumento.PROCESANDO.value,
        subido_en=datetime.now(timezone.utc),
    )
    db.add(documento)
    db.commit()
    db.refresh(documento)

    try:
        imagen_bytes, mime_imagen = preparar_imagen_para_ia(
            contenido=contenido,
            mime_type=mime_resuelto,
            nombre_archivo=archivo.filename,
        )
        resultado_ia = await run_in_threadpool(
            ejecutar_extraccion_ia,
            imagen_bytes=imagen_bytes,
            mime_type=mime_imagen,
            settings=settings,
        )
    except (ErrorPreprocesamiento, ErrorExtraccionIA, Exception) as exc:
        documento.estado = EstadoDocumento.ERROR.value
        documento.mensaje_error = str(exc)
        db.commit()
        doc_recargado = _cargar_documento_completo(db, documento.id)
        assert doc_recargado is not None
        return _serializar_detalle(doc_recargado, settings.umbral_confianza)

    datos_normalizados = normalizar_extraccion(resultado_ia.datos)
    validacion = evaluar_documento(
        datos_normalizados,
        umbral_confianza=settings.umbral_confianza,
    )

    tipo_val = (
        datos_normalizados.tipo_documento.valor.value
        if datos_normalizados.tipo_documento.valor is not None
        else None
    )
    duplicado_original = _buscar_posible_duplicado(
        db=db,
        documento_id_actual=documento.id,
        rut_emisor=datos_normalizados.rut_emisor.valor,
        tipo_documento=tipo_val,
        folio=datos_normalizados.folio.valor,
    )

    meta = resultado_ia.metadatos
    documento.proveedor_ia = meta.proveedor
    documento.modelo_ia = meta.modelo_ia
    documento.version_prompt = meta.version_prompt
    documento.tokens_entrada = meta.tokens_entrada
    documento.tokens_salida = meta.tokens_salida
    documento.latencia_ms = meta.latencia_ms
    documento.costo_usd = (
        Decimal(f"{meta.costo_usd:.8f}") if meta.costo_usd is not None else None
    )
    documento.duplicado_de = duplicado_original.id if duplicado_original else None
    documento.estado = (
        EstadoDocumento.POR_REVISAR.value
        if duplicado_original is not None
        else validacion.estado_sugerido
    )
    documento.mensaje_error = None

    _persistir_campos_e_items(db, documento, datos_normalizados)
    db.commit()

    doc_recargado = _cargar_documento_completo(db, documento.id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.post(
    "/xml",
    response_model=DocumentoDetalleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Importa un XML de DTE del SII sin IA (confianza 100, costo 0)",
)
async def importar_documento_xml(
    archivo: UploadFile = File(
        ...,
        description="Archivo XML de DTE del SII (factura o guia de despacho).",
    ),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo XML esta vacio.",
        )

    if len(contenido) > MAX_TAMANO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el tamano maximo permitido de 15 MB.",
        )

    try:
        datos_normalizados, latencia_ms = parsear_xml_dte(contenido)
    except ErrorXMLDTE as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    settings = get_settings()
    nombre_guardado = _guardar_archivo_upload(
        contenido=contenido,
        nombre_original=archivo.filename,
        extension_defecto=".xml",
        settings=settings,
    )

    validacion = evaluar_documento(
        datos_normalizados,
        umbral_confianza=settings.umbral_confianza,
    )

    documento = Documento(
        usuario_id=usuario.id,
        origen=OrigenDocumento.XML.value,
        ruta_archivo=nombre_guardado,
        estado=validacion.estado_sugerido,
        proveedor_ia=None,
        modelo_ia=None,
        version_prompt=None,
        tokens_entrada=0,
        tokens_salida=0,
        latencia_ms=latencia_ms,
        costo_usd=Decimal("0"),
        subido_en=datetime.now(timezone.utc),
    )
    db.add(documento)
    db.flush()

    tipo_val = (
        datos_normalizados.tipo_documento.valor.value
        if datos_normalizados.tipo_documento.valor is not None
        else None
    )
    duplicado_original = _buscar_posible_duplicado(
        db=db,
        documento_id_actual=documento.id,
        rut_emisor=datos_normalizados.rut_emisor.valor,
        tipo_documento=tipo_val,
        folio=datos_normalizados.folio.valor,
    )
    if duplicado_original is not None:
        documento.duplicado_de = duplicado_original.id
        documento.estado = EstadoDocumento.POR_REVISAR.value

    _persistir_campos_e_items(db, documento, datos_normalizados)
    db.commit()

    doc_recargado = _cargar_documento_completo(db, documento.id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.get(
    "",
    response_model=ListaDocumentosResponse,
    summary="Lista documentos con filtros y paginacion",
)
def listar_documentos(
    q: str | None = Query(
        default=None,
        description="Filtro por razon social del emisor, RUT emisor o folio.",
    ),
    estado: str | None = Query(
        default=None,
        description="Uno o varios estados separados por coma (ej. por_revisar,listo).",
    ),
    fecha_desde: date | None = Query(
        default=None,
        description="Fecha minima (YYYY-MM-DD).",
    ),
    fecha_hasta: date | None = Query(
        default=None,
        description="Fecha maxima (YYYY-MM-DD).",
    ),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> ListaDocumentosResponse:
    _ = usuario
    filtrados = _filtrar_documentos(
        db=db,
        q=q,
        estado=estado,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )
    total = len(filtrados)
    total_paginas = math.ceil(total / por_pagina) if total > 0 else 0
    inicio = (pagina - 1) * por_pagina
    pagina_docs = filtrados[inicio : inicio + por_pagina]

    settings = get_settings()
    return ListaDocumentosResponse(
        total=total,
        pagina=pagina,
        por_pagina=por_pagina,
        total_paginas=total_paginas,
        items=[_serializar_resumen(doc, settings.umbral_confianza) for doc in pagina_docs],
    )


@router.get(
    "/exportar.csv",
    summary="Exporta los documentos validados a CSV respetando filtros",
)
def exportar_documentos_csv(
    q: str | None = Query(
        default=None,
        description="Filtro por razon social del emisor, RUT emisor o folio.",
    ),
    fecha_desde: date | None = Query(
        default=None,
        description="Fecha minima (YYYY-MM-DD).",
    ),
    fecha_hasta: date | None = Query(
        default=None,
        description="Fecha maxima (YYYY-MM-DD).",
    ),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> Response:
    _ = usuario
    validados = _filtrar_documentos(
        db=db,
        q=q,
        estado=EstadoDocumento.VALIDADO.value,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )

    buffer = io.StringIO()
    columnas = [
        "id",
        "origen",
        "fuente",
        "tipo_documento",
        "rut_emisor",
        "razon_social_emisor",
        "folio",
        "fecha_emision",
        "rut_receptor",
        "neto",
        "iva",
        "total",
        "subido_en",
        "validado_en",
        "tiempo_validacion_seg",
        "campos_corregidos",
        "proveedor_ia",
        "modelo_ia",
        "costo_usd",
    ]
    writer = csv.DictWriter(buffer, fieldnames=columnas)
    writer.writeheader()

    for doc in validados:
        mapa = {c.nombre: _valor_efectivo_campo(c) for c in doc.campos}
        corregidos = sum(1 for c in doc.campos if c.corregido)
        tiempo_seg, _ = _calcular_tiempos(doc)
        fuente = "xml" if doc.origen == OrigenDocumento.XML.value else "ia"
        writer.writerow(
            {
                "id": doc.id,
                "origen": doc.origen,
                "fuente": fuente,
                "tipo_documento": mapa.get("tipo_documento") or "",
                "rut_emisor": mapa.get("rut_emisor") or "",
                "razon_social_emisor": mapa.get("razon_social_emisor") or "",
                "folio": mapa.get("folio") or "",
                "fecha_emision": mapa.get("fecha_emision") or "",
                "rut_receptor": mapa.get("rut_receptor") or "",
                "neto": mapa.get("neto") or "",
                "iva": mapa.get("iva") or "",
                "total": mapa.get("total") or "",
                "subido_en": doc.subido_en.isoformat() if doc.subido_en else "",
                "validado_en": doc.validado_en.isoformat() if doc.validado_en else "",
                "tiempo_validacion_seg": tiempo_seg if tiempo_seg is not None else "",
                "campos_corregidos": corregidos,
                "proveedor_ia": doc.proveedor_ia or "",
                "modelo_ia": doc.modelo_ia or "",
                "costo_usd": f"{float(doc.costo_usd):.8f}" if doc.costo_usd is not None else "",
            }
        )

    return Response(
        content=buffer.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="documentos_validados.csv"'
        },
    )


@router.get(
    "/{documento_id}",
    response_model=DocumentoDetalleResponse,
    summary="Obtiene detalle completo de un documento con campos, items, reglas e historial",
)
def obtener_documento(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )
    settings = get_settings()
    return _serializar_detalle(documento, settings.umbral_confianza)


@router.get(
    "/{documento_id}/archivo",
    summary="Devuelve el archivo original subido (imagen, PDF o XML)",
)
def descargar_archivo_documento(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> FileResponse:
    _ = usuario
    documento = db.get(Documento, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    settings = get_settings()
    base_dir = settings.upload_path.resolve()
    ruta_candidata = (base_dir / Path(documento.ruta_archivo).name).resolve()
    if not ruta_candidata.is_relative_to(base_dir) or not ruta_candidata.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Archivo original no encontrado en almacenamiento.",
        )

    media_type = EXTENSIONES_MEDIA_TYPE.get(
        ruta_candidata.suffix.lower(),
        "application/octet-stream",
    )
    return FileResponse(
        path=ruta_candidata,
        media_type=media_type,
        filename=ruta_candidata.name,
    )


@router.get(
    "/{documento_id}/imagen",
    summary="Devuelve la imagen renderizada del documento (PNG de primera pagina si es PDF)",
)
def obtener_imagen_documento(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> Response:
    _ = usuario
    documento = db.get(Documento, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    if documento.origen == OrigenDocumento.XML.value:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Los documentos importados desde XML no tienen imagen asociada.",
        )

    settings = get_settings()
    base_dir = settings.upload_path.resolve()
    ruta_candidata = (base_dir / Path(documento.ruta_archivo).name).resolve()
    if not ruta_candidata.is_relative_to(base_dir) or not ruta_candidata.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Archivo original no encontrado en almacenamiento.",
        )

    if documento.origen == OrigenDocumento.PDF.value or ruta_candidata.suffix.lower() == ".pdf":
        try:
            png_bytes = pdf_primera_pagina_a_png(ruta_candidata.read_bytes())
        except ErrorPreprocesamiento as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        return Response(content=png_bytes, media_type="image/png")

    media_type = EXTENSIONES_MEDIA_TYPE.get(
        ruta_candidata.suffix.lower(),
        "image/jpeg",
    )
    return FileResponse(
        path=ruta_candidata,
        media_type=media_type,
        filename=ruta_candidata.name,
    )


@router.post(
    "/{documento_id}/abrir",
    response_model=DocumentoDetalleResponse,
    summary="Registra la primera apertura del documento en P3 para medir tiempo de atencion",
)
def registrar_apertura_documento(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    if documento.abierto_en is None:
        documento.abierto_en = datetime.now(timezone.utc)
        db.commit()
        documento = _cargar_documento_completo(db, documento_id)
        assert documento is not None

    settings = get_settings()
    return _serializar_detalle(documento, settings.umbral_confianza)


@router.put(
    "/{documento_id}/campos/{nombre}",
    response_model=DocumentoDetalleResponse,
    summary="Corrige un campo, registra la correccion y vuelve a aplicar reglas",
)
def corregir_campo(
    documento_id: int,
    nombre: str,
    datos: CorreccionCampoRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    if nombre not in NOMBRES_CAMPOS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Campo '{nombre}' no valido. Campos permitidos: {', '.join(NOMBRES_CAMPOS)}.",
        )

    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    campo = next((c for c in documento.campos if c.nombre == nombre), None)
    if campo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El documento {documento_id} no tiene el campo '{nombre}'.",
        )

    settings = get_settings()
    motivo_resuelto = datos.motivo
    if motivo_resuelto is None:
        extraccion_previa = _reconstruir_extraccion(documento)
        es_error_doc = False
        if extraccion_previa is not None and (campo.confianza or 0) >= settings.umbral_confianza:
            val_previa = evaluar_documento(
                extraccion_previa,
                umbral_confianza=settings.umbral_confianza,
            )
            es_error_doc = any(
                e.campo == nombre and e.regla in REGLAS_COHERENCIA_PROVEEDOR
                for e in val_previa.errores
            )
        motivo_resuelto = (
            MotivoCorreccion.ERROR_DOCUMENTO.value
            if es_error_doc
            else MotivoCorreccion.LECTURA_IA.value
        )

    valor_anterior = _valor_efectivo_campo(campo)
    valor_nuevo = _normalizar_valor_campo_para_db(nombre, datos.valor)

    campo.valor_final = valor_nuevo
    campo.corregido = valor_nuevo != campo.valor_ia

    correccion = Correccion(
        campo_id=campo.id,
        usuario_id=usuario.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        motivo=motivo_resuelto,
    )
    db.add(correccion)
    db.flush()

    extraccion = _reconstruir_extraccion(documento)
    if (
        nombre in ("rut_emisor", "tipo_documento", "folio")
        and not documento.duplicado_permitido
    ):
        mapa_actual = {c.nombre: _valor_efectivo_campo(c) for c in documento.campos}
        dup = _buscar_posible_duplicado(
            db=db,
            documento_id_actual=documento.id,
            rut_emisor=mapa_actual.get("rut_emisor"),
            tipo_documento=mapa_actual.get("tipo_documento"),
            folio=mapa_actual.get("folio"),
        )
        documento.duplicado_de = dup.id if dup is not None else None

    if extraccion is not None and documento.estado not in (
        EstadoDocumento.VALIDADO.value,
        EstadoDocumento.DESCARTADO.value,
        EstadoDocumento.RECHAZADO.value,
    ):
        validacion = evaluar_documento(
            extraccion,
            umbral_confianza=settings.umbral_confianza,
        )
        documento.estado = (
            EstadoDocumento.POR_REVISAR.value
            if documento.duplicado_de is not None
            else validacion.estado_sugerido
        )

    db.commit()

    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.put(
    "/{documento_id}/descartar",
    response_model=DocumentoDetalleResponse,
    summary="Marca un documento como descartado (por ejemplo, un duplicado)",
)
def descartar_documento(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    documento.estado = EstadoDocumento.DESCARTADO.value
    db.commit()

    settings = get_settings()
    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.put(
    "/{documento_id}/reemplazar-original",
    response_model=DocumentoDetalleResponse,
    summary="Conserva este documento y descarta el original duplicado",
)
def reemplazar_original_duplicado(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    original: Documento | None = None
    if documento.duplicado_de is not None:
        original = db.get(Documento, documento.duplicado_de)
    if original is None:
        mapa = {c.nombre: _valor_efectivo_campo(c) for c in documento.campos}
        original = _buscar_posible_duplicado(
            db=db,
            documento_id_actual=documento.id,
            rut_emisor=mapa.get("rut_emisor"),
            tipo_documento=mapa.get("tipo_documento"),
            folio=mapa.get("folio"),
        )

    if original is not None and original.id != documento.id:
        original.estado = EstadoDocumento.DESCARTADO.value

    documento.duplicado_de = None
    settings = get_settings()
    extraccion = _reconstruir_extraccion(documento)
    if extraccion is not None and documento.estado not in (
        EstadoDocumento.VALIDADO.value,
        EstadoDocumento.DESCARTADO.value,
        EstadoDocumento.RECHAZADO.value,
    ):
        validacion = evaluar_documento(
            extraccion,
            umbral_confianza=settings.umbral_confianza,
        )
        documento.estado = validacion.estado_sugerido

    db.commit()

    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.put(
    "/{documento_id}/mantener",
    response_model=DocumentoDetalleResponse,
    summary="Declara que son documentos distintos y permite mantener ambos",
)
def mantener_documento_duplicado(
    documento_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    documento.duplicado_de = None
    documento.duplicado_permitido = True
    settings = get_settings()
    extraccion = _reconstruir_extraccion(documento)
    if extraccion is not None and documento.estado not in (
        EstadoDocumento.VALIDADO.value,
        EstadoDocumento.DESCARTADO.value,
        EstadoDocumento.RECHAZADO.value,
    ):
        validacion = evaluar_documento(
            extraccion,
            umbral_confianza=settings.umbral_confianza,
        )
        documento.estado = validacion.estado_sugerido

    db.commit()

    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.put(
    "/{documento_id}/pedir-nueva-foto",
    response_model=DocumentoDetalleResponse,
    summary="Marca el documento como requiere_nueva_foto visible en cola e historial",
)
def pedir_nueva_foto(
    documento_id: int,
    datos: PedirNuevaFotoRequest | None = Body(default=None),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    motivo = (datos.motivo.strip() if datos and datos.motivo else "") or (
        "Se solicitó una nueva foto a bodega por imagen poco legible o incompleta."
    )
    documento.estado = EstadoDocumento.REQUIERE_NUEVA_FOTO.value
    documento.mensaje_error = motivo
    db.commit()

    settings = get_settings()
    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.put(
    "/{documento_id}/rechazar",
    response_model=DocumentoDetalleResponse,
    summary="Rechaza un documento (por ejemplo, por error del proveedor) con motivo",
)
def rechazar_documento(
    documento_id: int,
    datos: RechazarDocumentoRequest | None = Body(default=None),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    motivo = (datos.motivo.strip() if datos and datos.motivo else "") or (
        "Documento rechazado por error del proveedor."
    )
    documento.estado = EstadoDocumento.RECHAZADO.value
    documento.mensaje_error = motivo
    db.commit()

    settings = get_settings()
    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)


@router.put(
    "/{documento_id}/validar",
    response_model=DocumentoDetalleResponse,
    summary="Valida y cierra un documento si todas las reglas de error aprueban",
)
def validar_documento(
    documento_id: int,
    datos: ValidarDocumentoRequest | None = Body(default=None),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> DocumentoDetalleResponse:
    _ = usuario
    confirmar_duplicado = bool(datos.confirmar_duplicado) if datos else False

    documento = _cargar_documento_completo(db, documento_id)
    if documento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Documento {documento_id} no encontrado.",
        )

    if documento.estado == EstadoDocumento.VALIDADO.value and not confirmar_duplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este documento ya fue validado anteriormente. Envia confirmar_duplicado=true si deseas reconfirmarlo.",
        )

    if documento.estado in (
        EstadoDocumento.ERROR.value,
        EstadoDocumento.DESCARTADO.value,
        EstadoDocumento.REQUIERE_NUEVA_FOTO.value,
        EstadoDocumento.RECHAZADO.value,
    ) or not documento.campos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede validar un documento en estado '{documento.estado}' o sin campos extraidos.",
        )

    if documento.duplicado_de is not None and not confirmar_duplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Posible duplicado del documento #{documento.duplicado_de}. "
                "Elige descartar este, reemplazar el original o declarar que son documentos distintos."
            ),
        )

    otro_validado = _buscar_validado_mismo_documento(db, documento)
    if otro_validado is not None and not documento.duplicado_permitido and not confirmar_duplicado:
        documento.duplicado_de = otro_validado.id
        documento.estado = EstadoDocumento.POR_REVISAR.value
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Ya existe un documento validado (#{otro_validado.id}) con el mismo RUT emisor, "
                "tipo y folio. Elige 'Son documentos distintos', descarta uno o reemplaza el original."
            ),
        )

    settings = get_settings()
    extraccion = _reconstruir_extraccion(documento)
    assert extraccion is not None
    validacion = evaluar_documento(
        extraccion,
        umbral_confianza=settings.umbral_confianza,
    )

    if not validacion.valida:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "mensaje": "No se puede validar el documento porque existen reglas con error.",
                "errores": [e.model_dump() for e in validacion.errores],
            },
        )

    for campo in documento.campos:
        if campo.valor_final is None:
            campo.valor_final = campo.valor_ia
            campo.corregido = False
        else:
            campo.corregido = campo.valor_final != campo.valor_ia

    if confirmar_duplicado:
        documento.duplicado_de = None
        documento.duplicado_permitido = True
    documento.validado_en = datetime.now(timezone.utc)
    documento.estado = EstadoDocumento.VALIDADO.value
    db.commit()

    doc_recargado = _cargar_documento_completo(db, documento_id)
    assert doc_recargado is not None
    return _serializar_detalle(doc_recargado, settings.umbral_confianza)
