from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import json
import re
from typing import Any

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

from app.normalizacion import normalizar_monto
from app.schemas import ExtraccionDocumento, ResultadoExtraccionIA

VERSION_PROMPT = "v1.2"

PROMPT_EXTRACCION = """Analiza la imagen de este documento tributario chileno (guia de despacho o factura) y extrae los datos solicitados en JSON.

Campos a extraer:
- tipo_documento: "guia_despacho" o "factura".
- rut_emisor, razon_social_emisor, folio, fecha_emision, rut_receptor.
- items: lista de lineas con descripcion, cantidad y monto de cada linea.
- neto, iva, total.
- Para cada campo devuelve valor, confianza (entero 0 a 100 segun legibilidad y certeza) y bbox [ymin, xmin, ymax, xmax] normalizado de 0 a 1000 sobre la imagen.
- En bbox [ymin, xmin, ymax, xmax], encierra ajustadamente solo el valor extraido: para neto, iva y total encierra exclusivamente el monto numerico a la derecha, sin incluir la etiqueta de texto.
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


class ErrorHTTPProveedor(ErrorExtraccionIA):
    """Error HTTP devuelto por un proveedor de IA con su codigo de estado."""

    def __init__(self, mensaje: str, status_code: int | None = None) -> None:
        super().__init__(mensaje)
        self.status_code = status_code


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
    """Clasifica un error reintentable como 'timeout', '429', '500', '502' o '503', o None."""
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
            if codigo == 502:
                return "502"
            if codigo == 500:
                return "500"
            if codigo in (408, 504):
                return "timeout"

        texto = str(actual).upper()
        if "429" in texto or "RESOURCE_EXHAUSTED" in texto or "TOO MANY REQUESTS" in texto:
            return "429"
        if "503" in texto or "SERVICE UNAVAILABLE" in texto or "UNAVAILABLE" in texto:
            return "503"
        if "502" in texto or "BAD GATEWAY" in texto:
            return "502"
        if "500" in texto or "INTERNAL SERVER ERROR" in texto:
            return "500"
        actual = actual.__cause__ or actual.__context__
    return None


def es_error_reintentable(exc: BaseException) -> bool:
    """Indica si el error es transitorio y reintentable: timeout, 429, 500, 502 o 503."""
    return clasificar_error_reintentable(exc) is not None


def es_error_503_o_timeout(exc: BaseException) -> bool:
    """Indica si el error habilita un intento unico con el respaldo."""
    tipo = clasificar_error_reintentable(exc)
    return tipo in ("503", "timeout")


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


def llamar_con_limite_tiempo(fn: Any, timeout_limite_s: float) -> Any:
    """Ejecuta una llamada bloqueante con un limite duro de tiempo sin quedar colgado."""
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_limite_s)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def normalizar_montos_payload(payload: Any) -> Any:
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


def _limpiar_bloque_markdown_json(texto: str) -> str:
    limpio = texto.strip()
    if limpio.startswith("```"):
        lineas = limpio.splitlines()
        if lineas and lineas[0].startswith("```"):
            lineas = lineas[1:]
        if lineas and lineas[-1].strip() == "```":
            lineas = lineas[:-1]
        limpio = "\n".join(lineas).strip()
    return limpio


def parsear_json_extraccion(texto: str) -> ExtraccionDocumento:
    """Parsea un JSON de respuesta y valida contra ExtraccionDocumento."""
    limpio = _limpiar_bloque_markdown_json(texto)
    if not limpio:
        raise ErrorExtraccionIA("El modelo de IA devolvio una respuesta vacia.")

    try:
        payload = json.loads(limpio)
    except json.JSONDecodeError as exc:
        raise ErrorExtraccionIA(
            f"La respuesta del modelo no es JSON valido: {exc}"
        ) from exc

    payload = normalizar_montos_payload(payload)
    try:
        return ExtraccionDocumento.model_validate(payload)
    except ValidationError as exc:
        raise ErrorExtraccionIA(
            f"La respuesta del modelo no cumple el esquema esperado: {exc}"
        ) from exc


class ProveedorIA(ABC):
    """Interfaz comun para todos los proveedores de extraccion multimodal."""

    nombre: str = ""

    @abstractmethod
    def extraer(
        self,
        imagen_bytes: bytes,
        mime_type: str,
        modelo: str,
        timeout_s: float,
        uso_respaldo: bool = False,
    ) -> ResultadoExtraccionIA:
        """Ejecuta una llamada de extraccion y devuelve datos normalizados mas metadatos."""
