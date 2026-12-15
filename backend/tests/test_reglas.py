import pytest

from app.reglas import (
    calcular_dv_rut,
    evaluar_documento,
    normalizar_rut,
    validar_iva,
    validar_rut,
    validar_suma_items,
    validar_total,
)
from app.schemas import (
    CampoEntero,
    CampoTexto,
    CampoTipoDocumento,
    ExtraccionDocumento,
    ItemExtraido,
    SeveridadRegla,
    TipoDocumento,
)


def _crear_extraccion_valida() -> ExtraccionDocumento:
    """Construye una extraccion sintetica valida basada en el caso de ejemplo."""
    return ExtraccionDocumento(
        tipo_documento=CampoTipoDocumento(valor=TipoDocumento.GUIA_DESPACHO, confianza=98),
        rut_emisor=CampoTexto(valor="12345670-K", confianza=97),
        razon_social_emisor=CampoTexto(valor="Aridos y Maderas Quilleco Ltda.", confianza=95),
        folio=CampoTexto(valor="4821", confianza=99),
        fecha_emision=CampoTexto(valor="2026-12-10", confianza=96),
        rut_receptor=CampoTexto(valor="12345675-0", confianza=95),
        items=[
            ItemExtraido(descripcion="Ripio lavado m3", cantidad=12.0, monto=648000),
            ItemExtraido(descripcion="Pino dimensionado 2x4", cantidad=200.0, monto=600000),
        ],
        neto=CampoEntero(valor=1248000, confianza=96),
        iva=CampoEntero(valor=237120, confianza=96),
        total=CampoEntero(valor=1485120, confianza=95),
    )


class TestReglaRutModulo11:
    def test_calcular_dv_numerico(self) -> None:
        assert calcular_dv_rut("11111111") == "1"
        assert calcular_dv_rut("76543210") == "3"
        assert calcular_dv_rut("12345678") == "5"

    def test_calcular_dv_con_k(self) -> None:
        assert calcular_dv_rut("12345670") == "K"

    def test_calcular_dv_con_cero(self) -> None:
        assert calcular_dv_rut("12345675") == "0"

    def test_rut_valido_con_k_mayuscula_y_minuscula(self) -> None:
        res_mayus = validar_rut("12.345.670-K")
        assert res_mayus.aprobada is True
        assert res_mayus.valor_actual == "12345670-K"
        assert res_mayus.valor_sugerido == "12345670-K"

        res_minus = validar_rut("12345670-k")
        assert res_minus.aprobada is True
        assert res_minus.valor_actual == "12345670-K"

    def test_rut_valido_con_cero(self) -> None:
        res = validar_rut("12.345.675-0")
        assert res.aprobada is True
        assert res.valor_actual == "12345675-0"
        assert res.valor_sugerido == "12345675-0"

    def test_rut_invalido_devuelve_regla_y_valor_sugerido_con_k(self) -> None:
        res = validar_rut("12345670-9")
        assert res.aprobada is False
        assert res.regla == "rut_modulo_11"
        assert res.campo == "rut_emisor"
        assert res.severidad == SeveridadRegla.ERROR
        assert res.valor_actual == "12345670-9"
        assert res.valor_sugerido == "12345670-K"

    def test_rut_invalido_devuelve_valor_sugerido_numerico(self) -> None:
        res = validar_rut("76543210-K", campo="rut_receptor")
        assert res.aprobada is False
        assert res.regla == "rut_modulo_11"
        assert res.campo == "rut_receptor"
        assert res.valor_sugerido == "76543210-3"

    @pytest.mark.parametrize("rut_malo", [None, "", "   ", "ABC-1", "12-34-5", "00000000-0"])
    def test_rut_vacio_o_formato_invalido_falla(self, rut_malo: str | None) -> None:
        res = validar_rut(rut_malo)
        assert res.aprobada is False
        assert res.regla == "rut_modulo_11"
        assert res.valor_sugerido is None

    def test_normalizar_rut(self) -> None:
        assert normalizar_rut("12.345.670-k") == "12345670-K"
        assert normalizar_rut("123456750") == "12345675-0"
        assert normalizar_rut("invalido") is None


class TestReglaIva19:
    def test_iva_exacto_aprueba(self) -> None:
        res = validar_iva(neto=1248000, iva=237120)
        assert res.aprobada is True
        assert res.valor_sugerido == 237120

    def test_iva_dentro_de_tolerancia_de_un_peso_aprueba(self) -> None:
        # round(1000 * 0.19) = 190 -> 189 y 191 pasan por tolerancia de 1 peso
        assert validar_iva(neto=1000, iva=189).aprobada is True
        assert validar_iva(neto=1000, iva=191).aprobada is True

    def test_iva_fuera_de_tolerancia_falla_con_sugerencia(self) -> None:
        res = validar_iva(neto=1000, iva=192)
        assert res.aprobada is False
        assert res.regla == "iva_19_porciento"
        assert res.campo == "iva"
        assert res.severidad == SeveridadRegla.ERROR
        assert res.valor_actual == 192
        assert res.valor_sugerido == 190

    def test_iva_faltante_falla_y_sugiere_calculo(self) -> None:
        res = validar_iva(neto=100000, iva=None)
        assert res.aprobada is False
        assert res.regla == "iva_19_porciento"
        assert res.valor_sugerido == 19000

    def test_iva_negativo_falla(self) -> None:
        res = validar_iva(neto=100000, iva=-19000)
        assert res.aprobada is False
        assert res.regla == "iva_19_porciento"
        assert res.valor_sugerido == 19000


class TestReglaNetoMasIvaTotal:
    def test_total_correcto_aprueba(self) -> None:
        res = validar_total(neto=1248000, iva=237120, total=1485120)
        assert res.aprobada is True
        assert res.valor_sugerido == 1485120

    def test_total_incorrecto_falla_con_sugerencia(self) -> None:
        # Caso del mockup P3b: leido 1465120 en vez de 1485120
        res = validar_total(neto=1248000, iva=237120, total=1465120)
        assert res.aprobada is False
        assert res.regla == "neto_mas_iva_igual_total"
        assert res.campo == "total"
        assert res.severidad == SeveridadRegla.ERROR
        assert res.valor_actual == 1465120
        assert res.valor_sugerido == 1485120

    def test_total_con_diferencia_de_un_peso_falla(self) -> None:
        res = validar_total(neto=1000, iva=190, total=1191)
        assert res.aprobada is False
        assert res.regla == "neto_mas_iva_igual_total"
        assert res.valor_sugerido == 1190

    def test_total_faltante_falla_con_sugerencia(self) -> None:
        res = validar_total(neto=50000, iva=9500, total=None)
        assert res.aprobada is False
        assert res.regla == "neto_mas_iva_igual_total"
        assert res.valor_sugerido == 59500


class TestReglaSumaItems:
    def test_suma_items_igual_a_neto_aprueba(self) -> None:
        items = [
            ItemExtraido(descripcion="Cemento 25kg", cantidad=10, monto=50000),
            ItemExtraido(descripcion="Clavos 3 pulgadas", cantidad=5, monto=25000),
        ]
        res = validar_suma_items(items=items, neto=75000)
        assert res.aprobada is True
        assert res.severidad == SeveridadRegla.ADVERTENCIA
        assert res.valor_sugerido == 75000

    def test_suma_items_distinta_a_neto_genera_advertencia_y_sugerencia(self) -> None:
        items = [
            ItemExtraido(descripcion="Cemento 25kg", cantidad=10, monto=50000),
            ItemExtraido(descripcion="Clavos 3 pulgadas", cantidad=5, monto=25000),
        ]
        res = validar_suma_items(items=items, neto=80000)
        assert res.aprobada is False
        assert res.regla == "suma_items_igual_neto"
        assert res.severidad == SeveridadRegla.ADVERTENCIA
        assert res.valor_actual == 80000
        assert res.valor_sugerido == 75000

    def test_sin_items_no_bloquea(self) -> None:
        res = validar_suma_items(items=[], neto=100000)
        assert res.aprobada is True
        assert res.severidad == SeveridadRegla.ADVERTENCIA


class TestEvaluacionCompletaDocumento:
    def test_documento_valido_y_alta_confianza_queda_listo(self) -> None:
        extraccion = _crear_extraccion_valida()
        resumen = evaluar_documento(extraccion)
        assert resumen.valida is True
        assert resumen.errores == []
        assert resumen.advertencias == []
        assert resumen.campos_baja_confianza == []
        assert resumen.estado_sugerido == "listo"

    def test_documento_con_total_malo_queda_por_revisar(self) -> None:
        extraccion = _crear_extraccion_valida()
        extraccion.total.valor = 1465120
        resumen = evaluar_documento(extraccion)
        assert resumen.valida is False
        assert len(resumen.errores) == 1
        assert resumen.errores[0].regla == "neto_mas_iva_igual_total"
        assert resumen.errores[0].valor_sugerido == 1485120
        assert resumen.estado_sugerido == "por_revisar"

    def test_documento_con_baja_confianza_en_campo_critico_queda_por_revisar(self) -> None:
        extraccion = _crear_extraccion_valida()
        extraccion.folio.confianza = 65
        resumen = evaluar_documento(extraccion, umbral_confianza=80)
        assert resumen.valida is True
        assert "folio" in resumen.campos_baja_confianza
        assert resumen.estado_sugerido == "por_revisar"

    def test_advertencia_suma_items_no_invalida_reglas_de_error(self) -> None:
        extraccion = _crear_extraccion_valida()
        extraccion.items[0].monto = 600000
        resumen = evaluar_documento(extraccion)
        assert resumen.valida is True
        assert resumen.errores == []
        assert len(resumen.advertencias) == 1
        assert resumen.advertencias[0].regla == "suma_items_igual_neto"
        assert resumen.advertencias[0].valor_sugerido == 1200000
        assert resumen.estado_sugerido == "listo"

    def test_mensajes_en_espanol_con_tildes_separador_miles_y_distincion_rut(self) -> None:
        r_emisor_ok = validar_rut("12345670-K", campo="rut_emisor")
        assert "RUT emisor" in r_emisor_ok.mensaje
        assert "válido según módulo 11" in r_emisor_ok.mensaje

        r_receptor_err = validar_rut("76543210-K", campo="rut_receptor")
        assert "RUT receptor" in r_receptor_err.mensaje
        assert "Dígito verificador inválido" in r_receptor_err.mensaje
        assert "76.543.210-3" in r_receptor_err.mensaje

        r_iva_err = validar_iva(neto=1248000, iva=200000)
        assert "1.248.000" in r_iva_err.mensaje
        assert "200.000" in r_iva_err.mensaje
        assert "237.120" in r_iva_err.mensaje

        r_total_err = validar_total(neto=1248000, iva=237120, total=1465120)
        assert "1.248.000" in r_total_err.mensaje
        assert "237.120" in r_total_err.mensaje
        assert "1.485.120" in r_total_err.mensaje
        assert "total leído es 1.465.120" in r_total_err.mensaje

        r_total_ok = validar_total(neto=1248000, iva=237120, total=1485120)
        assert "Neto más IVA" in r_total_ok.mensaje
