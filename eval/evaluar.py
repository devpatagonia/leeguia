"""Evaluacion del extractor de IA de LeeGuia sobre el conjunto de prueba.

Recorre data/prueba/, ejecuta el mismo extractor del backend sobre cada imagen
o PDF, compara los 6 campos criticos normalizados contra clave.json y guarda:
- eval/resultados/<modelo>_<fecha>.csv (escrito incrementalmente tras cada documento)
- eval/resultados/<modelo>_<fecha>.md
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
    VERSION_PROMPT,
    ErrorExtraccionIA,
    es_error_reintentable,
    es_error_timeout,
    extraer_documento_desde_imagen,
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

_RE_RETRY_SEGUNDOS = re.compile(
    r"retry(?:\s+in|\s*delay[^\d]*)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*s",
    re.IGNORECASE,
)


def _hora_actual() -> str:
    return datetime.now().strftime("%H:%M:%S")


def sanitizar_nombre_archivo(texto: str) -> str:
    limpio = re.sub(r"[^A-Za-z0-9._-]+", "_", texto.strip())
    return limpio.strip("_") or "modelo"


def es_error_429(exc: BaseException) -> bool:
    """Detecta si una excepcion (o su cadena de causas) corresponde a HTTP 429 / cuota."""
    visitados: set[int] = set()
    actual: BaseException | None = exc
    while actual is not None and id(actual) not in visitados:
        visitados.add(id(actual))
        for attr in ("code", "status_code"):
            if getattr(actual, attr, None) == 429:
                return True
        texto = str(actual).upper()
        if "429" in texto or "RESOURCE_EXHAUSTED" in texto or "TOO MANY REQUESTS" in texto:
            return True
        actual = actual.__cause__ or actual.__context__
    return False


def _calcular_espera_reintento(
    exc: BaseException,
    intento_fallido: int,
    espera_base: float,
) -> float:
    """Calcula espera creciente entre intentos (ej. base, 2*base, 4*base)."""
    espera = espera_base * (2 ** (intento_fallido - 1))
    if es_error_429(exc):
        match = _RE_RETRY_SEGUNDOS.search(str(exc))
        if match:
            sugerido = float(match.group(1))
            espera = max(espera, sugerido + 1.0)
    return espera


def _etiqueta_error(exc: BaseException) -> str:
    if es_error_timeout(exc):
        return "timeout"
    if es_error_429(exc):
        return "429"
    texto = str(exc)
    if "503" in texto:
        return "503"
    if "500" in texto:
        return "500"
    return type(exc).__name__


def extraer_con_reintentos(
    imagen_bytes: bytes,
    mime_type: str,
    modelo: str,
    settings: Settings,
    max_intentos: int = 3,
    espera_base_reintento: float = 10.0,
    extractor_fn: Callable[..., ResultadoExtraccionIA] = extraer_documento_desde_imagen,
    sleep_fn: Callable[[float], None] = time.sleep,
    etiqueta_doc: str = "",
) -> ResultadoExtraccionIA:
    """Ejecuta el extractor y reintenta ante timeout, 429, 500 o 503 con espera creciente.

    Realiza como maximo max_intentos intentos en total (por defecto 3).
    """
    if max_intentos < 1:
        max_intentos = 1

    prefijo = f"{etiqueta_doc} " if etiqueta_doc else ""

    for intento in range(1, max_intentos + 1):
        print(
            f"[{_hora_actual()}] {prefijo}llamando a {modelo} (intento {intento}/{max_intentos})...",
            flush=True,
        )
        try:
            return extractor_fn(
                imagen_bytes=imagen_bytes,
                mime_type=mime_type,
                settings=settings,
                modelo_override=modelo,
            )
        except Exception as exc:
            if es_error_reintentable(exc) and intento < max_intentos:
                espera = _calcular_espera_reintento(exc, intento, espera_base_reintento)
                motivo = _etiqueta_error(exc)
                print(
                    f"[{_hora_actual()}] {prefijo}fallo reintentable ({motivo}) en intento "
                    f"{intento}/{max_intentos}. Esperando {espera:.1f} s...",
                    flush=True,
                )
                sleep_fn(espera)
                continue
            raise

    raise ErrorExtraccionIA(f"Se agotaron los {max_intentos} intentos de extraccion.")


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
) -> dict[str, Any]:
    """Compara los campos criticos normalizados de un documento contra clave.json."""
    fila: dict[str, Any] = {
        "archivo": clave_doc["archivo"],
        "formato": clave_doc.get("formato", Path(clave_doc["archivo"]).suffix.lstrip(".")),
        "plantilla": clave_doc.get("plantilla", ""),
        "estado": "ok" if resultado is not None else "error",
        "error": error_msg or "",
        "latencia_ms": resultado.metadatos.latencia_ms if resultado is not None else None,
        "tokens_entrada": resultado.metadatos.tokens_entrada if resultado is not None else None,
        "tokens_salida": resultado.metadatos.tokens_salida if resultado is not None else None,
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
    fila["todos_correctos"] = correctos == len(CAMPOS_CRITICOS)
    return fila


def _porcentaje(numerador: int, denominador: int) -> float | None:
    if denominador == 0:
        return None
    return round((numerador / denominador) * 100.0, 2)


def _media(valores: list[int | float]) -> float | None:
    if not valores:
        return None
    return round(sum(valores) / len(valores), 2)


def calcular_metricas(
    resultados_docs: list[dict[str, Any]],
    umbral_confianza: int = 80,
) -> dict[str, Any]:
    """Calcula las metricas agregadas de exactitud, latencia, tokens y calibracion."""
    total_docs = len(resultados_docs)
    docs_ok = sum(1 for d in resultados_docs if d["estado"] == "ok")
    docs_error = total_docs - docs_ok
    docs_todos_ok = sum(1 for d in resultados_docs if d["todos_correctos"])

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
        for doc in resultados_docs:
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

    latencias = [d["latencia_ms"] for d in resultados_docs if d["latencia_ms"] is not None]
    tok_in = [d["tokens_entrada"] for d in resultados_docs if d["tokens_entrada"] is not None]
    tok_out = [d["tokens_salida"] for d in resultados_docs if d["tokens_salida"] is not None]
    tok_tot = [
        d["tokens_entrada"] + d["tokens_salida"]
        for d in resultados_docs
        if d["tokens_entrada"] is not None and d["tokens_salida"] is not None
    ]

    return {
        "total_documentos": total_docs,
        "documentos_ok": docs_ok,
        "documentos_error": docs_error,
        "exactitud_por_campo": por_campo,
        "exactitud_global": {
            "correctos": total_campos_correctos,
            "total": total_campos_evaluados,
            "porcentaje": _porcentaje(total_campos_correctos, total_campos_evaluados),
        },
        "documentos_todos_correctos": {
            "correctos": docs_todos_ok,
            "total": total_docs,
            "porcentaje": _porcentaje(docs_todos_ok, total_docs),
        },
        "latencia_media_ms": _media(latencias),
        "tokens_entrada_medios": _media(tok_in),
        "tokens_salida_medios": _media(tok_out),
        "tokens_totales_medios": _media(tok_tot),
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
        "todos_correctos",
        "campos_correctos",
        "latencia_ms",
        "tokens_entrada",
        "tokens_salida",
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
        "todos_correctos": doc["todos_correctos"],
        "campos_correctos": doc["campos_correctos"],
        "latencia_ms": doc["latencia_ms"] if doc["latencia_ms"] is not None else "",
        "tokens_entrada": doc["tokens_entrada"] if doc["tokens_entrada"] is not None else "",
        "tokens_salida": doc["tokens_salida"] if doc["tokens_salida"] is not None else "",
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


def construir_resumen_markdown(
    modelo: str,
    fecha_ejecucion: str,
    metricas: dict[str, Any],
    resultados_docs: list[dict[str, Any]],
    ruta_csv: Path,
) -> str:
    umbral = metricas["umbral_confianza"]
    glob = metricas["exactitud_global"]
    docs_all = metricas["documentos_todos_correctos"]
    conf_alta = metricas["exactitud_confianza_alta"]
    conf_baja = metricas["exactitud_confianza_baja"]

    lineas = [
        f"# Evaluacion de extraccion: {modelo}",
        "",
        f"- Fecha: {fecha_ejecucion}",
        f"- Modelo: `{modelo}`",
        f"- Version de prompt: `{VERSION_PROMPT}`",
        (
            f"- Documentos evaluados: {metricas['total_documentos']} "
            f"(exitosos: {metricas['documentos_ok']}, fallidos: {metricas['documentos_error']})"
        ),
        f"- Detalle CSV: `{ruta_csv.name}`",
        "",
        "## Resumen general",
        "",
        "| Metrica | Resultado |",
        "| --- | --- |",
        f"| Documentos exitosos | {metricas['documentos_ok']}/{metricas['total_documentos']} |",
        f"| Documentos fallidos (error/timeout) | {metricas['documentos_error']}/{metricas['total_documentos']} |",
        f"| Exactitud global (campos criticos) | {_fmt_pct(glob['porcentaje'])} ({glob['correctos']}/{glob['total']}) |",
        f"| Documentos con todos los campos criticos correctos | {_fmt_pct(docs_all['porcentaje'])} ({docs_all['correctos']}/{docs_all['total']}) |",
        f"| Latencia media | {_fmt_num(metricas['latencia_media_ms'], ' ms')} |",
        f"| Tokens de entrada medios | {_fmt_num(metricas['tokens_entrada_medios'])} |",
        f"| Tokens de salida medios | {_fmt_num(metricas['tokens_salida_medios'])} |",
        f"| Tokens totales medios | {_fmt_num(metricas['tokens_totales_medios'])} |",
        "",
        "## Exactitud por campo critico",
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
            f"## Exactitud por nivel de confianza (umbral {umbral})",
            "",
            "| Grupo de confianza | Correctos | Total | Exactitud |",
            "| --- | ---: | ---: | ---: |",
            f"| Confianza >= {umbral} | {conf_alta['correctos']} | {conf_alta['total']} | {_fmt_pct(conf_alta['porcentaje'])} |",
            f"| Confianza < {umbral} | {conf_baja['correctos']} | {conf_baja['total']} | {_fmt_pct(conf_baja['porcentaje'])} |",
        ]
    )

    fallos = [d for d in resultados_docs if not d["todos_correctos"]]
    if fallos:
        lineas.extend(
            [
                "",
                "## Documentos con discrepancias o errores",
                "",
                "| Archivo | Estado | Campos correctos | Detalle |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for doc in fallos:
            if doc["estado"] == "error":
                detalle = doc["error"].replace("|", "/").replace("\n", " ")
            else:
                malos = [
                    f"{c}: esperado={doc['campos'][c]['esperado']} vs extraido={doc['campos'][c]['extraido']} (conf={doc['campos'][c]['confianza']})"
                    for c in CAMPOS_CRITICOS
                    if not doc["campos"][c]["correcto"]
                ]
                detalle = "; ".join(malos)
            lineas.append(
                f"| `{doc['archivo']}` | {doc['estado']} | {doc['campos_correctos']}/{len(CAMPOS_CRITICOS)} | {detalle} |"
            )

    lineas.append("")
    return "\n".join(lineas)


def evaluar_conjunto(
    dir_prueba: Path,
    dir_salida: Path,
    modelo: str,
    pausa: float = 5.0,
    umbral_confianza: int = 80,
    max_intentos: int = 3,
    espera_base_reintento: float | None = None,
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
    if limite is not None:
        documentos = documentos[:limite]

    cfg = settings or get_settings()
    espera_reintento = (
        espera_base_reintento
        if espera_base_reintento is not None
        else max(pausa * 2.0, 10.0)
    )

    fecha_ejecucion = fecha_str or datetime.now().strftime("%Y-%m-%d")
    prefijo = f"{sanitizar_nombre_archivo(modelo)}_{fecha_ejecucion}"
    dir_salida.mkdir(parents=True, exist_ok=True)
    ruta_csv = dir_salida / f"{prefijo}.csv"
    ruta_md = dir_salida / f"{prefijo}.md"

    # Crear el CSV desde el inicio para ir guardando cada fila apenas termina
    inicializar_csv_detalle(ruta_csv)

    resultados_docs: list[dict[str, Any]] = []
    total = len(documentos)
    print(
        f"[{_hora_actual()}] Iniciando evaluacion de {total} documentos con modelo "
        f"'{modelo}' (pausa={pausa}s, timeout={cfg.gemini_timeout_s:g}s, "
        f"max_intentos={max_intentos})...",
        flush=True,
    )
    print(f"[{_hora_actual()}] Guardado incremental activo en: {ruta_csv}", flush=True)

    for idx, doc_clave in enumerate(documentos, start=1):
        nombre_archivo = doc_clave["archivo"]
        etiqueta = f"[{idx}/{total}] {nombre_archivo}"
        ruta_archivo = dir_prueba / nombre_archivo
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
                settings=cfg,
                max_intentos=max_intentos,
                espera_base_reintento=espera_reintento,
                extractor_fn=extractor_fn,
                sleep_fn=sleep_fn,
                etiqueta_doc=etiqueta,
            )
            fila = comparar_documento(doc_clave, resultado_ia)
            print(
                f"[{_hora_actual()}] {etiqueta} -> OK "
                f"{fila['campos_correctos']}/{len(CAMPOS_CRITICOS)} correctos "
                f"({fila['latencia_ms']} ms)",
                flush=True,
            )
        except Exception as exc:
            fila = comparar_documento(doc_clave, None, error_msg=str(exc))
            print(
                f"[{_hora_actual()}] {etiqueta} -> ERROR: {exc}",
                flush=True,
            )

        resultados_docs.append(fila)
        agregar_fila_csv_detalle(ruta_csv, fila)

        if idx < total and pausa > 0:
            sleep_fn(pausa)

    metricas = calcular_metricas(resultados_docs, umbral_confianza=umbral_confianza)

    resumen_md = construir_resumen_markdown(
        modelo=modelo,
        fecha_ejecucion=fecha_ejecucion,
        metricas=metricas,
        resultados_docs=resultados_docs,
        ruta_csv=ruta_csv,
    )
    ruta_md.write_text(resumen_md, encoding="utf-8")

    print(
        f"[{_hora_actual()}] Evaluacion finalizada: {metricas['documentos_ok']}/{metricas['total_documentos']} "
        f"exitosos, {metricas['documentos_error']} fallidos.",
        flush=True,
    )

    return metricas, ruta_csv, ruta_md


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evalua el extractor de LeeGuia sobre data/prueba/ contra clave.json."
    )
    parser.add_argument(
        "--modelo",
        type=str,
        default=None,
        help="Nombre del modelo Gemini a evaluar (por defecto usa GEMINI_MODEL de .env).",
    )
    parser.add_argument(
        "--pausa",
        type=float,
        default=5.0,
        help="Pausa en segundos entre llamadas a la API (por defecto: 5).",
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
        default=ROOT_DIR / "data" / "prueba",
        help="Directorio con los documentos de prueba y clave.json.",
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
        help="Opcional: limita la cantidad de documentos a evaluar (util para pruebas rapidas).",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.timeout is not None:
        settings = settings.model_copy(update={"gemini_timeout_s": args.timeout})

    modelo = (args.modelo or settings.gemini_model).strip()
    if not modelo:
        raise SystemExit(
            "Error: debes especificar --modelo o definir GEMINI_MODEL en .env."
        )

    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "tu_api_key_aqui":
        raise SystemExit(
            "Error: debes configurar GEMINI_API_KEY en .env antes de correr la evaluacion."
        )

    metricas, ruta_csv, ruta_md = evaluar_conjunto(
        dir_prueba=args.dir_prueba,
        dir_salida=args.dir_salida,
        modelo=modelo,
        pausa=args.pausa,
        umbral_confianza=settings.umbral_confianza,
        limite=args.limite,
        settings=settings,
    )

    print("")
    print(ruta_md.read_text(encoding="utf-8"))
    print(
        f"Resumen final: {metricas['documentos_ok']} exitosos, "
        f"{metricas['documentos_error']} fallidos de {metricas['total_documentos']} documentos."
    )
    print(f"Archivos generados:\n- {ruta_csv}\n- {ruta_md}")


if __name__ == "__main__":
    main()
