import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
import pytest

from app.config import Settings
from app.ia.extractor import (
    VERSION_PROMPT,
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    ErrorTimeoutIA,
    _crear_cliente_gemini,
    extraer_documento_desde_imagen,
)
from app.main import app
from app.routers import extraccion as router_extraccion
from app.schemas import (
    CampoEntero,
    CampoTexto,
    CampoTipoDocumento,
    ExtraccionDocumento,
    ItemExtraido,
    MetadatosExtraccion,
    ResultadoExtraccionIA,
    TipoDocumento,
)


def _extraccion_ejemplo(total: int = 1485120) -> ExtraccionDocumento:
    return ExtraccionDocumento(
        tipo_documento=CampoTipoDocumento(valor=TipoDocumento.GUIA_DESPACHO, confianza=98),
        rut_emisor=CampoTexto(valor="12345670-K", confianza=96, bbox=[100, 50, 140, 260]),
        razon_social_emisor=CampoTexto(valor="Aridos y Maderas Quilleco Ltda.", confianza=95),
        folio=CampoTexto(valor="4821", confianza=99),
        fecha_emision=CampoTexto(valor="2026-12-10", confianza=97),
        rut_receptor=CampoTexto(valor="76854019-5", confianza=94),
        items=[
            ItemExtraido(descripcion="Ripio lavado m3", cantidad=12.0, monto=1248000),
        ],
        neto=CampoEntero(valor=1248000, confianza=96),
        iva=CampoEntero(valor=237120, confianza=96),
        total=CampoEntero(valor=total, confianza=95),
    )


class _ClienteFakeGemini:
    def __init__(
        self,
        respuesta: object | None = None,
        error: Exception | None = None,
        demora_s: float = 0.0,
        respuestas_por_modelo: dict[str, object] | None = None,
    ) -> None:
        self._respuesta = respuesta
        self._error = error
        self._demora_s = demora_s
        self._respuestas_por_modelo = respuestas_por_modelo or {}
        self.llamadas: list[dict] = []
        self.models = self

    def generate_content(self, **kwargs):
        self.llamadas.append(kwargs)
        modelo = kwargs.get("model")
        if modelo in self._respuestas_por_modelo:
            evento = self._respuestas_por_modelo[modelo]
            if isinstance(evento, Exception):
                raise evento
            return evento
        if self._demora_s > 0:
            time.sleep(self._demora_s)
        if self._error is not None:
            raise self._error
        return self._respuesta


class TestExtractorIA:
    def test_extrae_con_modelo_desde_settings_y_devuelve_metricas(self) -> None:
        datos = _extraccion_ejemplo()
        respuesta_fake = SimpleNamespace(
            parsed=datos,
            text=datos.model_dump_json(),
            usage_metadata=SimpleNamespace(
                prompt_token_count=410,
                candidates_token_count=195,
            ),
        )
        cliente_fake = _ClienteFakeGemini(respuesta=respuesta_fake)
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="modelo-desde-env",
            gemini_model_respaldo="",
        )

        resultado = extraer_documento_desde_imagen(
            imagen_bytes=b"\x89PNG\r\n\x1a\nfalso",
            mime_type="image/png",
            settings=settings,
            client=cliente_fake,
        )

        assert resultado.datos == datos
        assert resultado.metadatos.modelo_ia == "modelo-desde-env"
        assert resultado.metadatos.uso_respaldo is False
        assert resultado.metadatos.version_prompt == VERSION_PROMPT
        assert resultado.metadatos.tokens_entrada == 410
        assert resultado.metadatos.tokens_salida == 195
        assert resultado.metadatos.latencia_ms >= 0
        assert cliente_fake.llamadas[0]["model"] == "modelo-desde-env"

    def test_falla_si_falta_gemini_model(self) -> None:
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="",
            gemini_model_respaldo="",
        )
        with pytest.raises(ErrorConfiguracionIA):
            extraer_documento_desde_imagen(
                imagen_bytes=b"img",
                mime_type="image/png",
                settings=settings,
            )

    def test_falla_si_api_lanza_excepcion(self) -> None:
        cliente_fake = _ClienteFakeGemini(error=RuntimeError("error interno de red"))
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="modelo-test",
            gemini_model_respaldo="",
        )
        with pytest.raises(ErrorExtraccionIA):
            extraer_documento_desde_imagen(
                imagen_bytes=b"img",
                mime_type="image/png",
                settings=settings,
                client=cliente_fake,
            )

    def test_cliente_gemini_configura_timeout_en_milisegundos(self) -> None:
        cliente = _crear_cliente_gemini(api_key="clave-de-prueba", timeout_s=30.0)
        try:
            assert cliente._api_client._http_options.timeout == 30000
        finally:
            if hasattr(cliente, "close"):
                cliente.close()

    def test_extractor_lanza_error_timeout_si_httpx_expira(self) -> None:
        cliente_fake = _ClienteFakeGemini(error=httpx.ReadTimeout("timed out"))
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="modelo-test",
            gemini_model_respaldo="",
            gemini_timeout_s=12.0,
        )
        with pytest.raises(ErrorTimeoutIA) as exc_info:
            extraer_documento_desde_imagen(
                imagen_bytes=b"\x89PNG\r\n\x1a\nfalso",
                mime_type="image/png",
                settings=settings,
                client=cliente_fake,
            )
        assert "Tiempo de espera agotado" in str(exc_info.value)
        assert "12 s" in str(exc_info.value)

    def test_extractor_corta_llamada_colgada_por_timeout(self) -> None:
        cliente_colgado = _ClienteFakeGemini(demora_s=1.5)
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="modelo-test",
            gemini_model_respaldo="",
            gemini_timeout_s=0.1,
        )
        inicio = time.perf_counter()
        with pytest.raises(ErrorTimeoutIA) as exc_info:
            extraer_documento_desde_imagen(
                imagen_bytes=b"\x89PNG\r\n\x1a\nfalso",
                mime_type="image/png",
                settings=settings,
                client=cliente_colgado,
            )
        duracion = time.perf_counter() - inicio
        assert duracion < 0.8
        assert "Tiempo de espera agotado" in str(exc_info.value)

    @pytest.mark.parametrize(
        "error_principal",
        [
            RuntimeError("503 Service Unavailable"),
            httpx.ReadTimeout("timed out"),
        ],
    )
    def test_respaldo_se_activa_en_503_o_timeout_y_registra_modelo(
        self,
        error_principal: Exception,
    ) -> None:
        datos = _extraccion_ejemplo()
        respuesta_ok = SimpleNamespace(
            parsed=datos,
            text=datos.model_dump_json(),
            usage_metadata=SimpleNamespace(prompt_token_count=300, candidates_token_count=150),
        )
        cliente_fake = _ClienteFakeGemini(
            respuestas_por_modelo={
                "modelo-principal": error_principal,
                "modelo-respaldo": respuesta_ok,
            }
        )
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="modelo-principal",
            gemini_model_respaldo="modelo-respaldo",
        )

        resultado = extraer_documento_desde_imagen(
            imagen_bytes=b"\x89PNG\r\n\x1a\nfalso",
            mime_type="image/png",
            settings=settings,
            client=cliente_fake,
        )

        assert [c["model"] for c in cliente_fake.llamadas] == [
            "modelo-principal",
            "modelo-respaldo",
        ]
        assert resultado.metadatos.modelo_ia == "modelo-respaldo"
        assert resultado.metadatos.uso_respaldo is True

    def test_respaldo_no_se_activa_en_429(self) -> None:
        datos = _extraccion_ejemplo()
        respuesta_ok = SimpleNamespace(
            parsed=datos,
            text=datos.model_dump_json(),
            usage_metadata=None,
        )
        cliente_fake = _ClienteFakeGemini(
            respuestas_por_modelo={
                "modelo-principal": RuntimeError("429 RESOURCE_EXHAUSTED"),
                "modelo-respaldo": respuesta_ok,
            }
        )
        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-de-prueba",
            gemini_model="modelo-principal",
            gemini_model_respaldo="modelo-respaldo",
        )

        with pytest.raises(ErrorExtraccionIA):
            extraer_documento_desde_imagen(
                imagen_bytes=b"\x89PNG\r\n\x1a\nfalso",
                mime_type="image/png",
                settings=settings,
                client=cliente_fake,
            )

        assert [c["model"] for c in cliente_fake.llamadas] == ["modelo-principal"]


class TestEndpointExtraerPrueba:
    def test_rechaza_archivo_no_imagen(self) -> None:
        client = TestClient(app)
        resp = client.post(
            "/extraer-prueba",
            files={"archivo": ("doc.txt", b"hola", "text/plain")},
        )
        assert resp.status_code == 400

    def test_devuelve_json_extraido_y_reglas_aplicadas(self, monkeypatch) -> None:
        def _fake_extractor(imagen_bytes: bytes, mime_type: str, settings=None, client=None):
            return ResultadoExtraccionIA(
                datos=_extraccion_ejemplo(total=1465120),
                metadatos=MetadatosExtraccion(
                    modelo_ia="modelo-prueba",
                    version_prompt=VERSION_PROMPT,
                    latencia_ms=320,
                    tokens_entrada=300,
                    tokens_salida=150,
                ),
            )

        monkeypatch.setattr(
            router_extraccion,
            "extraer_documento_desde_imagen",
            _fake_extractor,
        )

        client = TestClient(app)
        resp = client.post(
            "/extraer-prueba",
            files={"archivo": ("guia.png", b"\x89PNG\r\n\x1a\n1234", "image/png")},
        )

        assert resp.status_code == 200
        body = resp.json()
        assert body["datos"]["folio"]["valor"] == "4821"
        assert body["metadatos"]["modelo_ia"] == "modelo-prueba"
        assert body["metadatos"]["latencia_ms"] == 320
        assert body["validacion"]["valida"] is False
        assert body["validacion"]["estado_sugerido"] == "por_revisar"
        assert body["validacion"]["errores"][0]["regla"] == "neto_mas_iva_igual_total"
        assert body["validacion"]["errores"][0]["valor_sugerido"] == 1485120

    def test_endpoint_devuelve_estado_error_y_504_en_timeout(self, monkeypatch) -> None:
        def _fake_timeout(imagen_bytes: bytes, mime_type: str, settings=None, client=None):
            raise ErrorTimeoutIA("Tiempo de espera agotado (30 s) al consultar el modelo prueba.")

        monkeypatch.setattr(
            router_extraccion,
            "extraer_documento_desde_imagen",
            _fake_timeout,
        )

        client = TestClient(app)
        resp = client.post(
            "/extraer-prueba",
            files={"archivo": ("guia.png", b"\x89PNG\r\n\x1a\n1234", "image/png")},
        )

        assert resp.status_code == 504
        body = resp.json()
        assert body["estado"] == "error"
        assert "Tiempo de espera agotado" in body["motivo"]

    def test_endpoint_devuelve_estado_error_y_502_en_fallo_ia(self, monkeypatch) -> None:
        def _fake_error(imagen_bytes: bytes, mime_type: str, settings=None, client=None):
            raise ErrorExtraccionIA("Error 503 Service Unavailable")

        monkeypatch.setattr(
            router_extraccion,
            "extraer_documento_desde_imagen",
            _fake_error,
        )

        client = TestClient(app)
        resp = client.post(
            "/extraer-prueba",
            files={"archivo": ("guia.png", b"\x89PNG\r\n\x1a\n1234", "image/png")},
        )

        assert resp.status_code == 502
        body = resp.json()
        assert body["estado"] == "error"
        assert "503" in body["motivo"]

    def test_health_endpoint(self) -> None:
        client = TestClient(app)
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"estado": "ok"}
