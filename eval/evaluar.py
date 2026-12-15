"""Evaluacion del extractor de IA de LeeGuia sobre conjuntos sinteticos.

Recorre data/prueba/ o data/dificil/, ejecuta el extractor del backend con
reintentos y respaldo opcional (Gemini directo u OpenRouter), separa
disponibilidad de exactitud, calcula latencia (media, mediana y p95),
reporta costos en USD y CLP y guarda:
- eval/resultados/<modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.csv (incremental)
- eval/resultados/<modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.md
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import time
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings  # noqa: E402
from app.ia.extractor import (  # noqa: E402
    PROVEEDORES_VALIDOS,
    VERSION_PROMPT,
    clasificar_error_reintentable,
    extraer_con_reintentos_y_respaldo,
    extraer_documento_desde_imagen,
    resolver_modelo_por_proveedor,
    resolver_respaldo,
)
from app.normalizacion import (  # noqa: E402
    normalizar_extraccion,
    normalizar_fecha,
    normalizar_folio,
    normalizar_monto,
    normalizar_rut,
)
from app.preprocesamiento import preparar_imagen_para_ia  # noqa: E402
from app.reglas import CAMPOS_CRITICOS  # noqa: E402
from app.schemas import ResultadoExtraccionIA  # noqa: E402


def _hora_actual() -> str:
    return datetime.now().strftime("%H:%M:%S")


def sanitizar_nombre_archivo(texto: str) -> str:
    limpio = re.sub(r"[^A-Za-z0-9._-]+", "_", texto.strip())
    return limpio.strip("_") or "modelo"


def es_error_429(exc: BaseException) -> bool:
    """Detecta si una excepcion corresponde a HTTP 429 / cuota."""
    return clasificar_error_reintentable(exc) == "429"


def extraer_con_reintentos(
    imagen_bytes: bytes,
    mime_type: str,
    modelo: str,
    settings: Settings,
    proveedor: str | None = None,
    max_intentos: int = 3,
    espera_base_reintento: float = 10.0,
    extractor_fn: Callable[..., ResultadoExtraccionIA] = extraer_documento_desde_imagen,
    sleep_fn: Callable[[float], None] = time.sleep,
    etiqueta_doc: str = "",
    estadisticas_out: dict[str, Any] | None = None,
) -> ResultadoExtraccionIA:
    """Envuelve extraer_con_reintentos_y_respaldo con logs con marca de hora."""
    prefijo = f"{etiqueta_doc} " if etiqueta_doc else ""

    def _log(msg: str) -> None:
        print(f"[{_hora_actual()}] {prefijo}{msg}", flush=True)

    return extraer_con_reintentos_y_respaldo(
        imagen_bytes=imagen_bytes,
        mime_type=mime_type,
        settings=settings,
        modelo_override=modelo,
        proveedor_override=proveedor,
        max_intentos=max_intentos,
        espera_base_reintento=espera_base_reintento,
        extractor_fn=extractor_fn,
        sleep_fn=sleep_fn,
        log_fn=_log,
        estadisticas_out=estadisticas_out,
    )


def normalizar_valor_campo(campo: str, valor: Any) -> str | int | None:
    if campo == "rut_emisor":
        return normalizar_rut(str(valor)) if valor is not None else None
    if campo == "folio":
        return normalizar_folio(str(valor)) if valor is not None else None
    if campo == "fecha_emision":
        return normalizar_fecha(str(valor)) if valor is not None else None
    if campo in ("neto", "iva", "total"):
        return normalizar_monto(valor)
    return valor


def comparar_documento(
    clave_doc: dict[str, Any],
    resultado: ResultadoExtraccionIA | None,
    error_msg: str | None = None,
    estadisticas: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compara los campos criticos normalizados de un documento contra clave.json."""
    stats = estadisticas or {}
    proveedor_respondio = (
        resultado.metadatos.proveedor
        if resultado is not None
        else stats.get("proveedor_respondio", "")
    )
    modelo_respondio = (
        resultado.metadatos.modelo_ia
        if resultado is not None
        else stats.get("modelo_respondio", "")
    )
    uso_respaldo = (
        bool(resultado.metadatos.uso_respaldo)
        if resultado is not None
        else bool(stats.get("uso_respaldo", False))
    )

    fila: dict[str, Any] = {
        "archivo": clave_doc["archivo"],
        "formato": clave_doc.get("formato", Path(clave_doc["archivo"]).suffix.lstrip(".")),
        "plantilla": clave_doc.get("plantilla", ""),
        "estado": "ok" if resultado is not None else "error",
        "proveedor_respondio": proveedor_respondio,
        "modelo_respondio": modelo_respondio,
        "uso_respaldo": uso_respaldo,
        "intentos": int(stats.get("intentos", 1)),
        "necesito_reintento": bool(stats.get("necesito_reintento", False)),
        "reintentos_503": int(stats.get("reintentos_503", 0)),
        "reintentos_502": int(stats.get("reintentos_502", 0)),
        "reintentos_429": int(stats.get("reintentos_429", 0)),
        "reintentos_timeout": int(stats.get("reintentos_timeout", 0)),
        "reintentos_500": int(stats.get("reintentos_500", 0)),
        "error": error_msg or "",
        "latencia_ms": resultado.metadatos.latencia_ms if resultado is not None else None,
        "tokens_entrada": resultado.metadatos.tokens_entrada if resultado is not None else None,
        "tokens_salida": resultado.metadatos.tokens_salida if resultado is not None else None,
        "costo_usd": resultado.metadatos.costo_usd if resultado is not None else None,
        "campos": {},
    }

    datos_norm = normalizar_extraccion(resultado.datos) if resultado is not None else None
    correctos = 0

    for campo in CAMPOS_CRITICOS:
        esperado = normalizar_valor_campo(campo, clave_doc.get(campo))
        if datos_norm is not None:
            bloque = getattr(datos_norm, campo)
            extraido = normalizar_valor_campo(campo, bloque.valor)
            confianza: int | None = bloque.confianza
        else:
            extraido = None
            confianza = None

        es_correcto = (extraido == esperado) and (esperado is not None)
        if es_correcto:
            correctos += 1

        fila["campos"][campo] = {
            "esperado": esperado,
            "extraido": extraido,
            "confianza": confianza,
            "correcto": es_correcto,
        }

    fila["campos_correctos"] = correctos
    fila["todos_correctos"] = (resultado is not None) and (correctos == len(CAMPOS_CRITICOS))
    return fila


def _porcentaje(numerador: int, denominador: int) -> float | None:
    if denominador == 0:
        return None
    return round((numerador / denominador) * 100.0, 2)


def _media(valores: list[int | float]) -> float | None:
    if not valores:
        return None
    return round(sum(valores) / len(valores), 2)


def _percentil(valores: list[int | float], p: float) -> float | None:
    if not valores:
        return None
    ordenados = sorted(float(v) for v in valores)
    if len(ordenados) == 1:
        return round(ordenados[0], 2)
    pos = (p / 100.0) * (len(ordenados) - 1)
    bajo = int(pos)
    alto = min(bajo + 1, len(ordenados) - 1)
    frac = pos - bajo
    resultado = ordenados[bajo] + frac * (ordenados[alto] - ordenados[bajo])
    return round(resultado, 2)


def calcular_metricas(
    resultados_docs: list[dict[str, Any]],
    umbral_confianza: int = 80,
    usd_clp: float = 950.0,
) -> dict[str, Any]:
    """Calcula disponibilidad, reintentos, latencia (media/mediana/p95), costos y exactitud.

    La exactitud por campo, exactitud global y % de documentos con todos los campos
    criticos correctos se calculan exclusivamente sobre los documentos que respondieron.
    """
    total_docs = len(resultados_docs)
    docs_respondieron = [d for d in resultados_docs if d["estado"] == "ok"]
    docs_ok = len(docs_respondieron)
    docs_error = total_docs - docs_ok
    docs_todos_ok = sum(1 for d in docs_respondieron if d["todos_correctos"])
    docs_respaldo = sum(1 for d in docs_respondieron if d.get("uso_respaldo"))

    docs_con_reintento = sum(1 for d in resultados_docs if d.get("necesito_reintento"))
    reintentos_503 = sum(int(d.get("reintentos_503", 0)) for d in resultados_docs)
    reintentos_502 = sum(int(d.get("reintentos_502", 0)) for d in resultados_docs)
    reintentos_429 = sum(int(d.get("reintentos_429", 0)) for d in resultados_docs)
    reintentos_timeout = sum(int(d.get("reintentos_timeout", 0)) for d in resultados_docs)
    reintentos_500 = sum(int(d.get("reintentos_500", 0)) for d in resultados_docs)
    reintentos_total = (
        reintentos_503 + reintentos_502 + reintentos_429 + reintentos_timeout + reintentos_500
    )

    por_campo: dict[str, dict[str, Any]] = {}
    total_campos_correctos = 0
    total_campos_evaluados = 0

    conf_alta_ok = 0
    conf_alta_total = 0
    conf_baja_ok = 0
    conf_baja_total = 0

    for campo in CAMPOS_CRITICOS:
        c_ok = 0
        c_tot = 0
        for doc in docs_respondieron:
            info = doc["campos"][campo]
            c_tot += 1
            if info["correcto"]:
                c_ok += 1

            conf = info["confianza"]
            if conf is not None:
                if conf >= umbral_confianza:
                    conf_alta_total += 1
                    if info["correcto"]:
                        conf_alta_ok += 1
                else:
                    conf_baja_total += 1
                    if info["correcto"]:
                        conf_baja_ok += 1

        por_campo[campo] = {
            "correctos": c_ok,
            "total": c_tot,
            "porcentaje": _porcentaje(c_ok, c_tot),
        }
        total_campos_correctos += c_ok
        total_campos_evaluados += c_tot

    latencias = [d["latencia_ms"] for d in docs_respondieron if d["latencia_ms"] is not None]
    tok_in = [d["tokens_entrada"] for d in docs_respondieron if d["tokens_entrada"] is not None]
    tok_out = [d["tokens_salida"] for d in docs_respondieron if d["tokens_salida"] is not None]
    tok_tot = [
        d["tokens_entrada"] + d["tokens_salida"]
        for d in docs_respondieron
        if d["tokens_entrada"] is not None and d["tokens_salida"] is not None
    ]

    costos_usd = [
        float(d["costo_usd"]) for d in docs_respondieron if d.get("costo_usd") is not None
    ]
    if costos_usd:
        costo_total_usd = sum(costos_usd)
        costo_medio_usd = costo_total_usd / len(costos_usd)
        costo_1000_usd = costo_medio_usd * 1000.0
        costos = {
            "documentos_con_costo": len(costos_usd),
            "usd_clp": usd_clp,
            "costo_medio_usd": round(costo_medio_usd, 8),
            "costo_medio_clp": round(costo_medio_usd * usd_clp, 2),
            "costo_total_usd": round(costo_total_usd, 8),
            "costo_total_clp": round(costo_total_usd * usd_clp, 2),
            "costo_1000_docs_usd": round(costo_1000_usd, 4),
            "costo_1000_docs_clp": round(costo_1000_usd * usd_clp, 0),
        }
    else:
        costos = {
            "documentos_con_costo": 0,
            "usd_clp": usd_clp,
            "costo_medio_usd": None,
            "costo_medio_clp": None,
            "costo_total_usd": None,
            "costo_total_clp": None,
            "costo_1000_docs_usd": None,
            "costo_1000_docs_clp": None,
        }

    return {
        "total_documentos": total_docs,
        "documentos_ok": docs_ok,
        "documentos_error": docs_error,
        "documentos_respaldo": docs_respaldo,
        "disponibilidad": {
            "respondieron": docs_ok,
            "total": total_docs,
            "porcentaje": _porcentaje(docs_ok, total_docs),
        },
        "documentos_con_reintento": {
            "cantidad": docs_con_reintento,
            "total": total_docs,
            "porcentaje": _porcentaje(docs_con_reintento, total_docs),
        },
        "reintentos_por_tipo": {
            "503": reintentos_503,
            "502": reintentos_502,
            "429": reintentos_429,
            "timeout": reintentos_timeout,
            "500": reintentos_500,
            "total": reintentos_total,
        },
        "exactitud_por_campo": por_campo,
        "exactitud_global": {
            "correctos": total_campos_correctos,
            "total": total_campos_evaluados,
            "porcentaje": _porcentaje(total_campos_correctos, total_campos_evaluados),
        },
        "documentos_todos_correctos": {
            "correctos": docs_todos_ok,
            "total": docs_ok,
            "porcentaje": _porcentaje(docs_todos_ok, docs_ok),
        },
        "latencia_media_ms": _media(latencias),
        "latencia_mediana_ms": _percentil(latencias, 50.0),
        "latencia_p95_ms": _percentil(latencias, 95.0),
        "tokens_entrada_medios": _media(tok_in),
        "tokens_salida_medios": _media(tok_out),
        "tokens_totales_medios": _media(tok_tot),
        "costos": costos,
        "umbral_confianza": umbral_confianza,
        "exactitud_confianza_alta": {
            "correctos": conf_alta_ok,
            "total": conf_alta_total,
            "porcentaje": _porcentaje(conf_alta_ok, conf_alta_total),
        },
        "exactitud_confianza_baja": {
            "correctos": conf_baja_ok,
            "total": conf_baja_total,
            "porcentaje": _porcentaje(conf_baja_ok, conf_baja_total),
        },
    }


def _columnas_csv() -> list[str]:
    columnas = [
        "archivo",
        "formato",
        "plantilla",
        "estado",
        "proveedor_respondio",
        "modelo_respondio",
        "uso_respaldo",
        "intentos",
        "necesito_reintento",
        "reintentos_503",
        "reintentos_502",
        "reintentos_429",
        "reintentos_timeout",
        "reintentos_500",
        "todos_correctos",
        "campos_correctos",
        "latencia_ms",
        "tokens_entrada",
        "tokens_salida",
        "costo_usd",
        "error",
    ]
    for campo in CAMPOS_CRITICOS:
        columnas.extend(
            [
                f"{campo}_esperado",
                f"{campo}_extraido",
                f"{campo}_confianza",
                f"{campo}_correcto",
            ]
        )
    return columnas


def _fila_a_dict_csv(doc: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "archivo": doc["archivo"],
        "formato": doc["formato"],
        "plantilla": doc["plantilla"],
        "estado": doc["estado"],
        "proveedor_respondio": doc.get("proveedor_respondio", ""),
        "modelo_respondio": doc.get("modelo_respondio", ""),
        "uso_respaldo": doc.get("uso_respaldo", False),
        "intentos": doc.get("intentos", 1),
        "necesito_reintento": doc.get("necesito_reintento", False),
        "reintentos_503": doc.get("reintentos_503", 0),
        "reintentos_502": doc.get("reintentos_502", 0),
        "reintentos_429": doc.get("reintentos_429", 0),
        "reintentos_timeout": doc.get("reintentos_timeout", 0),
        "reintentos_500": doc.get("reintentos_500", 0),
        "todos_correctos": doc["todos_correctos"],
        "campos_correctos": doc["campos_correctos"],
        "latencia_ms": doc["latencia_ms"] if doc["latencia_ms"] is not None else "",
        "tokens_entrada": doc["tokens_entrada"] if doc["tokens_entrada"] is not None else "",
        "tokens_salida": doc["tokens_salida"] if doc["tokens_salida"] is not None else "",
        "costo_usd": f"{doc['costo_usd']:.8f}" if doc.get("costo_usd") is not None else "",
        "error": doc["error"],
    }
    for campo in CAMPOS_CRITICOS:
        info = doc["campos"][campo]
        row[f"{campo}_esperado"] = info["esperado"] if info["esperado"] is not None else ""
        row[f"{campo}_extraido"] = info["extraido"] if info["extraido"] is not None else ""
        row[f"{campo}_confianza"] = info["confianza"] if info["confianza"] is not None else ""
        row[f"{campo}_correcto"] = info["correcto"]
    return row


def inicializar_csv_detalle(ruta_csv: Path) -> None:
    """Crea el archivo CSV con su encabezado antes de iniciar el recorrido."""
    ruta_csv.parent.mkdir(parents=True, exist_ok=True)
    with ruta_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=_columnas_csv())
        writer.writeheader()
        f.flush()


def agregar_fila_csv_detalle(ruta_csv: Path, doc: dict[str, Any]) -> None:
    """Agrega una fila al CSV de forma incremental y vacia el buffer a disco."""
    with ruta_csv.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=_columnas_csv())
        writer.writerow(_fila_a_dict_csv(doc))
        f.flush()


def escribir_csv_detalle(ruta_csv: Path, resultados_docs: list[dict[str, Any]]) -> None:
    inicializar_csv_detalle(ruta_csv)
    for doc in resultados_docs:
        agregar_fila_csv_detalle(ruta_csv, doc)


def _fmt_pct(valor: float | None) -> str:
    if valor is None:
        return "N/A"
    return f"{valor:.2f} %"


def _fmt_num(valor: float | None, sufijo: str = "") -> str:
    if valor is None:
        return "N/A"
    return f"{valor:.1f}{sufijo}"


def _fmt_usd(valor: float | None, decimales: int = 6) -> str:
    if valor is None:
        return "N/A"
    return f"USD {valor:.{decimales}f}"


def _fmt_clp(valor: float | None, decimales: int = 2) -> str:
    if valor is None:
        return "N/A"
    if decimales == 0:
        return "CLP " + f"{round(valor):,}".replace(",", ".")
    entero, frac = f"{valor:,.{decimales}f}".split(".")
    return f"CLP {entero.replace(',', '.')},{frac}"


def construir_resumen_markdown(
    proveedor: str,
    modelo: str,
    conjunto: str,
    fecha_hora: str,
    metricas: dict[str, Any],
    resultados_docs: list[dict[str, Any]],
    ruta_csv: Path,
    respaldo_desc: str = "",
) -> str:
    umbral = metricas["umbral_confianza"]
    disp = metricas["disponibilidad"]
    reint_docs = metricas["documentos_con_reintento"]
    reint_tipo = metricas["reintentos_por_tipo"]
    glob = metricas["exactitud_global"]
    docs_all = metricas["documentos_todos_correctos"]
    conf_alta = metricas["exactitud_confianza_alta"]
    conf_baja = metricas["exactitud_confianza_baja"]
    costos = metricas["costos"]

    lineas = [
        f"# Evaluacion de extraccion: {modelo} ({conjunto})",
        "",
        f"- Fecha y hora: {fecha_hora}",
        f"- Conjunto: `{conjunto}`",
        f"- Proveedor principal: `{proveedor}`",
        f"- Modelo principal: `{modelo}`",
        f"- Respaldo configurado: `{respaldo_desc or 'no configurado'}`",
        f"- Version de prompt: `{VERSION_PROMPT}`",
        f"- Detalle CSV: `{ruta_csv.name}`",
        "",
        "## Disponibilidad y reintentos",
        "",
        "| Metrica | Resultado |",
        "| --- | --- |",
        f"| Disponibilidad (respondieron dentro de los intentos) | {_fmt_pct(disp['porcentaje'])} ({disp['respondieron']}/{disp['total']}) |",
        f"| Documentos fallidos (sin respuesta tras reintentos) | {metricas['documentos_error']}/{metricas['total_documentos']} |",
        f"| Documentos resueltos con respaldo | {metricas['documentos_respaldo']} |",
        f"| Documentos que necesitaron reintento | {reint_docs['cantidad']}/{reint_docs['total']} ({_fmt_pct(reint_docs['porcentaje'])}) |",
        f"| Total de reintentos por 503 | {reint_tipo['503']} |",
        f"| Total de reintentos por 502 | {reint_tipo['502']} |",
        f"| Total de reintentos por 429 | {reint_tipo['429']} |",
        f"| Total de reintentos por timeout | {reint_tipo['timeout']} |",
        f"| Total de reintentos por 500 | {reint_tipo['500']} |",
        f"| Total de reintentos | {reint_tipo['total']} |",
        "",
        "## Exactitud de lectura (solo sobre documentos que respondieron)",
        "",
        "| Metrica | Resultado |",
        "| --- | --- |",
        f"| Documentos considerados para exactitud | {metricas['documentos_ok']} |",
        f"| Exactitud global (campos criticos) | {_fmt_pct(glob['porcentaje'])} ({glob['correctos']}/{glob['total']}) |",
        f"| Documentos con todos los campos criticos correctos | {_fmt_pct(docs_all['porcentaje'])} ({docs_all['correctos']}/{docs_all['total']}) |",
        "",
        "### Exactitud por campo critico",
        "",
        "| Campo | Correctos | Total | Exactitud |",
        "| --- | ---: | ---: | ---: |",
    ]

    for campo in CAMPOS_CRITICOS:
        info = metricas["exactitud_por_campo"][campo]
        lineas.append(
            f"| `{campo}` | {info['correctos']} | {info['total']} | {_fmt_pct(info['porcentaje'])} |"
        )

    lineas.extend(
        [
            "",
            f"### Exactitud por nivel de confianza (umbral {umbral})",
            "",
            "| Grupo de confianza | Correctos | Total | Exactitud |",
            "| --- | ---: | ---: | ---: |",
            f"| Confianza >= {umbral} | {conf_alta['correctos']} | {conf_alta['total']} | {_fmt_pct(conf_alta['porcentaje'])} |",
            f"| Confianza < {umbral} | {conf_baja['correctos']} | {conf_baja['total']} | {_fmt_pct(conf_baja['porcentaje'])} |",
            "",
            "## Latencia y consumo de tokens (documentos que respondieron)",
            "",
            "| Metrica | Resultado |",
            "| --- | --- |",
            f"| Latencia media | {_fmt_num(metricas['latencia_media_ms'], ' ms')} |",
            f"| Latencia mediana (p50) | {_fmt_num(metricas['latencia_mediana_ms'], ' ms')} |",
            f"| Latencia p95 | {_fmt_num(metricas['latencia_p95_ms'], ' ms')} |",
            f"| Tokens de entrada medios | {_fmt_num(metricas['tokens_entrada_medios'])} |",
            f"| Tokens de salida medios | {_fmt_num(metricas['tokens_salida_medios'])} |",
            f"| Tokens totales medios | {_fmt_num(metricas['tokens_totales_medios'])} |",
            "",
            f"## Costos (tipo de cambio USD_CLP = {costos['usd_clp']:g})",
            "",
            "| Metrica | USD | CLP |",
            "| --- | ---: | ---: |",
            f"| Documentos con costo informado | {costos['documentos_con_costo']}/{metricas['documentos_ok']} | - |",
            f"| Costo medio por documento | {_fmt_usd(costos['costo_medio_usd'], 6)} | {_fmt_clp(costos['costo_medio_clp'], 2)} |",
            f"| Costo total de la evaluacion | {_fmt_usd(costos['costo_total_usd'], 6)} | {_fmt_clp(costos['costo_total_clp'], 2)} |",
            f"| Costo estimado por 1.000 documentos | {_fmt_usd(costos['costo_1000_docs_usd'], 4)} | {_fmt_clp(costos['costo_1000_docs_clp'], 0)} |",
        ]
    )

    fallos_lectura = [
        d for d in resultados_docs if d["estado"] == "ok" and not d["todos_correctos"]
    ]
    if fallos_lectura:
        lineas.extend(
            [
                "",
                "## Discrepancias de lectura",
                "",
                "| Archivo | Proveedor / Modelo | Campos correctos | Detalle |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for doc in fallos_lectura:
            malos = [
                f"{c}: esperado={doc['campos'][c]['esperado']} vs extraido={doc['campos'][c]['extraido']} (conf={doc['campos'][c]['confianza']})"
                for c in CAMPOS_CRITICOS
                if not doc["campos"][c]["correcto"]
            ]
            lineas.append(
                f"| `{doc['archivo']}` | `{doc['proveedor_respondio']}/{doc['modelo_respondio']}` | {doc['campos_correctos']}/{len(CAMPOS_CRITICOS)} | {'; '.join(malos)} |"
            )

    fallos_api = [d for d in resultados_docs if d["estado"] == "error"]
    if fallos_api:
        lineas.extend(
            [
                "",
                "## Documentos fallidos por error de API o timeout",
                "",
                "| Archivo | Intentos | Detalle |",
                "| --- | ---: | --- |",
            ]
        )
        for doc in fallos_api:
            detalle = doc["error"].replace("|", "/").replace("\n", " ")
            lineas.append(f"| `{doc['archivo']}` | {doc['intentos']} | {detalle} |")

    lineas.append("")
    return "\n".join(lineas)


def _normalizar_lista_archivos(archivos: list[str] | None) -> list[str] | None:
    if not archivos:
        return None
    resultado: list[str] = []
    for item in archivos:
        for parte in item.split(","):
            limpio = parte.strip()
            if limpio:
                resultado.append(Path(limpio).name)
    return resultado or None


def evaluar_conjunto(
    dir_prueba: Path,
    dir_salida: Path,
    modelo: str,
    proveedor: str | None = None,
    conjunto: str = "prueba",
    pausa: float = 5.0,
    umbral_confianza: int = 80,
    max_intentos: int = 3,
    espera_base_reintento: float | None = None,
    archivos: list[str] | None = None,
    limite: int | None = None,
    settings: Settings | None = None,
    extractor_fn: Callable[..., ResultadoExtraccionIA] = extraer_documento_desde_imagen,
    sleep_fn: Callable[[float], None] = time.sleep,
    fecha_str: str | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    """Ejecuta la evaluacion completa sobre dir_prueba guardando el CSV incrementalmente."""
    ruta_clave = dir_prueba / "clave.json"
    if not ruta_clave.exists():
        raise FileNotFoundError(
            f"No se encontro {ruta_clave}. Genera primero el dataset con data/generar_dataset.py."
        )

    clave = json.loads(ruta_clave.read_text(encoding="utf-8"))
    documentos = clave.get("documentos", [])

    filtro_archivos = _normalizar_lista_archivos(archivos)
    if filtro_archivos is not None:
        por_nombre = {d["archivo"]: d for d in documentos}
        faltantes = [n for n in filtro_archivos if n not in por_nombre]
        if faltantes:
            raise ValueError(
                f"Archivos no encontrados en {ruta_clave}: {', '.join(faltantes)}"
            )
        documentos = [por_nombre[n] for n in filtro_archivos]

    if limite is not None:
        documentos = documentos[:limite]

    cfg = settings or get_settings()
    proveedor_efectivo = (proveedor or cfg.proveedor_ia).strip().lower()
    respaldo = resolver_respaldo(cfg, proveedor_efectivo, modelo)
    respaldo_desc = f"{respaldo[0]}/{respaldo[1]}" if respaldo else ""

    espera_reintento = (
        espera_base_reintento
        if espera_base_reintento is not None
        else max(pausa * 2.0, 10.0)
    )

    fecha_hora = fecha_str or datetime.now().strftime("%Y-%m-%d_%H%M")
    prefijo = (
        f"{sanitizar_nombre_archivo(modelo)}_"
        f"{sanitizar_nombre_archivo(conjunto)}_"
        f"{fecha_hora}"
    )
    dir_salida.mkdir(parents=True, exist_ok=True)
    ruta_csv = dir_salida / f"{prefijo}.csv"
    ruta_md = dir_salida / f"{prefijo}.md"

    inicializar_csv_detalle(ruta_csv)

    resultados_docs: list[dict[str, Any]] = []
    total = len(documentos)
    print(
        f"[{_hora_actual()}] Iniciando evaluacion de {total} documentos "
        f"(conjunto={conjunto}, proveedor={proveedor_efectivo}, modelo={modelo}, "
        f"respaldo={respaldo_desc or 'ninguno'}, pausa={pausa}s, "
        f"timeout={cfg.gemini_timeout_s:g}s, max_intentos={max_intentos})...",
        flush=True,
    )
    print(f"[{_hora_actual()}] Guardado incremental activo en: {ruta_csv}", flush=True)

    for idx, doc_clave in enumerate(documentos, start=1):
        nombre_archivo = doc_clave["archivo"]
        etiqueta = f"[{idx}/{total}] {nombre_archivo}"
        ruta_archivo = dir_prueba / nombre_archivo
        stats_doc: dict[str, Any] = {}
        try:
            contenido = ruta_archivo.read_bytes()
            imagen_bytes, mime_imagen = preparar_imagen_para_ia(
                contenido=contenido,
                mime_type="",
                nombre_archivo=ruta_archivo.name,
            )
            resultado_ia = extraer_con_reintentos(
                imagen_bytes=imagen_bytes,
                mime_type=mime_imagen,
                modelo=modelo,
                proveedor=proveedor_efectivo,
                settings=cfg,
                max_intentos=max_intentos,
                espera_base_reintento=espera_reintento,
                extractor_fn=extractor_fn,
                sleep_fn=sleep_fn,
                etiqueta_doc=etiqueta,
                estadisticas_out=stats_doc,
            )
            fila = comparar_documento(doc_clave, resultado_ia, estadisticas=stats_doc)
            extras: list[str] = []
            if fila["uso_respaldo"]:
                extras.append(f"respaldo: {fila['proveedor_respondio']}/{fila['modelo_respondio']}")
            if fila["costo_usd"] is not None:
                extras.append(f"USD {fila['costo_usd']:.6f}")
            sufijo = f" [{', '.join(extras)}]" if extras else ""
            print(
                f"[{_hora_actual()}] {etiqueta} -> OK "
                f"{fila['campos_correctos']}/{len(CAMPOS_CRITICOS)} correctos "
                f"({fila['latencia_ms']} ms){sufijo}",
                flush=True,
            )
        except Exception as exc:
            fila = comparar_documento(
                doc_clave,
                None,
                error_msg=str(exc),
                estadisticas=stats_doc,
            )
            print(
                f"[{_hora_actual()}] {etiqueta} -> ERROR: {exc}",
                flush=True,
            )

        resultados_docs.append(fila)
        agregar_fila_csv_detalle(ruta_csv, fila)

        if idx < total and pausa > 0:
            sleep_fn(pausa)

    metricas = calcular_metricas(
        resultados_docs,
        umbral_confianza=umbral_confianza,
        usd_clp=cfg.usd_clp,
    )

    resumen_md = construir_resumen_markdown(
        proveedor=proveedor_efectivo,
        modelo=modelo,
        conjunto=conjunto,
        fecha_hora=fecha_hora,
        metricas=metricas,
        resultados_docs=resultados_docs,
        ruta_csv=ruta_csv,
        respaldo_desc=respaldo_desc,
    )
    ruta_md.write_text(resumen_md, encoding="utf-8")

    print(
        f"[{_hora_actual()}] Evaluacion finalizada: disponibilidad "
        f"{_fmt_pct(metricas['disponibilidad']['porcentaje'])} "
        f"({metricas['documentos_ok']}/{metricas['total_documentos']}), "
        f"exactitud global sobre respondidos "
        f"{_fmt_pct(metricas['exactitud_global']['porcentaje'])}.",
        flush=True,
    )

    return metricas, ruta_csv, ruta_md


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evalua el extractor de LeeGuia sobre data/prueba/ o data/dificil/."
    )
    parser.add_argument(
        "--proveedor",
        type=str,
        choices=PROVEEDORES_VALIDOS,
        default=None,
        help="Proveedor de IA: gemini u openrouter (por defecto usa PROVEEDOR_IA de .env).",
    )
    parser.add_argument(
        "--conjunto",
        type=str,
        choices=("prueba", "dificil"),
        default="prueba",
        help="Conjunto a evaluar: prueba o dificil (por defecto: prueba).",
    )
    parser.add_argument(
        "--archivos",
        nargs="+",
        default=None,
        help="Lista opcional de nombres de archivo a evaluar (ej. doc_024.pdf doc_031.jpg).",
    )
    parser.add_argument(
        "--modelo",
        type=str,
        default=None,
        help="Nombre del modelo a evaluar (por defecto usa GEMINI_MODEL u OPENROUTER_MODEL segun el proveedor).",
    )
    parser.add_argument(
        "--pausa",
        type=float,
        default=5.0,
        help="Pausa en segundos entre llamadas a la API (por defecto: 5).",
    )
    parser.add_argument(
        "--max-intentos",
        type=int,
        default=3,
        help="Maximo de intentos por documento en el proveedor principal (por defecto: 3).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Timeout por llamada en segundos (por defecto usa GEMINI_TIMEOUT_S de .env).",
    )
    parser.add_argument(
        "--dir-prueba",
        type=Path,
        default=None,
        help="Directorio personalizado con documentos y clave.json (opcional; por defecto usa data/<conjunto>).",
    )
    parser.add_argument(
        "--dir-salida",
        type=Path,
        default=ROOT_DIR / "eval" / "resultados",
        help="Directorio donde se guardan el CSV y el resumen Markdown.",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=None,
        help="Opcional: limita la cantidad de documentos a evaluar.",
    )
    args = parser.parse_args()

    if args.max_intentos < 1:
        raise SystemExit("Error: --max-intentos debe ser al menos 1.")

    settings = get_settings()
    if args.timeout is not None:
        settings = settings.model_copy(update={"gemini_timeout_s": args.timeout})

    proveedor = (args.proveedor or settings.proveedor_ia).strip().lower()
    modelo = resolver_modelo_por_proveedor(settings, proveedor, args.modelo)
    if not modelo:
        variable = "OPENROUTER_MODEL" if proveedor == "openrouter" else "GEMINI_MODEL"
        raise SystemExit(
            f"Error: debes especificar --modelo o definir {variable} en .env."
        )

    if proveedor == "openrouter":
        api_key = settings.openrouter_api_key.get_secret_value().strip()
        if not api_key:
            raise SystemExit(
                "Error: debes configurar OPENROUTER_API_KEY en .env antes de evaluar con openrouter."
            )
    else:
        api_key = settings.gemini_api_key.get_secret_value().strip()
        if not api_key or api_key == "tu_api_key_aqui":
            raise SystemExit(
                "Error: debes configurar GEMINI_API_KEY en .env antes de evaluar con gemini."
            )

    dir_objetivo = args.dir_prueba or (ROOT_DIR / "data" / args.conjunto)

    metricas, ruta_csv, ruta_md = evaluar_conjunto(
        dir_prueba=dir_objetivo,
        dir_salida=args.dir_salida,
        modelo=modelo,
        proveedor=proveedor,
        conjunto=args.conjunto,
        pausa=args.pausa,
        umbral_confianza=settings.umbral_confianza,
        max_intentos=args.max_intentos,
        archivos=args.archivos,
        limite=args.limite,
        settings=settings,
    )

    print("")
    print(ruta_md.read_text(encoding="utf-8"))
    print(
        f"Resumen final: disponibilidad {_fmt_pct(metricas['disponibilidad']['porcentaje'])} "
        f"({metricas['documentos_ok']}/{metricas['total_documentos']}), "
        f"fallidos: {metricas['documentos_error']}, "
        f"exactitud global (respondidos): {_fmt_pct(metricas['exactitud_global']['porcentaje'])}."
    )
    print(f"Archivos generados:\n- {ruta_csv}\n- {ruta_md}")


if __name__ == "__main__":
    main()
