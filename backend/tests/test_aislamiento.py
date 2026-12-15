import socket

import httpx
import pytest

from app.config import Settings, get_settings

try:
    import httpx2
except ImportError:
    httpx2 = None  # type: ignore[assignment]


class TestAislamientoYBloqueoRed:
    def test_settings_no_carga_archivo_env_real(self) -> None:
        settings = Settings()
        assert settings.proveedor_ia == "gemini"
        assert settings.proveedor_ia_respaldo == ""
        assert settings.gemini_api_key.get_secret_value() == ""
        assert settings.openrouter_api_key.get_secret_value() == ""
        assert settings.gemini_model == ""
        assert get_settings().proveedor_ia == "gemini"

    def test_bloquea_httpx_real(self) -> None:
        with pytest.raises(RuntimeError, match="Red bloqueada en pruebas"):
            httpx.get("https://openrouter.ai/api/v1/models", timeout=1.0)

    def test_bloquea_httpx2_real(self) -> None:
        if httpx2 is None:
            pytest.skip("httpx2 no esta instalado")
        with pytest.raises(RuntimeError, match="Red bloqueada en pruebas"):
            httpx2.get("https://generativelanguage.googleapis.com/", timeout=1.0)

    def test_bloquea_socket_externo(self) -> None:
        with pytest.raises(RuntimeError, match="Red bloqueada en pruebas"):
            socket.create_connection(("openrouter.ai", 443), timeout=1.0)
