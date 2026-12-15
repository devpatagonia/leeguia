import json
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.ia.extractor import extraer_documento_desde_imagen
from app.normalizacion import (
    normalizar_extraccion,
    normalizar_fecha,
    normalizar_folio,
    normalizar_monto,
    normalizar_rut,
)
from app.reglas import evaluar_documento
from app.schemas import (
    CampoEntero,
    CampoTexto,
    CampoTipoDocumento,
    ExtraccionDocumento,
    ItemExtraido,
    TipoDocumento,
)


class TestNormalizarRut:
    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            ("12.345.670-k", "12345670-K"),
            ("12.345.670-K", "12345670-K"),
            ("12345670k", "12345670-K"),
            ("12.345.675-0", "12345675-0"),
            ("R.U.T.: 76.543.210-3", "76543210-3"),
            ("RUT 076.543.210 - 3", "76543210-3"),
            ("  11111111-1  ", "11111111-1"),
        ],
    )
    def test_normaliza_formatos_validos(self, entrada: str, esperado: str) -> None:
        assert normalizar_rut(entrada) == esperado

    def test_rut_vacio_o_none(self) -> None:
        assert normalizar_rut(None) is None
        assert normalizar_rut("") is None
        assert normalizar_rut("   ") is None

    def test_rut_no_reconocible_conserva_texto_limpio(self) -> None:
        assert normalizar_rut("  SIN-RUT  ") == "SIN-RUT"


class TestNormalizarMonto:
    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            (1248000, 1248000),
            (237120.0, 237120),
            (237120.6, 237121),
            ("$ 1.248.000", 1248000),
            ("$1.248.000", 1248000),
            ("CLP 237.120", 237120),
            ("1.248.000,00", 1248000),
            ("1,248,000", 1248000),
            ("1,248,000.00", 1248000),
            ("50.000", 50000),
            ("190", 190),
            ("0", 0),
            ("-15.000", -15000),
        ],
    )
    def test_normaliza_montos(self, entrada, esperado: int) -> None:
        assert normalizar_monto(entrada) == esperado

    @pytest.mark.parametrize("entrada", [None, "", "   ", "abc", True, False])
    def test_montos_invalidos_o_vacios(self, entrada) -> None:
        assert normalizar_monto(entrada) is None


class TestNormalizarFecha:
    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            ("2026-12-10", "2026-12-10"),
            ("2026-3-5", "2026-03-05"),
            ("2026/08/14", "2026-08-14"),
            ("10-12-2026", "2026-12-10"),
            ("10/12/2026", "2026-12-10"),
            ("5.3.2026", "2026-03-05"),
            ("14/08/26", "2026-08-14"),
            ("10 de diciembre de 2026", "2026-12-10"),
            ("5 de Marzo del 2026", "2026-03-05"),
            ("Los Angeles, 14 de dic. de 2026", "2026-12-14"),
            ("2026-12-10T15:30:00", "2026-12-10"),
        ],
    )
    def test_normaliza_fechas(self, entrada: str, esperado: str) -> None:
        assert normalizar_fecha(entrada) == esperado

    def test_fecha_invalida_no_rompe(self) -> None:
        assert normalizar_fecha("31/02/2026") == "31/02/2026"
        assert normalizar_fecha("sin fecha") == "sin fecha"
        assert normalizar_fecha(None) is None
        assert normalizar_fecha("   ") is None


class TestNormalizarFolio:
    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            ("N° 004.821", "4821"),
            ("Nº 10523", "10523"),
            ("# 88", "88"),
            ("000120", "120"),
            ("4821", "4821"),
        ],
    )
    def test_normaliza_folio(self, entrada: str, esperado: str) -> None:
        assert normalizar_folio(entrada) == esperado


class TestNormalizacionIntegradaEnBackend:
    def test_normalizar_extraccion_antes_de_reglas(self) -> None:
        cruda = ExtraccionDocumento(
            tipo_documento=CampoTipoDocumento(valor=TipoDocumento.FACTURA, confianza=96),
            rut_emisor=CampoTexto(valor="12.345.670-k", confianza=95),
            razon_social_emisor=CampoTexto(valor="Ferreteria Biobio SpA", confianza=95),
            folio=CampoTexto(valor="N° 004.821", confianza=97),
            fecha_emision=CampoTexto(valor="10/12/2026", confianza=95),
            rut_receptor=CampoTexto(valor="12.345.675-0", confianza=94),
            items=[
                ItemExtraido(descripcion="  Cemento 25kg  ", cantidad=10, monto=1248000),
            ],
            neto=CampoEntero(valor=1248000, confianza=96),
            iva=CampoEntero(valor=237120, confianza=96),
            total=CampoEntero(valor=1485120, confianza=95),
        )

        normalizada = normalizar_extraccion(cruda)
        assert normalizada.rut_emisor.valor == "12345670-K"
        assert normalizada.rut_receptor.valor == "12345675-0"
        assert normalizada.folio.valor == "4821"
        assert normalizada.fecha_emision.valor == "2026-12-10"
        assert normalizada.items[0].descripcion == "Cemento 25kg"

        resumen = evaluar_documento(normalizada)
        assert resumen.valida is True
        assert resumen.estado_sugerido == "listo"

    def test_extractor_normaliza_json_crudo_con_montos_en_texto_y_rut_con_puntos(self) -> None:
        payload_crudo = {
            "tipo_documento": {"valor": "guia_despacho", "confianza": 97},
            "rut_emisor": {"valor": "12.345.670-k", "confianza": 95},
            "razon_social_emisor": {"valor": "Aridos Quilleco Ltda.", "confianza": 94},
            "folio": {"valor": "N° 004821", "confianza": 98},
            "fecha_emision": {"valor": "10 de diciembre de 2026", "confianza": 95},
            "rut_receptor": {"valor": "12.345.675-0", "confianza": 93},
            "items": [
                {"descripcion": "Ripio m3", "cantidad": 10, "monto": "$ 1.248.000"},
            ],
            "neto": {"valor": "$ 1.248.000", "confianza": 96},
            "iva": {"valor": "237.120", "confianza": 96},
            "total": {"valor": "$ 1.485.120,00", "confianza": 95},
        }

        class _ClienteFake:
            def __init__(self) -> None:
                self.models = self

            def generate_content(self, **kwargs):
                return SimpleNamespace(
                    parsed=None,
                    text=json.dumps(payload_crudo),
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=200,
                        candidates_token_count=120,
                    ),
                )

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-prueba",
            gemini_model="modelo-prueba",
            gemini_model_respaldo="",
        )
        resultado = extraer_documento_desde_imagen(
            imagen_bytes=b"\x89PNG\r\n\x1a\nfake",
            mime_type="image/png",
            settings=settings,
            client=_ClienteFake(),
        )

        assert resultado.datos.rut_emisor.valor == "12345670-K"
        assert resultado.datos.rut_receptor.valor == "12345675-0"
        assert resultado.datos.folio.valor == "4821"
        assert resultado.datos.fecha_emision.valor == "2026-12-10"
        assert resultado.datos.neto.valor == 1248000
        assert resultado.datos.iva.valor == 237120
        assert resultado.datos.total.valor == 1485120
        assert resultado.datos.items[0].monto == 1248000
