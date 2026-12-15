import logging
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.schemas import (
    ExtraccionDocumento,
    MetadatosExtraccion,
    ResultadoExtraccionIA,
)

logger = logging.getLogger(__name__)

VERSION_PROMPT = "v1.0"

PROMPT_EXTRACCION = """Analiza la imagen de este documento tributario chileno (guia de despacho o factura) y extrae los datos solicitados en JSON.

Reglas de formato:
- tipo_documento: usa exactamente "guia_despacho" o "factura".
- rut_emisor y rut_receptor: normaliza al formato "12345678-9" (sin puntos, con guion y K en mayuscula si corresponde).
- fecha_emision: formato ISO "YYYY-MM-DD".
- folio: solo el numero o identificador del folio como texto.
- neto, iva, total y monto de cada item: enteros en pesos chilenos, sin puntos, comas ni signo peso.
- items: lista de lineas con descripcion, cantidad (numero) y monto (entero en pesos).
- Para cada campo devuelve valor, confianza (entero 0 a 100 segun legibilidad y certeza) y bbox [ymin, xmin, ymax, xmax] normalizado de 0 a 1000 sobre la imagen.
- No inventes valores: si un campo no aparece o es ilegible, devuelve valor null y confianza baja.
"""


class ErrorExtraccionIA(Exception):
    """Error controlado cuando falla la extraccion con el modelo de IA."""


class ErrorConfiguracionIA(ErrorExtraccionIA):
    """Error cuando faltan variables de entorno requeridas para llamar a la IA."""


def extraer_documento_desde_imagen(
    imagen_bytes: bytes,
    mime_type: str,
    settings: Settings | None = None,
    client: Any | None = None,
) -> ResultadoExtraccionIA:
    """Envia una imagen a Gemini con salida estructurada Pydantic y devuelve datos mas metricas."""
    if not imagen_bytes:
        raise ErrorExtraccionIA("La imagen recibida esta vacia.")

    cfg = settings or get_settings()
    modelo = cfg.gemini_model.strip()
    if not modelo:
        raise ErrorConfiguracionIA(
            "La variable de entorno GEMINI_MODEL no esta configurada."
        )

    if client is None:
        api_key = cfg.gemini_api_key.get_secret_value().strip()
        if not api_key or api_key == "tu_api_key_aqui":
            raise ErrorConfiguracionIA(
                "La variable de entorno GEMINI_API_KEY no esta configurada."
            )
        client = genai.Client(api_key=api_key)

    inicio = time.perf_counter()
    try:
        respuesta = client.models.generate_content(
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
    except Exception as exc:
        logger.error(
            "Error al invocar el modelo de IA (%s): %s",
            modelo,
            type(exc).__name__,
        )
        raise ErrorExtraccionIA(
            f"Fallo la llamada al servicio de IA ({type(exc).__name__}): {exc}"
        ) from exc

    latencia_ms = round((time.perf_counter() - inicio) * 1000)

    datos = _parsear_respuesta(respuesta)
    usage = getattr(respuesta, "usage_metadata", None)
    tokens_entrada = getattr(usage, "prompt_token_count", None) if usage else None
    tokens_salida = getattr(usage, "candidates_token_count", None) if usage else None

    metadatos = MetadatosExtraccion(
        modelo_ia=modelo,
        version_prompt=VERSION_PROMPT,
        latencia_ms=latencia_ms,
        tokens_entrada=tokens_entrada,
        tokens_salida=tokens_salida,
    )

    return ResultadoExtraccionIA(datos=datos, metadatos=metadatos)


def _parsear_respuesta(respuesta: Any) -> ExtraccionDocumento:
    parsed = getattr(respuesta, "parsed", None)
    if isinstance(parsed, ExtraccionDocumento):
        return parsed

    texto = getattr(respuesta, "text", None)
    if not texto:
        raise ErrorExtraccionIA("El modelo de IA devolvio una respuesta vacia.")

    try:
        return ExtraccionDocumento.model_validate_json(texto)
    except ValidationError as exc:
        raise ErrorExtraccionIA(
            f"La respuesta del modelo no cumple el esquema esperado: {exc}"
        ) from exc
