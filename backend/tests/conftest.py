import http.client
import socket
from typing import Any

import httpx
import pytest

from app.config import Settings, get_settings

try:
    import httpx2
except ImportError:
    httpx2 = None  # type: ignore[assignment]

VARS_ENTORNO_APP: tuple[str, ...] = (
    "DATABASE_URL",
    "PROVEEDOR_IA",
    "PROVEEDOR_IA_RESPALDO",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_MODEL_RESPALDO",
    "GEMINI_TIMEOUT_S",
    "GOOGLE_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENROUTER_MODEL",
    "OPENROUTER_BASE_URL",
    "USD_CLP",
    "API_HOST",
    "API_PORT",
    "UPLOAD_DIR",
    "UMBRAL_CONFIANZA",
)


@pytest.fixture(autouse=True)
def aislar_configuracion(monkeypatch: pytest.MonkeyPatch):
    """Evita que las pruebas lean el archivo .env real o variables del entorno local."""
    for var in VARS_ENTORNO_APP:
        monkeypatch.delenv(var, raising=False)

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_settings.cache_clear()


@pytest.fixture(autouse=True)
def bloquear_red_en_pruebas(monkeypatch: pytest.MonkeyPatch):
    """Bloquea llamadas HTTP reales (httpx/httpx2/http.client) y sockets externos."""

    def _bloquear_http(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(
            "Red bloqueada en pruebas: no se permiten llamadas HTTP reales a internet."
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _bloquear_http)
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport, "handle_async_request", _bloquear_http
    )

    if httpx2 is not None:
        monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", _bloquear_http)
        monkeypatch.setattr(
            httpx2.AsyncHTTPTransport, "handle_async_request", _bloquear_http
        )

    monkeypatch.setattr(http.client.HTTPConnection, "connect", _bloquear_http)
    monkeypatch.setattr(http.client.HTTPSConnection, "connect", _bloquear_http)

    socket_connect_original = socket.socket.connect
    socket_connect_ex_original = socket.socket.connect_ex

    def _es_loopback(direccion: Any) -> bool:
        if isinstance(direccion, tuple) and direccion:
            host = str(direccion[0])
            return host in ("127.0.0.1", "::1")
        return False

    def _socket_connect_seguro(self: socket.socket, direccion: Any) -> Any:
        if not _es_loopback(direccion):
            raise RuntimeError(
                f"Red bloqueada en pruebas: intento de conexion socket real a {direccion}."
            )
        return socket_connect_original(self, direccion)

    def _socket_connect_ex_seguro(self: socket.socket, direccion: Any) -> Any:
        if not _es_loopback(direccion):
            raise RuntimeError(
                f"Red bloqueada en pruebas: intento de conexion socket real a {direccion}."
            )
        return socket_connect_ex_original(self, direccion)

    def _bloquear_create_connection(direccion: Any, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(
            f"Red bloqueada en pruebas: intento de conexion real a {direccion}."
        )

    monkeypatch.setattr(socket.socket, "connect", _socket_connect_seguro)
    monkeypatch.setattr(socket.socket, "connect_ex", _socket_connect_ex_seguro)
    monkeypatch.setattr(socket, "create_connection", _bloquear_create_connection)
