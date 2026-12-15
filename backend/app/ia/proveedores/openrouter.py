import base64
import copy
import logging
import time
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import Settings
from app.ia.proveedores.base import (
    PROMPT_EXTRACCION,
    VERSION_PROMPT,
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    ErrorHTTPProveedor,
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


def _hacer_estricto_json_schema(nodo: Any) -> Any:
    """Ajusta un JSON Schema de Pydantic v2 para strict=True en APIs compatibles con OpenAI."""
    if isinstance(nodo, list):
        return [_hacer_estricto_json_schema(elem) for elem in nodo]
    if not isinstance(nodo, dict):
        return nodo

    resultado: dict[str, Any] = {}
    for clave, valor in nodo.items():
        if clave == "default":
            # En strict mode, OpenAI/OpenRouter rechaza 'default' junto a $ref o propiedades estrictas
            continue
        resultado[clave] = _hacer_estricto_json_schema(valor)

    if resultado.get("type") == "object" and "properties" in resultado:
        resultado["additionalProperties"] = False
        resultado["required"] = list(resultado["properties"].keys())

    if "$defs" in resultado and isinstance(resultado["$defs"], dict):
        for def_nombre, def_schema in resultado["$defs"].items():
            resultado["$defs"][def_nombre] = _hacer_estricto_json_schema(def_schema)

    return resultado


def construir_json_schema_openai(modelo_pydantic: type[BaseModel]) -> dict[str, Any]:
    """Genera el JSON Schema compatible con response_format json_schema desde Pydantic."""
    esquema_base = copy.deepcopy(modelo_pydantic.model_json_schema())
    return _hacer_estricto_json_schema(esquema_base)


def _extraer_texto_contenido(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                partes.append(str(item.get("text", "")))
            elif isinstance(item, str):
                partes.append(item)
        return "".join(partes)
    return ""


def _extraer_costo_usd(usage: dict[str, Any]) -> float | None:
    for clave in ("cost", "total_cost"):
        valor = usage.get(clave)
        if valor is not None:
            try:
                return float(valor)
            except (TypeError, ValueError):
                return None
    return None


class ProveedorOpenRouter(ProveedorIA):
    """Implementacion para OpenRouter mediante su API compatible con OpenAI usando httpx."""

    nombre = "openrouter"

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client

    def _construir_payload(
        self,
        imagen_bytes: bytes,
        mime_type: str,
        modelo: str,
    ) -> dict[str, Any]:
        imagen_b64 = base64.b64encode(imagen_bytes).decode("ascii")
        data_url = f"data:{mime_type};base64,{imagen_b64}"

        return {
            "model": modelo,
            "temperature": 0.0,
            "usage": {"include": True},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT_EXTRACCION},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "extraccion_documento",
                    "strict": True,
                    "schema": construir_json_schema_openai(ExtraccionDocumento),
                },
            },
        }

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
                "La variable de entorno OPENROUTER_MODEL no esta configurada."
            )

        api_key = self._settings.openrouter_api_key.get_secret_value().strip()
        if self._http_client is None and not api_key:
            raise ErrorConfiguracionIA(
                "La variable de entorno OPENROUTER_API_KEY no esta configurada."
            )

        base_url = self._settings.openrouter_base_url.strip().rstrip("/")
        if not base_url:
            raise ErrorConfiguracionIA(
                "La variable de entorno OPENROUTER_BASE_URL no esta configurada."
            )

        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "X-Title": "LeeGuia",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload = self._construir_payload(
            imagen_bytes=imagen_bytes,
            mime_type=mime_type,
            modelo=modelo_limpio,
        )

        cliente = self._http_client
        cliente_propio = False
        if cliente is None:
            cliente = httpx.Client(timeout=timeout_s)
            cliente_propio = True

        def _invocar() -> httpx.Response:
            return cliente.post(url, headers=headers, json=payload, timeout=timeout_s)

        limite_duro_s = timeout_s + 2.0 if cliente_propio else timeout_s

        inicio = time.perf_counter()
        try:
            respuesta_http = llamar_con_limite_tiempo(_invocar, timeout_limite_s=limite_duro_s)
        except Exception as exc:
            if es_error_timeout(exc):
                logger.error(
                    "Timeout al invocar OpenRouter (%s) tras %.1f s.",
                    modelo_limpio,
                    timeout_s,
                )
                raise ErrorTimeoutIA(
                    f"Tiempo de espera agotado ({timeout_s:g} s) al consultar OpenRouter ({modelo_limpio})."
                ) from exc

            logger.error(
                "Error de red al invocar OpenRouter (%s): %s",
                modelo_limpio,
                type(exc).__name__,
            )
            raise ErrorExtraccionIA(
                f"Fallo la llamada a OpenRouter ({type(exc).__name__}): {exc}"
            ) from exc
        finally:
            if cliente_propio:
                try:
                    cliente.close()
                except Exception:
                    pass

        latencia_ms = round((time.perf_counter() - inicio) * 1000)

        if respuesta_http.status_code >= 400:
            detalle = _extraer_detalle_error_http(respuesta_http)
            if respuesta_http.status_code in (408, 504):
                raise ErrorTimeoutIA(
                    f"Tiempo de espera agotado (HTTP {respuesta_http.status_code}) en OpenRouter ({modelo_limpio}): {detalle}"
                )
            raise ErrorHTTPProveedor(
                f"OpenRouter devolvio HTTP {respuesta_http.status_code}: {detalle}",
                status_code=respuesta_http.status_code,
            )

        try:
            cuerpo = respuesta_http.json()
        except ValueError as exc:
            raise ErrorExtraccionIA(
                f"OpenRouter devolvio un cuerpo que no es JSON valido: {exc}"
            ) from exc

        if isinstance(cuerpo, dict) and cuerpo.get("error"):
            err = cuerpo["error"]
            codigo_err = err.get("code") if isinstance(err, dict) else None
            msg_err = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            codigo_int = int(codigo_err) if isinstance(codigo_err, (int, str)) and str(codigo_err).isdigit() else None
            if codigo_int in (408, 504):
                raise ErrorTimeoutIA(f"Timeout en OpenRouter ({codigo_int}): {msg_err}")
            raise ErrorHTTPProveedor(
                f"Error de OpenRouter ({codigo_err}): {msg_err}",
                status_code=codigo_int,
            )

        choices = cuerpo.get("choices") if isinstance(cuerpo, dict) else None
        if not choices or not isinstance(choices, list):
            raise ErrorExtraccionIA("OpenRouter no devolvio choices en la respuesta.")

        mensaje = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        texto_json = _extraer_texto_contenido(mensaje.get("content"))
        datos_crudos = parsear_json_extraccion(texto_json)
        datos = normalizar_extraccion(datos_crudos)

        usage = cuerpo.get("usage") if isinstance(cuerpo.get("usage"), dict) else {}
        tokens_entrada = usage.get("prompt_tokens")
        tokens_salida = usage.get("completion_tokens")
        costo_usd = _extraer_costo_usd(usage)

        modelo_final = str(cuerpo.get("model") or modelo_limpio)

        metadatos = MetadatosExtraccion(
            proveedor=self.nombre,
            modelo_ia=modelo_final,
            version_prompt=VERSION_PROMPT,
            latencia_ms=latencia_ms,
            tokens_entrada=int(tokens_entrada) if tokens_entrada is not None else None,
            tokens_salida=int(tokens_salida) if tokens_salida is not None else None,
            costo_usd=costo_usd,
            uso_respaldo=uso_respaldo,
        )

        return ResultadoExtraccionIA(datos=datos, metadatos=metadatos)


def _extraer_detalle_error_http(respuesta_http: httpx.Response) -> str:
    try:
        data = respuesta_http.json()
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            return str(data["error"].get("message") or data["error"])
        return str(data)
    except ValueError:
        return respuesta_http.text[:300]
