import logging
import time
from typing import Any

from google import genai
from google.genai import types

from app.config import Settings
from app.ia.proveedores.base import (
    PROMPT_EXTRACCION,
    VERSION_PROMPT,
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    ErrorTimeoutIA,
    ProveedorIA,
    es_error_timeout,
    llamar_con_limite_tiempo,
    parsear_json_extraccion,
)
from app.normalizacion import normalizar_extraccion
from app.schemas import (
    ExtraccionDocumento,
    MetadatosExtraccion,
    ResultadoExtraccionIA,
)

logger = logging.getLogger(__name__)


def crear_cliente_gemini(api_key: str, timeout_s: float) -> genai.Client:
    """Construye el cliente de google-genai con timeout HTTP en milisegundos."""
    timeout_ms = max(1, int(round(timeout_s * 1000)))
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )


def _parsear_respuesta_gemini(respuesta: Any) -> ExtraccionDocumento:
    parsed = getattr(respuesta, "parsed", None)
    if isinstance(parsed, ExtraccionDocumento):
        return parsed

    texto = getattr(respuesta, "text", None)
    if not texto:
        raise ErrorExtraccionIA("El modelo de IA devolvio una respuesta vacia.")
    return parsear_json_extraccion(texto)


class ProveedorGemini(ProveedorIA):
    """Implementacion directa con el SDK oficial google-genai."""

    nombre = "gemini"

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client

    def extraer(
        self,
        imagen_bytes: bytes,
        mime_type: str,
        modelo: str,
        timeout_s: float,
        uso_respaldo: bool = False,
    ) -> ResultadoExtraccionIA:
        modelo_limpio = modelo.strip()
        if not modelo_limpio:
            raise ErrorConfiguracionIA(
                "La variable de entorno GEMINI_MODEL no esta configurada."
            )

        cliente = self._client
        cliente_propio = False
        if cliente is None:
            api_key = self._settings.gemini_api_key.get_secret_value().strip()
            if not api_key or api_key == "tu_api_key_aqui":
                raise ErrorConfiguracionIA(
                    "La variable de entorno GEMINI_API_KEY no esta configurada."
                )
            cliente = crear_cliente_gemini(api_key=api_key, timeout_s=timeout_s)
            cliente_propio = True

        def _invocar() -> Any:
            return cliente.models.generate_content(
                model=modelo_limpio,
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

        limite_duro_s = timeout_s + 2.0 if cliente_propio else timeout_s

        inicio = time.perf_counter()
        try:
            respuesta = llamar_con_limite_tiempo(_invocar, timeout_limite_s=limite_duro_s)
        except Exception as exc:
            if es_error_timeout(exc):
                logger.error(
                    "Timeout al invocar Gemini (%s) tras %.1f s.",
                    modelo_limpio,
                    timeout_s,
                )
                raise ErrorTimeoutIA(
                    f"Tiempo de espera agotado ({timeout_s:g} s) al consultar el modelo {modelo_limpio}."
                ) from exc

            logger.error(
                "Error al invocar Gemini (%s): %s",
                modelo_limpio,
                type(exc).__name__,
            )
            raise ErrorExtraccionIA(
                f"Fallo la llamada al servicio de IA ({type(exc).__name__}): {exc}"
            ) from exc
        finally:
            if cliente_propio and hasattr(cliente, "close"):
                try:
                    cliente.close()
                except Exception:
                    pass

        latencia_ms = round((time.perf_counter() - inicio) * 1000)

        datos_crudos = _parsear_respuesta_gemini(respuesta)
        datos = normalizar_extraccion(datos_crudos)

        usage = getattr(respuesta, "usage_metadata", None)
        tokens_entrada = getattr(usage, "prompt_token_count", None) if usage else None
        tokens_salida = getattr(usage, "candidates_token_count", None) if usage else None

        metadatos = MetadatosExtraccion(
            proveedor=self.nombre,
            modelo_ia=modelo_limpio,
            version_prompt=VERSION_PROMPT,
            latencia_ms=latencia_ms,
            tokens_entrada=tokens_entrada,
            tokens_salida=tokens_salida,
            costo_usd=None,
            uso_respaldo=uso_respaldo,
        )

        return ResultadoExtraccionIA(datos=datos, metadatos=metadatos)
