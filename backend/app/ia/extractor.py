from collections.abc import Callable
import logging
import time
from typing import Any

from app.config import Settings, get_settings
from app.ia.proveedores import (
    PROMPT_EXTRACCION,
    PROVEEDORES_VALIDOS,
    VERSION_PROMPT,
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    ErrorHTTPProveedor,
    ErrorTimeoutIA,
    calcular_espera_reintento,
    clasificar_error_reintentable,
    crear_cliente_gemini as _crear_cliente_gemini,
    crear_proveedor,
    es_error_503_o_timeout,
    es_error_reintentable,
    es_error_timeout,
)
from app.preprocesamiento import (
    ErrorPreprocesamiento,
    MIME_TYPE_PDF,
    preparar_imagen_para_ia,
)
from app.schemas import ResultadoExtraccionIA

logger = logging.getLogger(__name__)


def resolver_modelo_por_proveedor(
    cfg: Settings,
    proveedor: str,
    modelo_override: str | None = None,
) -> str:
    """Devuelve el modelo configurado para el proveedor indicado."""
    if modelo_override is not None:
        return modelo_override.strip()
    nombre = proveedor.strip().lower()
    if nombre == "openrouter":
        return cfg.openrouter_model.strip()
    return cfg.gemini_model.strip()


def resolver_respaldo(
    cfg: Settings,
    proveedor_principal: str,
    modelo_principal: str,
) -> tuple[str, str] | None:
    """Resuelve (proveedor_respaldo, modelo_respaldo) si existe respaldo configurado."""
    prov_princ = proveedor_principal.strip().lower()
    mod_princ = modelo_principal.strip()
    prov_resp = cfg.proveedor_ia_respaldo.strip().lower()

    if prov_resp:
        if prov_resp not in PROVEEDORES_VALIDOS:
            raise ErrorConfiguracionIA(
                f"PROVEEDOR_IA_RESPALDO invalido: '{prov_resp}'. Usa 'gemini' o 'openrouter'."
            )
        if prov_resp == "openrouter":
            mod_resp = cfg.openrouter_model.strip()
        else:
            if prov_princ == "gemini":
                mod_resp = cfg.gemini_model_respaldo.strip()
            else:
                mod_resp = (cfg.gemini_model.strip() or cfg.gemini_model_respaldo.strip())
        if mod_resp and (prov_resp, mod_resp) != (prov_princ, mod_princ):
            return prov_resp, mod_resp
        return None

    # Compatibilidad con respaldo entre modelos dentro de Gemini directo
    if prov_princ == "gemini":
        mod_resp = cfg.gemini_model_respaldo.strip()
        if mod_resp and mod_resp != mod_princ:
            return "gemini", mod_resp

    return None


def _preprocesar_si_pdf(imagen_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    if not imagen_bytes:
        raise ErrorExtraccionIA("El archivo recibido esta vacio.")
    if mime_type == MIME_TYPE_PDF or imagen_bytes.startswith(b"%PDF"):
        try:
            return preparar_imagen_para_ia(imagen_bytes, MIME_TYPE_PDF)
        except ErrorPreprocesamiento as exc:
            raise ErrorExtraccionIA(str(exc)) from exc
    return imagen_bytes, mime_type


def extraer_documento_desde_imagen(
    imagen_bytes: bytes,
    mime_type: str,
    settings: Settings | None = None,
    client: Any | None = None,
    modelo_override: str | None = None,
    proveedor_override: str | None = None,
    timeout_s: float | None = None,
    permitir_respaldo: bool = True,
) -> ResultadoExtraccionIA:
    """Preprocesa imagen o PDF, llama al proveedor configurado con timeout y normaliza.

    Si falla por 503 o timeout y hay respaldo configurado (PROVEEDOR_IA_RESPALDO o
    GEMINI_MODEL_RESPALDO), intenta una vez con el respaldo y registra que proveedor
    y modelo respondieron finalmente.
    """
    imagen_bytes, mime_type = _preprocesar_si_pdf(imagen_bytes, mime_type)

    cfg = settings or get_settings()
    proveedor_principal = (
        proveedor_override if proveedor_override is not None else cfg.proveedor_ia
    ).strip().lower()
    modelo_principal = resolver_modelo_por_proveedor(
        cfg,
        proveedor=proveedor_principal,
        modelo_override=modelo_override,
    )

    timeout_efectivo = float(timeout_s if timeout_s is not None else cfg.gemini_timeout_s)
    if timeout_efectivo <= 0:
        raise ErrorConfiguracionIA("GEMINI_TIMEOUT_S debe ser mayor a cero.")

    proveedor_impl = crear_proveedor(proveedor_principal, settings=cfg, client=client)

    try:
        return proveedor_impl.extraer(
            imagen_bytes=imagen_bytes,
            mime_type=mime_type,
            modelo=modelo_principal,
            timeout_s=timeout_efectivo,
            uso_respaldo=False,
        )
    except Exception as exc:
        if permitir_respaldo and es_error_503_o_timeout(exc):
            respaldo = resolver_respaldo(cfg, proveedor_principal, modelo_principal)
            if respaldo is not None:
                prov_resp, mod_resp = respaldo
                logger.warning(
                    "Proveedor '%s' (%s) fallo por %s; intentando una vez con respaldo '%s' (%s).",
                    proveedor_principal,
                    modelo_principal,
                    clasificar_error_reintentable(exc),
                    prov_resp,
                    mod_resp,
                )
                client_resp = client if prov_resp == proveedor_principal else None
                proveedor_resp_impl = crear_proveedor(
                    prov_resp,
                    settings=cfg,
                    client=client_resp,
                )
                return proveedor_resp_impl.extraer(
                    imagen_bytes=imagen_bytes,
                    mime_type=mime_type,
                    modelo=mod_resp,
                    timeout_s=timeout_efectivo,
                    uso_respaldo=True,
                )
        raise


def extraer_con_reintentos_y_respaldo(
    imagen_bytes: bytes,
    mime_type: str,
    settings: Settings | None = None,
    modelo_override: str | None = None,
    proveedor_override: str | None = None,
    max_intentos: int = 3,
    espera_base_reintento: float = 10.0,
    extractor_fn: Callable[..., ResultadoExtraccionIA] = extraer_documento_desde_imagen,
    sleep_fn: Callable[[float], None] = time.sleep,
    log_fn: Callable[[str], None] | None = None,
    estadisticas_out: dict[str, Any] | None = None,
) -> ResultadoExtraccionIA:
    """Reintenta el proveedor principal ante timeout/429/500/502/503 hasta max_intentos veces.

    Si agota los intentos por 503 o timeout y hay respaldo configurado (entre proveedores
    o entre modelos), intenta una vez con el respaldo.
    """
    cfg = settings or get_settings()
    proveedor_principal = (
        proveedor_override if proveedor_override is not None else cfg.proveedor_ia
    ).strip().lower()
    modelo_principal = resolver_modelo_por_proveedor(
        cfg,
        proveedor=proveedor_principal,
        modelo_override=modelo_override,
    )

    if max_intentos < 1:
        max_intentos = 1

    stats: dict[str, Any] = estadisticas_out if estadisticas_out is not None else {}
    stats.clear()
    stats.update(
        {
            "intentos": 0,
            "necesito_reintento": False,
            "reintentos_503": 0,
            "reintentos_502": 0,
            "reintentos_429": 0,
            "reintentos_timeout": 0,
            "reintentos_500": 0,
            "uso_respaldo": False,
            "proveedor_respondio": "",
            "modelo_respondio": "",
        }
    )

    ultimo_error: Exception | None = None

    for intento in range(1, max_intentos + 1):
        stats["intentos"] += 1
        if log_fn is not None:
            log_fn(
                f"llamando a {proveedor_principal}/{modelo_principal} "
                f"(intento {intento}/{max_intentos})..."
            )
        try:
            kwargs: dict[str, Any] = {
                "imagen_bytes": imagen_bytes,
                "mime_type": mime_type,
                "settings": cfg,
                "modelo_override": modelo_principal,
            }
            if extractor_fn is extraer_documento_desde_imagen:
                kwargs["proveedor_override"] = proveedor_principal
                kwargs["permitir_respaldo"] = False
            elif proveedor_override is not None:
                kwargs["proveedor_override"] = proveedor_principal
            resultado = extractor_fn(**kwargs)
            stats["proveedor_respondio"] = resultado.metadatos.proveedor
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

    respaldo = resolver_respaldo(cfg, proveedor_principal, modelo_principal)
    if respaldo is not None and es_error_503_o_timeout(ultimo_error):
        prov_resp, mod_resp = respaldo
        tipo_final = clasificar_error_reintentable(ultimo_error)
        stats["necesito_reintento"] = True
        if log_fn is not None:
            log_fn(
                f"principal {proveedor_principal}/{modelo_principal} agoto "
                f"{max_intentos} intentos por {tipo_final}; intentando una vez "
                f"con respaldo {prov_resp}/{mod_resp}..."
            )
        stats["intentos"] += 1
        kwargs_respaldo: dict[str, Any] = {
            "imagen_bytes": imagen_bytes,
            "mime_type": mime_type,
            "settings": cfg,
            "modelo_override": mod_resp,
        }
        if extractor_fn is extraer_documento_desde_imagen:
            kwargs_respaldo["proveedor_override"] = prov_resp
            kwargs_respaldo["permitir_respaldo"] = False
        else:
            kwargs_respaldo["proveedor_override"] = prov_resp
        resultado_respaldo = extractor_fn(**kwargs_respaldo)
        resultado_respaldo = resultado_respaldo.model_copy(
            update={
                "metadatos": resultado_respaldo.metadatos.model_copy(
                    update={
                        "proveedor": prov_resp,
                        "modelo_ia": resultado_respaldo.metadatos.modelo_ia or mod_resp,
                        "uso_respaldo": True,
                    }
                )
            }
        )
        stats["proveedor_respondio"] = resultado_respaldo.metadatos.proveedor
        stats["modelo_respondio"] = resultado_respaldo.metadatos.modelo_ia
        stats["uso_respaldo"] = True
        return resultado_respaldo

    raise ultimo_error


__all__ = [
    "PROMPT_EXTRACCION",
    "VERSION_PROMPT",
    "ErrorConfiguracionIA",
    "ErrorExtraccionIA",
    "ErrorHTTPProveedor",
    "ErrorTimeoutIA",
    "_crear_cliente_gemini",
    "calcular_espera_reintento",
    "clasificar_error_reintentable",
    "es_error_503_o_timeout",
    "es_error_reintentable",
    "es_error_timeout",
    "extraer_con_reintentos_y_respaldo",
    "extraer_documento_desde_imagen",
    "resolver_modelo_por_proveedor",
    "resolver_respaldo",
]
