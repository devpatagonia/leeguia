from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import json
import logging
import re
import time
from typing import Any

from google import genai
from google.genai import types
import httpx
from pydantic import ValidationError

try:
    import httpx2

    _TIPOS_TIMEOUT_HTTP: tuple[type[BaseException], ...] = (
        TimeoutError,
        FutureTimeoutError,
        httpx.TimeoutException,
        httpx2.TimeoutException,
    )
except ImportError:
    _TIPOS_TIMEOUT_HTTP = (
        TimeoutError,
        FutureTimeoutError,
        httpx.TimeoutException,
    )

from app.config import Settings, get_settings
from app.normalizacion import normalizar_extraccion, normalizar_monto
from app.preprocesamiento import (
    ErrorPreprocesamiento,
    MIME_TYPE_PDF,
    preparar_imagen_para_ia,
)
from app.schemas import (
    ExtraccionDocumento,
    MetadatosExtraccion,
    ResultadoExtraccionIA,
)

logger = logging.getLogger(__name__)

VERSION_PROMPT = "v1.1"

PROMPT_EXTRACCION = """Analiza la imagen de este documento tributario chileno (guia de despacho o factura) y extrae los datos solicitados en JSON.

Campos a extraer:
- tipo_documento: "guia_despacho" o "factura".
- rut_emisor, razon_social_emisor, folio, fecha_emision, rut_receptor.
- items: lista de lineas con descripcion, cantidad y monto de cada linea.
- neto, iva, total.
- Para cada campo devuelve valor, confianza (entero 0 a 100 segun legibilidad y certeza) y bbox [ymin, xmin, ymax, xmax] normalizado de 0 a 1000 sobre la imagen.
- No inventes valores: si un campo no aparece o es ilegible, devuelve valor null y confianza baja.
"""

_RE_RETRY_SEGUNDOS = re.compile(
    r"retry(?:\s+in|\s*delay[^\d]*)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*s",
    re.IGNORECASE,
)


class ErrorExtraccionIA(Exception):
    """Error controlado cuando falla la extraccion con el modelo de IA."""


class ErrorConfiguracionIA(ErrorExtraccionIA):
    """Error cuando faltan variables de entorno requeridas para llamar a la IA."""


class ErrorTimeoutIA(ErrorExtraccionIA):
    """Error controlado cuando la llamada al modelo de IA excede el timeout configurado."""


def es_error_timeout(exc: BaseException) -> bool:
    """Detecta si una excepcion (o su cadena de causas) corresponde a un timeout."""
    visitados: set[int] = set()
    actual: BaseException | None = exc
    while actual is not None and id(actual) not in visitados:
        visitados.add(id(actual))
        if isinstance(actual, (ErrorTimeoutIA, *_TIPOS_TIMEOUT_HTTP)):
            return True
        for attr in ("code", "status_code"):
            if getattr(actual, attr, None) in (408, 504):
                return True
        texto = str(actual).upper()
        if (
            "DEADLINE_EXCEEDED" in texto
            or "TIMED OUT" in texto
            or "TIMEOUT" in texto
            or "TIEMPO DE ESPERA AGOTADO" in texto
        ):
            return True
        actual = actual.__cause__ or actual.__context__
    return False


def clasificar_error_reintentable(exc: BaseException) -> str | None:
    """Clasifica un error reintentable como 'timeout', '429', '503' o '500', o None."""
    if isinstance(exc, ErrorConfiguracionIA):
        return None
    if es_error_timeout(exc):
        return "timeout"

    visitados: set[int] = set()
    actual: BaseException | None = exc
    while actual is not None and id(actual) not in visitados:
        visitados.add(id(actual))
        for attr in ("code", "status_code"):
            codigo = getattr(actual, attr, None)
            if codigo == 429:
                return "429"
            if codigo == 503:
                return "503"
            if codigo == 500:
                return "500"
            if codigo in (408, 504):
                return "timeout"

        texto = str(actual).upper()
        if "429" in texto or "RESOURCE_EXHAUSTED" in texto or "TOO MANY REQUESTS" in texto:
            return "429"
        if "503" in texto or "SERVICE UNAVAILABLE" in texto or "UNAVAILABLE" in texto:
            return "503"
        if "500" in texto or "INTERNAL SERVER ERROR" in texto:
            return "500"
        actual = actual.__cause__ or actual.__context__
    return None


def es_error_reintentable(exc: BaseException) -> bool:
    """Indica si el error es transitorio y reintentable: timeout, 429, 500 o 503."""
    return clasificar_error_reintentable(exc) is not None


def es_error_503_o_timeout(exc: BaseException) -> bool:
    """Indica si el error habilita un intento unico con GEMINI_MODEL_RESPALDO."""
    tipo = clasificar_error_reintentable(exc)
    return tipo in ("503", "timeout")


def _crear_cliente_gemini(api_key: str, timeout_s: float) -> genai.Client:
    """Construye el cliente de google-genai con timeout HTTP en milisegundos."""
    timeout_ms = max(1, int(round(timeout_s * 1000)))
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )


def _llamar_con_limite_tiempo(
    fn: Any,
    timeout_limite_s: float,
) -> Any:
    """Ejecuta una llamada bloqueante con un limite duro de tiempo sin quedar colgado."""
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_limite_s)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def _ejecutar_una_llamada(
    imagen_bytes: bytes,
    mime_type: str,
    modelo: str,
    timeout_efectivo: float,
    cfg: Settings,
    client: Any | None = None,
    uso_respaldo: bool = False,
) -> ResultadoExtraccionIA:
    cliente_propio = False
    if client is None:
        api_key = cfg.gemini_api_key.get_secret_value().strip()
        if not api_key or api_key == "tu_api_key_aqui":
            raise ErrorConfiguracionIA(
                "La variable de entorno GEMINI_API_KEY no esta configurada."
            )
        client = _crear_cliente_gemini(api_key=api_key, timeout_s=timeout_efectivo)
        cliente_propio = True

    def _invocar() -> Any:
        return client.models.generate_content(
            model=modelo,
            contents=[
                types.Part.from_bytes(data=imagen_bytes, mime_type=mime_type),
                PROMPT_EXTRACCION,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ExtraccionDocumento,
                temperature=0.0,
            ),
        )

    limite_duro_s = timeout_efectivo + 2.0 if cliente_propio else timeout_efectivo

    inicio = time.perf_counter()
    try:
        respuesta = _llamar_con_limite_tiempo(_invocar, timeout_limite_s=limite_duro_s)
    except Exception as exc:
        if es_error_timeout(exc):
            logger.error(
                "Timeout al invocar el modelo de IA (%s) tras %.1f s.",
                modelo,
                timeout_efectivo,
            )
            raise ErrorTimeoutIA(
                f"Tiempo de espera agotado ({timeout_efectivo:g} s) al consultar el modelo {modelo}."
            ) from exc

        logger.error(
            "Error al invocar el modelo de IA (%s): %s",
            modelo,
            type(exc).__name__,
        )
        raise ErrorExtraccionIA(
            f"Fallo la llamada al servicio de IA ({type(exc).__name__}): {exc}"
        ) from exc
    finally:
        if cliente_propio and hasattr(client, "close"):
            try:
                client.close()
            except Exception:
                pass

    latencia_ms = round((time.perf_counter() - inicio) * 1000)

    datos_crudos = _parsear_respuesta(respuesta)
    datos = normalizar_extraccion(datos_crudos)

    usage = getattr(respuesta, "usage_metadata", None)
    tokens_entrada = getattr(usage, "prompt_token_count", None) if usage else None
    tokens_salida = getattr(usage, "candidates_token_count", None) if usage else None

    metadatos = MetadatosExtraccion(
        modelo_ia=modelo,
        version_prompt=VERSION_PROMPT,
        latencia_ms=latencia_ms,
        tokens_entrada=tokens_entrada,
        tokens_salida=tokens_salida,
        uso_respaldo=uso_respaldo,
    )

    return ResultadoExtraccionIA(datos=datos, metadatos=metadatos)


def extraer_documento_desde_imagen(
    imagen_bytes: bytes,
    mime_type: str,
    settings: Settings | None = None,
    client: Any | None = None,
    modelo_override: str | None = None,
    timeout_s: float | None = None,
    permitir_respaldo: bool = True,
) -> ResultadoExtraccionIA:
    """Preprocesa la imagen o PDF, llama a Gemini con timeout y response_schema, y normaliza.

    Si falla por 503 o timeout y GEMINI_MODEL_RESPALDO esta configurado (y permitir_respaldo=True),
    intenta una vez con el modelo de respaldo y registra que modelo respondio finalmente.
    """
    if not imagen_bytes:
        raise ErrorExtraccionIA("El archivo recibido esta vacio.")

    if mime_type == MIME_TYPE_PDF or imagen_bytes.startswith(b"%PDF"):
        try:
            imagen_bytes, mime_type = preparar_imagen_para_ia(
                imagen_bytes,
                MIME_TYPE_PDF,
            )
        except ErrorPreprocesamiento as exc:
            raise ErrorExtraccionIA(str(exc)) from exc

    cfg = settings or get_settings()
    modelo = (modelo_override if modelo_override is not None else cfg.gemini_model).strip()
    if not modelo:
        raise ErrorConfiguracionIA(
            "La variable de entorno GEMINI_MODEL no esta configurada."
        )

    timeout_efectivo = float(timeout_s if timeout_s is not None else cfg.gemini_timeout_s)
    if timeout_efectivo <= 0:
        raise ErrorConfiguracionIA("GEMINI_TIMEOUT_S debe ser mayor a cero.")

    try:
        return _ejecutar_una_llamada(
            imagen_bytes=imagen_bytes,
            mime_type=mime_type,
            modelo=modelo,
            timeout_efectivo=timeout_efectivo,
            cfg=cfg,
            client=client,
            uso_respaldo=False,
        )
    except Exception as exc:
        modelo_respaldo = cfg.gemini_model_respaldo.strip()
        if (
            permitir_respaldo
            and modelo_respaldo
            and modelo_respaldo != modelo
            and es_error_503_o_timeout(exc)
        ):
            logger.warning(
                "Modelo principal '%s' fallo por %s; intentando una vez con respaldo '%s'.",
                modelo,
                clasificar_error_reintentable(exc),
                modelo_respaldo,
            )
            return _ejecutar_una_llamada(
                imagen_bytes=imagen_bytes,
                mime_type=mime_type,
                modelo=modelo_respaldo,
                timeout_efectivo=timeout_efectivo,
                cfg=cfg,
                client=client,
                uso_respaldo=True,
            )
        raise


def calcular_espera_reintento(
    exc: BaseException,
    intento_fallido: int,
    espera_base: float,
) -> float:
    """Calcula espera creciente entre intentos (base, 2*base, 4*base)."""
    espera = espera_base * (2 ** (intento_fallido - 1))
    if clasificar_error_reintentable(exc) == "429":
        match = _RE_RETRY_SEGUNDOS.search(str(exc))
        if match:
            sugerido = float(match.group(1))
            espera = max(espera, sugerido + 1.0)
    return espera


def extraer_con_reintentos_y_respaldo(
    imagen_bytes: bytes,
    mime_type: str,
    settings: Settings | None = None,
    modelo_override: str | None = None,
    max_intentos: int = 3,
    espera_base_reintento: float = 10.0,
    extractor_fn: Callable[..., ResultadoExtraccionIA] = extraer_documento_desde_imagen,
    sleep_fn: Callable[[float], None] = time.sleep,
    log_fn: Callable[[str], None] | None = None,
    estadisticas_out: dict[str, Any] | None = None,
) -> ResultadoExtraccionIA:
    """Reintenta el modelo principal ante timeout/429/500/503 hasta max_intentos veces.

    Si el modelo principal agota los intentos por 503 o timeout y GEMINI_MODEL_RESPALDO
    esta configurado, realiza un intento adicional con el modelo de respaldo.
    """
    cfg = settings or get_settings()
    modelo_principal = (
        modelo_override if modelo_override is not None else cfg.gemini_model
    ).strip()
    modelo_respaldo = cfg.gemini_model_respaldo.strip()

    if max_intentos < 1:
        max_intentos = 1

    stats: dict[str, Any] = (
        estadisticas_out if estadisticas_out is not None else {}
    )
    stats.clear()
    stats.update(
        {
            "intentos": 0,
            "necesito_reintento": False,
            "reintentos_503": 0,
            "reintentos_429": 0,
            "reintentos_timeout": 0,
            "reintentos_500": 0,
            "uso_respaldo": False,
            "modelo_respondio": "",
        }
    )

    ultimo_error: Exception | None = None

    for intento in range(1, max_intentos + 1):
        stats["intentos"] += 1
        if log_fn is not None:
            log_fn(
                f"llamando a {modelo_principal} (intento {intento}/{max_intentos})..."
            )
        try:
            kwargs: dict[str, Any] = {
                "imagen_bytes": imagen_bytes,
                "mime_type": mime_type,
                "settings": cfg,
                "modelo_override": modelo_principal,
            }
            if extractor_fn is extraer_documento_desde_imagen:
                kwargs["permitir_respaldo"] = False
            resultado = extractor_fn(**kwargs)
            stats["modelo_respondio"] = resultado.metadatos.modelo_ia
            stats["uso_respaldo"] = bool(resultado.metadatos.uso_respaldo)
            return resultado
        except Exception as exc:
            ultimo_error = exc
            tipo_error = clasificar_error_reintentable(exc)
            if tipo_error is not None and intento < max_intentos:
                stats["necesito_reintento"] = True
                clave_contador = f"reintentos_{tipo_error}"
                if clave_contador in stats:
                    stats[clave_contador] += 1
                espera = calcular_espera_reintento(exc, intento, espera_base_reintento)
                if log_fn is not None:
                    log_fn(
                        f"fallo reintentable ({tipo_error}) en intento "
                        f"{intento}/{max_intentos}. Esperando {espera:.1f} s..."
                    )
                sleep_fn(espera)
                continue
            break

    assert ultimo_error is not None

    if (
        modelo_respaldo
        and modelo_respaldo != modelo_principal
        and es_error_503_o_timeout(ultimo_error)
    ):
        tipo_final = clasificar_error_reintentable(ultimo_error)
        stats["necesito_reintento"] = True
        if log_fn is not None:
            log_fn(
                f"modelo principal agoto {max_intentos} intentos por {tipo_final}; "
                f"intentando una vez con respaldo {modelo_respaldo}..."
            )
        stats["intentos"] += 1
        kwargs_respaldo: dict[str, Any] = {
            "imagen_bytes": imagen_bytes,
            "mime_type": mime_type,
            "settings": cfg,
            "modelo_override": modelo_respaldo,
        }
        if extractor_fn is extraer_documento_desde_imagen:
            kwargs_respaldo["permitir_respaldo"] = False
        resultado_respaldo = extractor_fn(**kwargs_respaldo)
        resultado_respaldo = resultado_respaldo.model_copy(
            update={
                "metadatos": resultado_respaldo.metadatos.model_copy(
                    update={
                        "modelo_ia": modelo_respaldo,
                        "uso_respaldo": True,
                    }
                )
            }
        )
        stats["modelo_respondio"] = modelo_respaldo
        stats["uso_respaldo"] = True
        return resultado_respaldo

    raise ultimo_error


def _normalizar_montos_payload(payload: Any) -> Any:
    """Normaliza montos que lleguen como texto o flotante antes de validar con Pydantic."""
    if not isinstance(payload, dict):
        return payload

    for campo in ("neto", "iva", "total"):
        bloque = payload.get(campo)
        if isinstance(bloque, dict) and "valor" in bloque:
            bloque["valor"] = normalizar_monto(bloque["valor"])

    items = payload.get("items")
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and "monto" in item:
                monto_norm = normalizar_monto(item["monto"])
                if monto_norm is not None:
                    item["monto"] = monto_norm

    return payload


def _parsear_respuesta(respuesta: Any) -> ExtraccionDocumento:
    parsed = getattr(respuesta, "parsed", None)
    if isinstance(parsed, ExtraccionDocumento):
        return parsed

    texto = getattr(respuesta, "text", None)
    if not texto:
        raise ErrorExtraccionIA("El modelo de IA devolvio una respuesta vacia.")

    try:
        payload = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise ErrorExtraccionIA(
            f"La respuesta del modelo no es JSON valido: {exc}"
        ) from exc

    payload = _normalizar_montos_payload(payload)
    try:
        return ExtraccionDocumento.model_validate(payload)
    except ValidationError as exc:
        raise ErrorExtraccionIA(
            f"La respuesta del modelo no cumple el esquema esperado: {exc}"
        ) from exc
