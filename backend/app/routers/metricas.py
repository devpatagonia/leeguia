from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import obtener_usuario_actual
from app.config import get_settings
from app.db import get_db
from app.models import Documento, EstadoDocumento, OrigenDocumento, Usuario
from app.reglas import CAMPOS_CRITICOS

router = APIRouter(tags=["Metricas"])

LINEA_BASE_MIN = 4.5
META_MIN = 1.5


class TiempoSemanaItem(BaseModel):
    semana: str
    documentos_validados: int
    tiempo_medio_min: float


class CorreccionCampoCriticoItem(BaseModel):
    campo: str
    total: int
    corregidos: int
    porcentaje_corregidos: float | None = None
    exactitud_ia_porcentaje: float | None = None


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
    horas_ahorradas_estimadas: float
    tiempo_por_semana: list[TiempoSemanaItem]
    correcciones_por_campo_critico: list[CorreccionCampoCriticoItem]
    costos: CostosMetricasResponse
    por_estado: dict[str, int]
    por_origen: dict[str, int]
    por_fuente: dict[str, int]


@router.get(
    "/metricas",
    response_model=MetricasResponse,
    summary="Calcula metricas operativas, exactitud por campo critico y costos",
)
def obtener_metricas(
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
) -> MetricasResponse:
    _ = usuario
    settings = get_settings()

    documentos = list(
        db.scalars(
            select(Documento).options(selectinload(Documento.campos))
        ).all()
    )

    por_estado = {e.value: 0 for e in EstadoDocumento}
    por_origen = {o.value: 0 for o in OrigenDocumento}
    por_fuente = {"ia": 0, "xml": 0}

    tiempos_seg: list[float] = []
    tiempos_por_semana: dict[str, list[float]] = defaultdict(list)

    conteo_campo_total: dict[str, int] = {c: 0 for c in CAMPOS_CRITICOS}
    conteo_campo_corregido: dict[str, int] = {c: 0 for c in CAMPOS_CRITICOS}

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

        if doc.estado == EstadoDocumento.VALIDADO.value:
            if doc.validado_en is not None and doc.subido_en is not None:
                seg = max(0.0, (doc.validado_en - doc.subido_en).total_seconds())
                tiempos_seg.append(seg)
                iso = doc.validado_en.isocalendar()
                clave_semana = f"{iso.year}-W{iso.week:02d}"
                tiempos_por_semana[clave_semana].append(seg / 60.0)

            for campo in doc.campos:
                if campo.nombre in conteo_campo_total:
                    conteo_campo_total[campo.nombre] += 1
                    if campo.corregido:
                        conteo_campo_corregido[campo.nombre] += 1

    if tiempos_seg:
        tiempo_medio_seg = round(sum(tiempos_seg) / len(tiempos_seg), 2)
        tiempo_medio_min = round(tiempo_medio_seg / 60.0, 2)
        reduccion_pct = round(
            ((LINEA_BASE_MIN - tiempo_medio_min) / LINEA_BASE_MIN) * 100.0,
            2,
        )
        cumple_meta: bool | None = tiempo_medio_min <= META_MIN
        ahorro_min = sum(max(0.0, LINEA_BASE_MIN - (s / 60.0)) for s in tiempos_seg)
        horas_ahorradas = round(ahorro_min / 60.0, 2)
    else:
        tiempo_medio_seg = None
        tiempo_medio_min = None
        reduccion_pct = None
        cumple_meta = None
        horas_ahorradas = 0.0

    semanas_resp = [
        TiempoSemanaItem(
            semana=sem,
            documentos_validados=len(vals),
            tiempo_medio_min=round(sum(vals) / len(vals), 2),
        )
        for sem, vals in sorted(tiempos_por_semana.items())
    ]

    correcciones_resp: list[CorreccionCampoCriticoItem] = []
    for nombre_campo in CAMPOS_CRITICOS:
        tot = conteo_campo_total[nombre_campo]
        corr = conteo_campo_corregido[nombre_campo]
        if tot > 0:
            pct_corr = round((corr / tot) * 100.0, 2)
            exact_ia = round(100.0 - pct_corr, 2)
        else:
            pct_corr = None
            exact_ia = None
        correcciones_resp.append(
            CorreccionCampoCriticoItem(
                campo=nombre_campo,
                total=tot,
                corregidos=corr,
                porcentaje_corregidos=pct_corr,
                exactitud_ia_porcentaje=exact_ia,
            )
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
        horas_ahorradas_estimadas=horas_ahorradas,
        tiempo_por_semana=semanas_resp,
        correcciones_por_campo_critico=correcciones_resp,
        costos=costos_resp,
        por_estado=por_estado,
        por_origen=por_origen,
        por_fuente=por_fuente,
    )
