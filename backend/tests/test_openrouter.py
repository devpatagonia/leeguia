import base64
import csv
import json
from pathlib import Path
import sys

import httpx
from PIL import Image
import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import Settings
from app.ia.extractor import (
    PROMPT_EXTRACCION,
    VERSION_PROMPT,
    ErrorExtraccionIA,
    ErrorHTTPProveedor,
    ErrorTimeoutIA,
    clasificar_error_reintentable,
    extraer_con_reintentos_y_respaldo,
    extraer_documento_desde_imagen,
)
from app.ia.proveedores import (
    ProveedorOpenRouter,
    construir_json_schema_openai,
)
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
from eval.evaluar import evaluar_conjunto


def _payload_extraccion_cruda() -> dict:
    return {
        "tipo_documento": {"valor": "factura", "confianza": 98, "bbox": [60, 760, 240, 1170]},
        "rut_emisor": {"valor": "76.123.456-0", "confianza": 97, "bbox": [75, 780, 110, 1120]},
        "razon_social_emisor": {"valor": "Aridos y Maderas Quilleco Ltda.", "confianza": 96},
        "folio": {"valor": "N° 004821", "confianza": 99},
        "fecha_emision": {"valor": "10/12/2026", "confianza": 96},
        "rut_receptor": {"valor": "76.854.019-5", "confianza": 95},
        "items": [
            {"descripcion": "Ripio lavado m3", "cantidad": 12.0, "monto": "$ 1.248.000"},
        ],
        "neto": {"valor": "$ 1.248.000", "confianza": 96},
        "iva": {"valor": "237.120", "confianza": 96},
        "total": {"valor": "$ 1.485.120", "confianza": 95},
    }


def _respuesta_openrouter_ok(
    modelo: str = "google/gemini-3.5-flash-lite",
    costo: float = 0.000215,
) -> dict:
    return {
        "id": "gen-test-001",
        "model": modelo,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": json.dumps(_payload_extraccion_cruda()),
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 520,
            "completion_tokens": 210,
            "total_tokens": 730,
            "cost": costo,
        },
    }


def _resultado_fake(
    proveedor: str,
    modelo: str,
    costo_usd: float | None = None,
    folio: str = "4821",
    uso_respaldo: bool = False,
) -> ResultadoExtraccionIA:
    return ResultadoExtraccionIA(
        datos=ExtraccionDocumento(
            tipo_documento=CampoTipoDocumento(valor=TipoDocumento.FACTURA, confianza=98),
            rut_emisor=CampoTexto(valor="76123456-0", confianza=97),
            razon_social_emisor=CampoTexto(valor="Aridos y Maderas Quilleco Ltda.", confianza=95),
            folio=CampoTexto(valor=folio, confianza=99),
            fecha_emision=CampoTexto(valor="2026-12-10", confianza=96),
            rut_receptor=CampoTexto(valor="76854019-5", confianza=95),
            items=[ItemExtraido(descripcion="Ripio", cantidad=12.0, monto=1248000)],
            neto=CampoEntero(valor=1248000, confianza=96),
            iva=CampoEntero(valor=237120, confianza=96),
            total=CampoEntero(valor=1485120, confianza=95),
        ),
        metadatos=MetadatosExtraccion(
            proveedor=proveedor,
            modelo_ia=modelo,
            version_prompt=VERSION_PROMPT,
            latencia_ms=420,
            tokens_entrada=520,
            tokens_salida=210,
            costo_usd=costo_usd,
            uso_respaldo=uso_respaldo,
        ),
    )


class TestProveedorOpenRouter:
    def test_json_schema_openai_es_estricto(self) -> None:
        schema = construir_json_schema_openai(ExtraccionDocumento)
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"].keys())
        for def_schema in schema.get("$defs", {}).values():
            if def_schema.get("type") == "object" and "properties" in def_schema:
                assert def_schema["additionalProperties"] is False
                assert set(def_schema["required"]) == set(def_schema["properties"].keys())

    def test_envia_imagen_base64_json_schema_y_extrae_costo_usd(self) -> None:
        capturado: dict = {}
        imagen_falsa = b"\x89PNG\r\n\x1a\ncontenido-png-prueba"

        def _handler(request: httpx.Request) -> httpx.Response:
            capturado["url"] = str(request.url)
            capturado["auth"] = request.headers.get("authorization")
            capturado["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json=_respuesta_openrouter_ok(costo=0.000215))

        client = httpx.Client(transport=httpx.MockTransport(_handler))
        settings = Settings(
            proveedor_ia="openrouter",
            proveedor_ia_respaldo="",
            openrouter_api_key="or-clave-simulada",
            openrouter_model="google/gemini-3.5-flash-lite",
            openrouter_base_url="https://openrouter.ai/api/v1",
            gemini_timeout_s=25.0,
        )

        resultado = extraer_documento_desde_imagen(
            imagen_bytes=imagen_falsa,
            mime_type="image/png",
            settings=settings,
            client=client,
        )
        client.close()

        assert capturado["url"] == "https://openrouter.ai/api/v1/chat/completions"
        assert capturado["auth"] == "Bearer or-clave-simulada"

        body = capturado["body"]
        assert body["model"] == "google/gemini-3.5-flash-lite"
        assert body["usage"] == {"include": True}
        assert body["response_format"]["type"] == "json_schema"
        assert body["response_format"]["json_schema"]["strict"] is True
        assert body["messages"][0]["content"][0]["text"] == PROMPT_EXTRACCION

        b64_esperado = base64.b64encode(imagen_falsa).decode("ascii")
        assert (
            body["messages"][0]["content"][1]["image_url"]["url"]
            == f"data:image/png;base64,{b64_esperado}"
        )

        # Datos normalizados
        assert resultado.datos.rut_emisor.valor == "76123456-0"
        assert resultado.datos.rut_receptor.valor == "76854019-5"
        assert resultado.datos.folio.valor == "4821"
        assert resultado.datos.fecha_emision.valor == "2026-12-10"
        assert resultado.datos.neto.valor == 1248000
        assert resultado.datos.iva.valor == 237120
        assert resultado.datos.total.valor == 1485120

        # Metadatos con proveedor y costo_usd
        assert resultado.metadatos.proveedor == "openrouter"
        assert resultado.metadatos.modelo_ia == "google/gemini-3.5-flash-lite"
        assert resultado.metadatos.version_prompt == VERSION_PROMPT
        assert resultado.metadatos.tokens_entrada == 520
        assert resultado.metadatos.tokens_salida == 210
        assert resultado.metadatos.costo_usd == pytest.approx(0.000215)
        assert resultado.metadatos.uso_respaldo is False

    @pytest.mark.parametrize(
        ("status_code", "tipo_esperado"),
        [
            (429, "429"),
            (500, "500"),
            (502, "502"),
            (503, "503"),
        ],
    )
    def test_errores_http_reintentables_en_openrouter(
        self,
        status_code: int,
        tipo_esperado: str,
    ) -> None:
        def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status_code,
                json={"error": {"message": f"Fallo temporal {status_code}"}},
            )

        client = httpx.Client(transport=httpx.MockTransport(_handler))
        settings = Settings(
            proveedor_ia="openrouter",
            proveedor_ia_respaldo="",
            openrouter_api_key="or-clave-simulada",
            openrouter_model="google/gemini-3.5-flash-lite",
            openrouter_base_url="https://openrouter.ai/api/v1",
        )
        proveedor = ProveedorOpenRouter(settings=settings, http_client=client)

        with pytest.raises(ErrorHTTPProveedor) as exc_info:
            proveedor.extraer(
                imagen_bytes=b"\x89PNG\r\n\x1a\n123",
                mime_type="image/png",
                modelo="google/gemini-3.5-flash-lite",
                timeout_s=10.0,
            )
        client.close()

        assert exc_info.value.status_code == status_code
        assert clasificar_error_reintentable(exc_info.value) == tipo_esperado

    def test_timeout_en_openrouter_lanza_error_timeout_ia(self) -> None:
        def _handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out")

        client = httpx.Client(transport=httpx.MockTransport(_handler))
        settings = Settings(
            proveedor_ia="openrouter",
            proveedor_ia_respaldo="",
            openrouter_api_key="or-clave-simulada",
            openrouter_model="google/gemini-3.5-flash-lite",
            openrouter_base_url="https://openrouter.ai/api/v1",
        )
        proveedor = ProveedorOpenRouter(settings=settings, http_client=client)

        with pytest.raises(ErrorTimeoutIA) as exc_info:
            proveedor.extraer(
                imagen_bytes=b"\x89PNG\r\n\x1a\n123",
                mime_type="image/png",
                modelo="google/gemini-3.5-flash-lite",
                timeout_s=15.0,
            )
        client.close()

        assert "Tiempo de espera agotado" in str(exc_info.value)
        assert clasificar_error_reintentable(exc_info.value) == "timeout"

    def test_error_embebido_en_http_200_de_openrouter(self) -> None:
        def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"error": {"code": 503, "message": "Provider overloaded"}},
            )

        client = httpx.Client(transport=httpx.MockTransport(_handler))
        settings = Settings(
            proveedor_ia="openrouter",
            proveedor_ia_respaldo="",
            openrouter_api_key="or-clave-simulada",
            openrouter_model="google/gemini-3.5-flash-lite",
            openrouter_base_url="https://openrouter.ai/api/v1",
        )
        proveedor = ProveedorOpenRouter(settings=settings, http_client=client)

        with pytest.raises(ErrorHTTPProveedor) as exc_info:
            proveedor.extraer(
                imagen_bytes=b"\x89PNG\r\n\x1a\n123",
                mime_type="image/png",
                modelo="google/gemini-3.5-flash-lite",
                timeout_s=10.0,
            )
        client.close()

        assert exc_info.value.status_code == 503
        assert clasificar_error_reintentable(exc_info.value) == "503"


class TestRespaldoEntreProveedoresYCostos:
    def test_respaldo_de_gemini_a_openrouter_tras_agotar_503(self) -> None:
        llamadas: list[tuple[str, str]] = []
        stats: dict = {}

        def _fake_extractor(**kwargs):
            prov = kwargs.get("proveedor_override", "gemini")
            mod = kwargs["modelo_override"]
            llamadas.append((prov, mod))
            if prov == "gemini":
                raise ErrorExtraccionIA("503 Service Unavailable")
            return _resultado_fake(
                proveedor="openrouter",
                modelo=mod,
                costo_usd=0.00025,
            )

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="openrouter",
            gemini_api_key="clave-gemini",
            gemini_model="gemini-3.5-flash-lite",
            openrouter_api_key="clave-or",
            openrouter_model="google/gemini-3.5-flash-lite",
        )

        res = extraer_con_reintentos_y_respaldo(
            imagen_bytes=b"\x89PNG\r\n\x1a\n123",
            mime_type="image/png",
            settings=settings,
            max_intentos=3,
            espera_base_reintento=0.05,
            extractor_fn=_fake_extractor,
            sleep_fn=lambda _: None,
            estadisticas_out=stats,
        )

        assert llamadas == [
            ("gemini", "gemini-3.5-flash-lite"),
            ("gemini", "gemini-3.5-flash-lite"),
            ("gemini", "gemini-3.5-flash-lite"),
            ("openrouter", "google/gemini-3.5-flash-lite"),
        ]
        assert res.metadatos.proveedor == "openrouter"
        assert res.metadatos.modelo_ia == "google/gemini-3.5-flash-lite"
        assert res.metadatos.uso_respaldo is True
        assert res.metadatos.costo_usd == pytest.approx(0.00025)
        assert stats["proveedor_respondio"] == "openrouter"
        assert stats["reintentos_503"] == 2
        assert stats["uso_respaldo"] is True

    def test_reintenta_502_en_openrouter_y_reporta_costos_usd_y_clp_en_evaluar(
        self,
        tmp_path: Path,
    ) -> None:
        dir_prueba = tmp_path / "prueba"
        dir_salida = tmp_path / "resultados"
        dir_prueba.mkdir()

        for nombre in ("doc_001.jpg", "doc_002.jpg"):
            img = Image.new("RGB", (200, 200), (255, 255, 255))
            img.save(dir_prueba / nombre, format="JPEG")

        clave = {
            "semilla": 1,
            "conjunto": "prueba",
            "total_documentos": 2,
            "documentos": [
                {
                    "archivo": "doc_001.jpg",
                    "formato": "jpg",
                    "plantilla": "clasica_sii",
                    "rut_emisor": "76123456-0",
                    "folio": "4821",
                    "fecha_emision": "2026-12-10",
                    "neto": 1248000,
                    "iva": 237120,
                    "total": 1485120,
                },
                {
                    "archivo": "doc_002.jpg",
                    "formato": "jpg",
                    "plantilla": "moderna_corporativa",
                    "rut_emisor": "76123456-0",
                    "folio": "4822",
                    "fecha_emision": "2026-12-10",
                    "neto": 1248000,
                    "iva": 237120,
                    "total": 1485120,
                },
            ],
        }
        (dir_prueba / "clave.json").write_text(json.dumps(clave), encoding="utf-8")

        paso = {"n": 0}

        def _fake_openrouter(**kwargs):
            paso["n"] += 1
            if paso["n"] == 1:
                raise ErrorHTTPProveedor("OpenRouter devolvio HTTP 502: Bad Gateway", status_code=502)
            if paso["n"] == 2:
                return _resultado_fake(
                    proveedor="openrouter",
                    modelo="google/gemini-3.5-flash-lite",
                    costo_usd=0.0002,
                    folio="4821",
                )
            return _resultado_fake(
                proveedor="openrouter",
                modelo="google/gemini-3.5-flash-lite",
                costo_usd=0.0004,
                folio="4822",
            )

        settings = Settings(
            proveedor_ia="openrouter",
            proveedor_ia_respaldo="",
            openrouter_api_key="clave-or",
            openrouter_model="google/gemini-3.5-flash-lite",
            openrouter_base_url="https://openrouter.ai/api/v1",
            usd_clp=950.0,
        )

        metricas, ruta_csv, ruta_md = evaluar_conjunto(
            dir_prueba=dir_prueba,
            dir_salida=dir_salida,
            modelo="google/gemini-3.5-flash-lite",
            proveedor="openrouter",
            conjunto="prueba",
            pausa=0.0,
            max_intentos=3,
            espera_base_reintento=0.05,
            settings=settings,
            extractor_fn=_fake_openrouter,
            sleep_fn=lambda _: None,
            fecha_str="2026-12-15_1230",
        )

        assert metricas["reintentos_por_tipo"]["502"] == 1
        assert metricas["documentos_con_reintento"]["cantidad"] == 1
        assert metricas["exactitud_global"]["porcentaje"] == 100.0

        costos = metricas["costos"]
        assert costos["documentos_con_costo"] == 2
        assert costos["costo_total_usd"] == pytest.approx(0.0006)
        assert costos["costo_total_clp"] == pytest.approx(0.57)
        assert costos["costo_medio_usd"] == pytest.approx(0.0003)
        assert costos["costo_medio_clp"] == pytest.approx(0.28, abs=0.02)
        assert costos["costo_1000_docs_usd"] == pytest.approx(0.3)
        assert costos["costo_1000_docs_clp"] == pytest.approx(285.0)

        with ruta_csv.open("r", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        assert filas[0]["proveedor_respondio"] == "openrouter"
        assert filas[0]["reintentos_502"] == "1"
        assert float(filas[0]["costo_usd"]) == pytest.approx(0.0002)
        assert float(filas[1]["costo_usd"]) == pytest.approx(0.0004)

        md = ruta_md.read_text(encoding="utf-8")
        assert "Proveedor principal: `openrouter`" in md
        assert "Costo medio por documento" in md
        assert "Costo total de la evaluacion" in md
        assert "Costo estimado por 1.000 documentos" in md
        assert "CLP 285" in md
