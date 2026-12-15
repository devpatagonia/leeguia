import io

from fastapi.testclient import TestClient
from PIL import Image
import pymupdf
import pytest

from app.ia.extractor import VERSION_PROMPT
from app.main import app
from app.preprocesamiento import (
    ErrorFormatoNoSoportado,
    ErrorPreprocesamiento,
    pdf_primera_pagina_a_png,
    preparar_imagen_para_ia,
)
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


def _crear_pdf_prueba(num_paginas: int = 1) -> bytes:
    doc = pymupdf.open()
    for i in range(num_paginas):
        pagina = doc.new_page(width=400, height=600)
        pagina.insert_text((50, 100), f"FACTURA ELECTRONICA PAGINA {i + 1}")
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class TestPreprocesamientoPdf:
    def test_convierte_primera_pagina_pdf_a_png_valido(self) -> None:
        pdf_bytes = _crear_pdf_prueba(num_paginas=2)
        png_bytes = pdf_primera_pagina_a_png(pdf_bytes, dpi=150)

        assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        img = Image.open(io.BytesIO(png_bytes))
        assert img.format == "PNG"
        assert img.width > 500
        assert img.height > 800

    def test_preparar_imagen_convierte_pdf_y_mantiene_imagenes(self) -> None:
        pdf_bytes = _crear_pdf_prueba(num_paginas=1)
        img_bytes, mime = preparar_imagen_para_ia(pdf_bytes, "application/pdf")
        assert mime == "image/png"
        assert img_bytes.startswith(b"\x89PNG")

        # Fallback por extension cuando llega application/octet-stream
        img_bytes2, mime2 = preparar_imagen_para_ia(
            pdf_bytes,
            "application/octet-stream",
            nombre_archivo="factura_01.pdf",
        )
        assert mime2 == "image/png"
        assert img_bytes2.startswith(b"\x89PNG")

    def test_pdf_corrupto_lanza_error_controlado(self) -> None:
        with pytest.raises(ErrorPreprocesamiento):
            pdf_primera_pagina_a_png(b"%PDF-corrupto-sin-estructura")

    def test_formato_no_soportado_lanza_error(self) -> None:
        with pytest.raises(ErrorFormatoNoSoportado):
            preparar_imagen_para_ia(b"texto plano", "text/plain", nombre_archivo="a.txt")


class TestEndpointExtraerPruebaConPdf:
    def test_endpoint_acepta_pdf_convierte_a_png_y_normaliza(self, monkeypatch) -> None:
        recibido: dict = {}

        def _fake_extractor(imagen_bytes: bytes, mime_type: str, settings=None, client=None):
            recibido["bytes"] = imagen_bytes
            recibido["mime_type"] = mime_type
            return ResultadoExtraccionIA(
                datos=ExtraccionDocumento(
                    tipo_documento=CampoTipoDocumento(valor=TipoDocumento.FACTURA, confianza=98),
                    rut_emisor=CampoTexto(valor="12.345.670-k", confianza=96),
                    razon_social_emisor=CampoTexto(valor="Ferreteria Biobio SpA", confianza=95),
                    folio=CampoTexto(valor="N° 009912", confianza=97),
                    fecha_emision=CampoTexto(valor="15/12/2026", confianza=96),
                    rut_receptor=CampoTexto(valor="12.345.675-0", confianza=95),
                    items=[ItemExtraido(descripcion="Cemento", cantidad=20, monto=100000)],
                    neto=CampoEntero(valor=100000, confianza=96),
                    iva=CampoEntero(valor=19000, confianza=96),
                    total=CampoEntero(valor=119000, confianza=96),
                ),
                metadatos=MetadatosExtraccion(
                    modelo_ia="modelo-prueba",
                    version_prompt=VERSION_PROMPT,
                    latencia_ms=410,
                    tokens_entrada=350,
                    tokens_salida=160,
                ),
            )

        monkeypatch.setattr(
            router_extraccion,
            "extraer_documento_desde_imagen",
            _fake_extractor,
        )

        pdf_bytes = _crear_pdf_prueba(num_paginas=1)
        client = TestClient(app)
        resp = client.post(
            "/extraer-prueba",
            files={"archivo": ("guia_escaneada.pdf", pdf_bytes, "application/pdf")},
        )

        assert resp.status_code == 200
        assert recibido["mime_type"] == "image/png"
        assert recibido["bytes"].startswith(b"\x89PNG")

        body = resp.json()
        assert body["datos"]["rut_emisor"]["valor"] == "12345670-K"
        assert body["datos"]["rut_receptor"]["valor"] == "12345675-0"
        assert body["datos"]["folio"]["valor"] == "9912"
        assert body["datos"]["fecha_emision"]["valor"] == "2026-12-15"
        assert body["validacion"]["valida"] is True
        assert body["validacion"]["estado_sugerido"] == "listo"

    def test_endpoint_rechaza_pdf_corrupto_con_422(self) -> None:
        client = TestClient(app)
        resp = client.post(
            "/extraer-prueba",
            files={"archivo": ("roto.pdf", b"no es pdf real", "application/pdf")},
        )
        assert resp.status_code == 422
