from typing import Any

from app.config import Settings
from app.ia.proveedores.base import (
    PROMPT_EXTRACCION,
    VERSION_PROMPT,
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    ErrorHTTPProveedor,
    ErrorTimeoutIA,
    ProveedorIA,
    calcular_espera_reintento,
    clasificar_error_reintentable,
    es_error_503_o_timeout,
    es_error_reintentable,
    es_error_timeout,
)
from app.ia.proveedores.gemini import ProveedorGemini, crear_cliente_gemini
from app.ia.proveedores.openrouter import (
    ProveedorOpenRouter,
    construir_json_schema_openai,
)

PROVEEDORES_VALIDOS = ("gemini", "openrouter")


def crear_proveedor(
    nombre_proveedor: str,
    settings: Settings,
    client: Any | None = None,
) -> ProveedorIA:
    """Instancia el proveedor de IA correspondiente segun su nombre."""
    nombre = nombre_proveedor.strip().lower()
    if nombre == "gemini":
        return ProveedorGemini(settings=settings, client=client)
    if nombre == "openrouter":
        return ProveedorOpenRouter(settings=settings, http_client=client)
    raise ErrorConfiguracionIA(
        f"Proveedor de IA no soportado: '{nombre_proveedor}'. Usa 'gemini' o 'openrouter'."
    )


__all__ = [
    "PROMPT_EXTRACCION",
    "PROVEEDORES_VALIDOS",
    "VERSION_PROMPT",
    "ErrorConfiguracionIA",
    "ErrorExtraccionIA",
    "ErrorHTTPProveedor",
    "ErrorTimeoutIA",
    "ProveedorGemini",
    "ProveedorIA",
    "ProveedorOpenRouter",
    "calcular_espera_reintento",
    "clasificar_error_reintentable",
    "construir_json_schema_openai",
    "crear_cliente_gemini",
    "crear_proveedor",
    "es_error_503_o_timeout",
    "es_error_reintentable",
    "es_error_timeout",
]
