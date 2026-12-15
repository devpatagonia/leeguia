from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import obtener_usuario_actual
from app.config import get_settings
from app.db import get_db
from app.models import (
    Campo,
    Documento,
    EstadoDocumento,
    MotivoCorreccion,
    OrigenDocumento,
    Usuario,
)
from app.normalizacion import normalizar_monto
from app.reglas import CAMPOS_CRITICOS, evaluar_documento
from app.schemas import (
    CampoEntero,
    CampoTexto,
    CampoTipoDocumento,
    ExtraccionDocumento,
    ItemExtraido,
    TipoDocumento,
)

router = APIRouter(tags=["Metricas"])

LINEA_BASE_MIN = 4.5
META_MIN = 1.5

CAMPOS_NO_CRITICOS: tuple[str, ...] = (
    "razon_social_emisor",
    "rut_receptor",
)

MAPA_REGLA_PROVEEDOR = {
    "neto_mas_iva_igual_total": "total",
    "iva_19_porciento": "iva",
    "rut_modulo_11": "rut",
}

MAPA_CAMPO_REGLA_PROVEEDOR = {
    "total": "total",
    "iva": "iva",
    "rut_emisor": "rut",
    "rut_receptor": "rut",
}


class TiempoSemanaItem(BaseModel):
    semana: str
    documentos_validados: int
    tiempo_medio_min: float


class CorreccionCampoCriticoItem(BaseModel):
    campo: str
    total: int
    corregidos: int
    errores_documento: int = 0
    porcentaje_corregidos: float | None = None
    exactitud_ia_porcentaje: float | None = None


class ErroresProveedorResponse(BaseModel):
    total_detectados: int
    por_regla: dict[str, int]
    documentos_rechazados: int
    documentos_corregidos: int


class CostosMetricasResponse(BaseModel):
    usd_clp: float
    documentos_con_costo: int
    costo_total_usd: float | None = None
    costo_total_clp: float | None = None
    costo_medio_usd: float | None = None
    costo_medio_clp: float | None = None


class MetricasResponse(BaseModel):
    total_documentos: int
    documentos_validados: int
    linea_base_min: float
    meta_min: float
    tiempo_medio_min: float | None = None
    tiempo_medio_seg: float | None = None
    reduccion_porcentaje: float | None = None
    cumple_meta: bool | None = None
    tiempo_atencion_medio_min: float | None = None
    tiempo_atencion_medio_seg: float | None = None
    reduccion_atencion_porcentaje: float | None = None
    cumple_meta_atencion: bool | None = None
    horas_ahorradas_estimadas: float
    tiempo_por_semana: list[TiempoSemanaItem]
    tiempo_atencion_por_semana: list[TiempoSemanaItem]
    correcciones_por_campo_critico: list[CorreccionCampoCriticoItem]
    otros_campos_ia: CorreccionCampoCriticoItem
    errores_proveedor: ErroresProveedorResponse
    costos: CostosMetricasResponse
    por_estado: dict[str, int]
    por_origen: dict[str, int]
    por_fuente: dict[str, int]


def _ultima_correccion(campo: Campo):
    if not campo.correcciones:
        return None
    return max(campo.correcciones, key=lambda c: (c.creado_en, c.id))


def _reconstruir_extraccion_ia(documento: Documento) -> ExtraccionDocumento | None:
    if not documento.campos:
        return None
    mapa = {c.nombre: c for c in documento.campos}

    def val_str(nombre: str) -> tuple[str | None, int]:
        c = mapa.get(nombre)
        if c is None:
            return None, 0
        val = c.valor_ia if c.valor_ia is not None else c.valor_final
        return val, c.confianza or 0

    def val_int(nombre: str) -> tuple[int | None, int]:
        v, conf = val_str(nombre)
        return normalizar_monto(v), conf

    tipo_v, tipo_c = val_str("tipo_documento")
    tipo_enum: TipoDocumento | None = None
    if tipo_v in (TipoDocumento.GUIA_DESPACHO.value, TipoDocumento.FACTURA.value):
        tipo_enum = TipoDocumento(tipo_v)

    rut_e, rut_e_c = val_str("rut_emisor")
    razon, razon_c = val_str("razon_social_emisor")
    folio, folio_c = val_str("folio")
    fecha, fecha_c = val_str("fecha_emision")
    rut_r, rut_r_c = val_str("rut_receptor")
    neto, neto_c = val_int("neto")
    iva, iva_c = val_int("iva")
    total, total_c = val_int("total")

    items = [
        ItemExtraido(
            descripcion=it.descripcion,
            cantidad=float(it.cantidad),
            monto=int(it.monto),
        )
        for it in documento.items
    ]

    return ExtraccionDocumento(
        tipo_documento=CampoTipoDocumento(valor=tipo_enum, confianza=tipo_c),
        rut_emisor=CampoTexto(valor=rut_e, confianza=rut_e_c),
        razon_social_emisor=CampoTexto(valor=razon, confianza=razon_c),
        folio=CampoTexto(valor=folio, confianza=folio_c),
        fecha_emision=CampoTexto(valor=fecha, confianza=fecha_c),
        rut_receptor=CampoTexto(valor=rut_r, confianza=rut_r_c),
        items=items,
        neto=CampoEntero(valor=neto, confianza=neto_c),
        iva=CampoEntero(valor=iva, confianza=iva_c),
        total=CampoEntero(valor=total, confianza=total_c),
    )


def _resumir_tiempos(
    tiempos_seg: list[float],
) -> tuple[float | None, float | None, float | None, bool | None]:
    if not tiempos_seg:
        return None, None, None, None
    medio_seg = round(sum(tiempos_seg) / len(tiempos_seg), 2)
    medio_min = round(medio_seg / 60.0, 2)
    reduccion_pct = round(
        ((LINEA_BASE_MIN - medio_min) / LINEA_BASE_MIN) * 100.0,
        2,
    )
    cumple = medio_min <= META_MIN
    return medio_seg, medio_min, reduccion_pct, cumple


@router.get(
    "/metricas",
    response_model=MetricasResponse,
    summary="Calcula metricas operativas, exactitud IA por dato, errores de proveedor y costos",
)
def obtener_metricas(
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> MetricasResponse:
    _ = usuario
    settings = get_settings()

    documentos = list(
        db.scalars(
            select(Documento).options(
                selectinload(Documento.campos).selectinload(Campo.correcciones),
                selectinload(Documento.items),
            )
        ).all()
    )

    por_estado = {e.value: 0 for e in EstadoDocumento}
    por_origen = {o.value: 0 for o in OrigenDocumento}
    por_fuente = {"ia": 0, "xml": 0}

    tiempos_subida_seg: list[float] = []
    tiempos_subida_por_semana: dict[str, list[float]] = defaultdict(list)

    tiempos_atencion_seg: list[float] = []
    tiempos_atencion_por_semana: dict[str, list[float]] = defaultdict(list)
    tiempos_ahorro_seg: list[float] = []

    conteo_campo_total: dict[str, int] = {c: 0 for c in CAMPOS_CRITICOS}
    conteo_campo_corregido_ia: dict[str, int] = {c: 0 for c in CAMPOS_CRITICOS}
    conteo_campo_error_doc: dict[str, int] = {c: 0 for c in CAMPOS_CRITICOS}

    otros_total = 0
    otros_corregido_ia = 0
    otros_error_doc = 0

    errores_prov_por_regla: dict[str, int] = {"total": 0, "iva": 0, "rut": 0}
    errores_prov_total = 0
    errores_prov_rechazados = 0
    errores_prov_corregidos = 0

    costos_usd: list[float] = []

    for doc in documentos:
        if doc.estado in por_estado:
            por_estado[doc.estado] += 1
        if doc.origen in por_origen:
            por_origen[doc.origen] += 1
        if doc.origen == OrigenDocumento.XML.value:
            por_fuente["xml"] += 1
        else:
            por_fuente["ia"] += 1

        if doc.costo_usd is not None:
            costos_usd.append(float(doc.costo_usd))

        # Errores de proveedor detectados (rechazados o correcciones con motivo error_documento)
        if doc.estado not in (
            EstadoDocumento.DESCARTADO.value,
            EstadoDocumento.ERROR.value,
            EstadoDocumento.PROCESANDO.value,
        ):
            reglas_doc: set[str] = set()
            tiene_corr_error_doc = False

            for campo in doc.campos:
                ultima = _ultima_correccion(campo)
                if ultima is not None and ultima.motivo == MotivoCorreccion.ERROR_DOCUMENTO.value:
                    tiene_corr_error_doc = True
                    clave_regla = MAPA_CAMPO_REGLA_PROVEEDOR.get(campo.nombre)
                    if clave_regla:
                        reglas_doc.add(clave_regla)

            es_rechazado = doc.estado == EstadoDocumento.RECHAZADO.value
            if es_rechazado:
                errores_prov_rechazados += 1
                extraccion_ia = _reconstruir_extraccion_ia(doc)
                if extraccion_ia is not None:
                    val = evaluar_documento(
                        extraccion_ia,
                        umbral_confianza=settings.umbral_confianza,
                    )
                    for err in val.errores:
                        clave_regla = MAPA_REGLA_PROVEEDOR.get(err.regla)
                        if clave_regla:
                            reglas_doc.add(clave_regla)
            elif tiene_corr_error_doc:
                errores_prov_corregidos += 1

            for r_clave in reglas_doc:
                errores_prov_por_regla[r_clave] += 1

            if reglas_doc:
                errores_prov_total += len(reglas_doc)
            elif es_rechazado or tiene_corr_error_doc:
                errores_prov_total += 1

        # Exactitud IA y tiempos solo sobre documentos confirmados (excluye rechazados)
        if doc.estado == EstadoDocumento.VALIDADO.value:
            seg_subida: float | None = None
            seg_atencion: float | None = None

            if doc.validado_en is not None:
                iso = doc.validado_en.isocalendar()
                clave_semana = f"{iso.year}-W{iso.week:02d}"

                if doc.subido_en is not None:
                    seg_subida = max(0.0, (doc.validado_en - doc.subido_en).total_seconds())
                    tiempos_subida_seg.append(seg_subida)
                    tiempos_subida_por_semana[clave_semana].append(seg_subida / 60.0)

                if doc.abierto_en is not None:
                    seg_atencion = max(0.0, (doc.validado_en - doc.abierto_en).total_seconds())
                    tiempos_atencion_seg.append(seg_atencion)
                    tiempos_atencion_por_semana[clave_semana].append(seg_atencion / 60.0)

                if seg_atencion is not None:
                    tiempos_ahorro_seg.append(seg_atencion)
                elif seg_subida is not None:
                    tiempos_ahorro_seg.append(seg_subida)

            for campo in doc.campos:
                if campo.nombre in conteo_campo_total:
                    conteo_campo_total[campo.nombre] += 1
                    if campo.corregido:
                        ultima = _ultima_correccion(campo)
                        if (
                            ultima is not None
                            and ultima.motivo == MotivoCorreccion.ERROR_DOCUMENTO.value
                        ):
                            conteo_campo_error_doc[campo.nombre] += 1
                        else:
                            conteo_campo_corregido_ia[campo.nombre] += 1
                elif campo.nombre in CAMPOS_NO_CRITICOS:
                    otros_total += 1
                    if campo.corregido:
                        ultima = _ultima_correccion(campo)
                        if (
                            ultima is not None
                            and ultima.motivo == MotivoCorreccion.ERROR_DOCUMENTO.value
                        ):
                            otros_error_doc += 1
                        else:
                            otros_corregido_ia += 1

    tiempo_medio_seg, tiempo_medio_min, reduccion_pct, cumple_meta = _resumir_tiempos(
        tiempos_subida_seg
    )
    (
        tiempo_atencion_seg,
        tiempo_atencion_min,
        reduccion_atencion_pct,
        cumple_meta_atencion,
    ) = _resumir_tiempos(tiempos_atencion_seg)

    if tiempos_ahorro_seg:
        ahorro_min = sum(max(0.0, LINEA_BASE_MIN - (s / 60.0)) for s in tiempos_ahorro_seg)
        horas_ahorradas = round(ahorro_min / 60.0, 2)
    else:
        horas_ahorradas = 0.0

    semanas_subida_resp = [
        TiempoSemanaItem(
            semana=sem,
            documentos_validados=len(vals),
            tiempo_medio_min=round(sum(vals) / len(vals), 2),
        )
        for sem, vals in sorted(tiempos_subida_por_semana.items())
    ]

    semanas_atencion_resp = [
        TiempoSemanaItem(
            semana=sem,
            documentos_validados=len(vals),
            tiempo_medio_min=round(sum(vals) / len(vals), 2),
        )
        for sem, vals in sorted(tiempos_atencion_por_semana.items())
    ]

    correcciones_resp: list[CorreccionCampoCriticoItem] = []
    for nombre_campo in CAMPOS_CRITICOS:
        tot = conteo_campo_total[nombre_campo]
        corr_ia = conteo_campo_corregido_ia[nombre_campo]
        err_doc = conteo_campo_error_doc[nombre_campo]
        if tot > 0:
            pct_corr = round((corr_ia / tot) * 100.0, 2)
            exact_ia = round(100.0 - pct_corr, 2)
        else:
            pct_corr = None
            exact_ia = None
        correcciones_resp.append(
            CorreccionCampoCriticoItem(
                campo=nombre_campo,
                total=tot,
                corregidos=corr_ia,
                errores_documento=err_doc,
                porcentaje_corregidos=pct_corr,
                exactitud_ia_porcentaje=exact_ia,
            )
        )

    if otros_total > 0:
        otros_pct_corr: float | None = round((otros_corregido_ia / otros_total) * 100.0, 2)
        otros_exact_ia: float | None = round(100.0 - otros_pct_corr, 2)
    else:
        otros_pct_corr = None
        otros_exact_ia = None

    otros_campos_resp = CorreccionCampoCriticoItem(
        campo="otros_campos",
        total=otros_total,
        corregidos=otros_corregido_ia,
        errores_documento=otros_error_doc,
        porcentaje_corregidos=otros_pct_corr,
        exactitud_ia_porcentaje=otros_exact_ia,
    )

    usd_clp = settings.usd_clp
    if costos_usd:
        costo_total_usd = round(sum(costos_usd), 8)
        costo_medio_usd = round(costo_total_usd / len(costos_usd), 8)
        costos_resp = CostosMetricasResponse(
            usd_clp=usd_clp,
            documentos_con_costo=len(costos_usd),
            costo_total_usd=costo_total_usd,
            costo_total_clp=round(costo_total_usd * usd_clp, 2),
            costo_medio_usd=costo_medio_usd,
            costo_medio_clp=round(costo_medio_usd * usd_clp, 2),
        )
    else:
        costos_resp = CostosMetricasResponse(
            usd_clp=usd_clp,
            documentos_con_costo=0,
        )

    return MetricasResponse(
        total_documentos=len(documentos),
        documentos_validados=por_estado[EstadoDocumento.VALIDADO.value],
        linea_base_min=LINEA_BASE_MIN,
        meta_min=META_MIN,
        tiempo_medio_min=tiempo_medio_min,
        tiempo_medio_seg=tiempo_medio_seg,
        reduccion_porcentaje=reduccion_pct,
        cumple_meta=cumple_meta,
        tiempo_atencion_medio_min=tiempo_atencion_min,
        tiempo_atencion_medio_seg=tiempo_atencion_seg,
        reduccion_atencion_porcentaje=reduccion_atencion_pct,
        cumple_meta_atencion=cumple_meta_atencion,
        horas_ahorradas_estimadas=horas_ahorradas,
        tiempo_por_semana=semanas_subida_resp,
        tiempo_atencion_por_semana=semanas_atencion_resp,
        correcciones_por_campo_critico=correcciones_resp,
        otros_campos_ia=otros_campos_resp,
        errores_proveedor=ErroresProveedorResponse(
            total_detectados=errores_prov_total,
            por_regla=errores_prov_por_regla,
            documentos_rechazados=errores_prov_rechazados,
            documentos_corregidos=errores_prov_corregidos,
        ),
        costos=costos_resp,
        por_estado=por_estado,
        por_origen=por_origen,
        por_fuente=por_fuente,
    )
