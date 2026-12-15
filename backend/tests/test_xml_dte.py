import json
from pathlib import Path

import pytest

from app.reglas import evaluar_documento
from app.schemas import TipoDocumento
from app.xml_dte import ErrorXMLDTE, parsear_xml_dte

DATA_XML_DIR = Path(__file__).resolve().parents[2] / "data" / "xml"


class TestParserXmlDte:
    def test_parsea_los_5_xml_de_ejemplo_contra_clave(self) -> None:
        ruta_clave = DATA_XML_DIR / "clave.json"
        assert ruta_clave.exists(), "Debe existir data/xml/clave.json"

        clave = json.loads(ruta_clave.read_text(encoding="utf-8"))
        documentos = clave["documentos"]
        assert len(documentos) == 5

        for esperado in documentos:
            xml_bytes = (DATA_XML_DIR / esperado["archivo"]).read_bytes()
            datos, latencia_ms = parsear_xml_dte(xml_bytes)

            assert latencia_ms >= 0
            assert datos.tipo_documento.valor == TipoDocumento(esperado["tipo_documento"])
            assert datos.tipo_documento.confianza == 100
            assert datos.rut_emisor.valor == esperado["rut_emisor"]
            assert datos.rut_emisor.confianza == 100
            assert datos.razon_social_emisor.valor == esperado["razon_social_emisor"]
            assert datos.folio.valor == esperado["folio"]
            assert datos.fecha_emision.valor == esperado["fecha_emision"]
            assert datos.rut_receptor.valor == esperado["rut_receptor"]
            assert datos.neto.valor == esperado["neto"]
            assert datos.iva.valor == esperado["iva"]
            assert datos.total.valor == esperado["total"]
            assert len(datos.items) == len(esperado["items"])

            resumen = evaluar_documento(datos)
            assert resumen.valida is True
            assert resumen.estado_sugerido == "listo"

    def test_rechaza_xml_vacio_o_mal_formado(self) -> None:
        with pytest.raises(ErrorXMLDTE):
            parsear_xml_dte(b"")

        with pytest.raises(ErrorXMLDTE):
            parsear_xml_dte(b"<DTE><sin_cerrar>")

    def test_rechaza_xml_sin_nodo_documento(self) -> None:
        with pytest.raises(ErrorXMLDTE):
            parsear_xml_dte(b"<OtroDocumento><Valor>1</Valor></OtroDocumento>")
