import csv
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pymupdf
from sqlalchemy.orm import Session

from app.ia.extractor import VERSION_PROMPT, ErrorTimeoutIA
from app.main import app
from app.models import Documento, Usuario
from app.routers import documentos as router_documentos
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
from seed import crear_usuario_demo

DATA_XML_DIR = Path(__file__).resolve().parents[2] / "data" / "xml"


def _imagen_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (300, 400), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=400)
    page.insert_text((30, 80), "GUIA DE DESPACHO ELECTRONICA")
    data = doc.tobytes()
    doc.close()
    return data


def _resultado_ia_simulado(
    folio: str = "4821",
    fecha: str = "2026-12-10",
    total: int = 1485120,
    conf_total: int = 95,
    proveedor: str = "openrouter",
    modelo: str = "google/gemini-3.5-flash-lite",
    costo_usd: float | None = 0.00025,
) -> ResultadoExtraccionIA:
    return ResultadoExtraccionIA(
        datos=ExtraccionDocumento(
            tipo_documento=CampoTipoDocumento(valor=TipoDocumento.GUIA_DESPACHO, confianza=98),
            rut_emisor=CampoTexto(valor="76.123.456-0", confianza=97, bbox=[75, 780, 110, 1120]),
            razon_social_emisor=CampoTexto(valor="Aridos y Maderas Quilleco Ltda.", confianza=96),
            folio=CampoTexto(valor=folio, confianza=99),
            fecha_emision=CampoTexto(valor=fecha, confianza=96),
            rut_receptor=CampoTexto(valor="76.854.019-5", confianza=95),
            items=[
                ItemExtraido(descripcion="Ripio lavado m3", cantidad=12.0, monto=648000),
                ItemExtraido(descripcion="Pino dimensionado 2x4", cantidad=200.0, monto=600000),
            ],
            neto=CampoEntero(valor=1248000, confianza=96),
            iva=CampoEntero(valor=237120, confianza=96),
            total=CampoEntero(valor=total, confianza=conf_total, bbox=[1340, 920, 1385, 1160]),
        ),
        metadatos=MetadatosExtraccion(
            proveedor=proveedor,
            modelo_ia=modelo,
            version_prompt=VERSION_PROMPT,
            latencia_ms=850,
            tokens_entrada=510,
            tokens_salida=215,
            costo_usd=costo_usd,
            uso_respaldo=False,
        ),
    )


def _autenticar_ana(client: TestClient, db: Session) -> tuple[dict[str, str], Usuario]:
    usuario, _ = crear_usuario_demo(
        db=db,
        email="ana.rios@comercialnandu.cl",
        password="ClaveDemoSeguro123!",
    )
    resp = client.post(
        "/auth/login",
        json={
            "email": "ana.rios@comercialnandu.cl",
            "password": "ClaveDemoSeguro123!",
        },
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, usuario


class TestAuthYSeed:
    def test_seed_crea_ana_rios_y_login_registra_privacidad_al_primer_ingreso(
        self,
        db_session: Session,
    ) -> None:
        usuario, creado = crear_usuario_demo(
            db=db_session,
            email="ana.rios@comercialnandu.cl",
            password="ClaveDemoSeguro123!",
        )
        assert creado is True
        assert usuario.nombre == "Ana Rios"
        assert usuario.rol == "administracion"
        assert usuario.acepto_privacidad_en is None

        # Seed idempotente
        usuario2, creado2 = crear_usuario_demo(
            db=db_session,
            email="ana.rios@comercialnandu.cl",
            password="ClaveDemoSeguro123!",
        )
        assert creado2 is False
        assert usuario2.id == usuario.id

        client = TestClient(app)

        # Contrasena incorrecta
        resp_mal = client.post(
            "/auth/login",
            json={"email": "ana.rios@comercialnandu.cl", "password": "incorrecta"},
        )
        assert resp_mal.status_code == 401

        # Primer login registra acepto_privacidad_en
        resp1 = client.post(
            "/auth/login",
            json={"email": "ana.rios@comercialnandu.cl", "password": "ClaveDemoSeguro123!"},
        )
        assert resp1.status_code == 200
        body1 = resp1.json()
        assert body1["token_type"] == "bearer"
        primera_fecha = body1["usuario"]["acepto_privacidad_en"]
        assert primera_fecha is not None

        # /auth/me requiere token y devuelve perfil
        assert client.get("/auth/me").status_code == 401
        resp_me = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {body1['access_token']}"},
        )
        assert resp_me.status_code == 200
        assert resp_me.json()["email"] == "ana.rios@comercialnandu.cl"
        assert resp_me.json()["acepto_privacidad_en"] == primera_fecha

        # Segundo login conserva la fecha original de acepto_privacidad_en
        resp2 = client.post(
            "/auth/login",
            json={"email": "ana.rios@comercialnandu.cl", "password": "ClaveDemoSeguro123!"},
        )
        assert resp2.status_code == 200
        assert resp2.json()["usuario"]["acepto_privacidad_en"] == primera_fecha

    def test_cors_permite_frontend_localhost_5173(self) -> None:
        client = TestClient(app)
        resp = client.options(
            "/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

    def test_endpoints_protegidos_rechazan_sin_token(self, db_session: Session) -> None:
        client = TestClient(app)
        assert client.get("/documentos").status_code == 401
        assert client.get("/metricas").status_code == 401
        assert client.get("/documentos/exportar.csv").status_code == 401
        assert client.post(
            "/documentos",
            files={"archivo": ("guia.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        ).status_code == 401


class TestFlujoCompletoDocumentosYMetricas:
    def test_flujo_subir_corregir_validar_archivo_xml_filtros_csv_y_metricas(
        self,
        db_session: Session,
        monkeypatch,
    ) -> None:
        client = TestClient(app)
        headers, _ = _autenticar_ana(client, db_session)

        # 1) Subir PDF con total mal leido -> queda por_revisar
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(
                folio="4821",
                fecha="2026-12-10",
                total=1465120,
                conf_total=64,
                costo_usd=0.0003,
            ),
        )
        resp_pdf = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("guia_quilleco.pdf", _pdf_bytes(), "application/pdf")},
        )
        assert resp_pdf.status_code == 201
        doc1 = resp_pdf.json()
        doc1_id = doc1["id"]
        assert doc1["origen"] == "pdf"
        assert doc1["fuente"] == "ia"
        assert doc1["estado"] == "por_revisar"
        assert doc1["proveedor_ia"] == "openrouter"
        assert doc1["modelo_ia"] == "google/gemini-3.5-flash-lite"
        assert doc1["version_prompt"] == VERSION_PROMPT
        assert doc1["tokens_entrada"] == 510
        assert doc1["tokens_salida"] == 215
        assert doc1["costo_usd"] == 0.0003
        assert doc1["validacion"]["valida"] is False
        assert doc1["validacion"]["errores"][0]["regla"] == "neto_mas_iva_igual_total"
        assert doc1["validacion"]["errores"][0]["valor_sugerido"] == 1485120

        # Intentar validar con error de regla debe fallar con 400
        resp_val_fail = client.put(f"/documentos/{doc1_id}/validar", headers=headers)
        assert resp_val_fail.status_code == 400

        # Corregir el campo total -> registra correccion y pasa a listo
        resp_corr = client.put(
            f"/documentos/{doc1_id}/campos/total",
            headers=headers,
            json={"valor": 1485120},
        )
        assert resp_corr.status_code == 200
        doc1_corr = resp_corr.json()
        assert doc1_corr["estado"] == "listo"
        assert doc1_corr["validacion"]["valida"] is True
        assert len(doc1_corr["correcciones"]) == 1
        assert doc1_corr["correcciones"][0]["campo_nombre"] == "total"
        assert doc1_corr["correcciones"][0]["valor_anterior"] == "1465120"
        assert doc1_corr["correcciones"][0]["valor_nuevo"] == "1485120"
        assert doc1_corr["correcciones"][0]["usuario_nombre"] == "Ana Rios"

        # Ajustar subido_en 60 segundos atras para medir tiempo real en metricas
        doc1_orm = db_session.get(Documento, doc1_id)
        assert doc1_orm is not None
        doc1_orm.subido_en = datetime.now(timezone.utc) - timedelta(seconds=60)
        db_session.commit()

        # Validar documento -> copia valor_ia a valor_final en no corregidos y marca validado
        resp_val_ok = client.put(f"/documentos/{doc1_id}/validar", headers=headers)
        assert resp_val_ok.status_code == 200
        doc1_val = resp_val_ok.json()
        assert doc1_val["estado"] == "validado"
        assert doc1_val["validado_en"] is not None
        assert doc1_val["tiempo_validacion_seg"] >= 59.0

        campos_por_nombre = {c["nombre"]: c for c in doc1_val["campos"]}
        assert campos_por_nombre["total"]["corregido"] is True
        assert campos_por_nombre["total"]["valor_final"] == "1485120"
        assert campos_por_nombre["rut_emisor"]["corregido"] is False
        assert campos_por_nombre["rut_emisor"]["valor_final"] == "76123456-0"

        # Descargar archivo original (con token)
        assert client.get(f"/documentos/{doc1_id}/archivo").status_code == 401
        resp_file = client.get(f"/documentos/{doc1_id}/archivo", headers=headers)
        assert resp_file.status_code == 200
        assert resp_file.headers["content-type"] == "application/pdf"
        assert resp_file.content.startswith(b"%PDF")

        # Obtener imagen renderizada de PDF (PNG de primera pagina, requiere token)
        assert client.get(f"/documentos/{doc1_id}/imagen").status_code == 401
        resp_img = client.get(f"/documentos/{doc1_id}/imagen", headers=headers)
        assert resp_img.status_code == 200
        assert resp_img.headers["content-type"] == "image/png"
        assert resp_img.content.startswith(b"\x89PNG")

        # 2) Importar XML del SII sin IA -> confianza 100, costo 0, estado listo
        xml_bytes = (DATA_XML_DIR / "dte_001.xml").read_bytes()
        resp_xml = client.post(
            "/documentos/xml",
            headers=headers,
            files={"archivo": ("dte_001.xml", xml_bytes, "application/xml")},
        )
        assert resp_xml.status_code == 201
        doc_xml = resp_xml.json()
        assert client.get(f"/documentos/{doc_xml['id']}/imagen", headers=headers).status_code == 404
        assert doc_xml["origen"] == "xml"
        assert doc_xml["fuente"] == "xml"
        assert doc_xml["estado"] == "listo"
        assert doc_xml["costo_usd"] == 0.0
        assert doc_xml["modelo_ia"] is None
        assert all(c["confianza"] == 100 for c in doc_xml["campos"])

        # Validar el documento XML
        doc_xml_orm = db_session.get(Documento, doc_xml["id"])
        assert doc_xml_orm is not None
        doc_xml_orm.subido_en = datetime.now(timezone.utc) - timedelta(seconds=30)
        db_session.commit()
        resp_xml_val = client.put(f"/documentos/{doc_xml['id']}/validar", headers=headers)
        assert resp_xml_val.status_code == 200
        assert resp_xml_val.json()["estado"] == "validado"

        # 3) Subir foto cuando falla la IA por timeout -> estado error con motivo, sin caerse
        def _falla_timeout(**kwargs):
            raise ErrorTimeoutIA("Tiempo de espera agotado (30 s) al consultar OpenRouter.")

        monkeypatch.setattr(router_documentos, "ejecutar_extraccion_ia", _falla_timeout)
        resp_err = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("borrosa.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert resp_err.status_code == 201
        doc_err = resp_err.json()
        assert doc_err["estado"] == "error"
        assert "Tiempo de espera agotado" in doc_err["mensaje_error"]

        # 4) Listar documentos con filtros y paginacion
        resp_all = client.get("/documentos?pagina=1&por_pagina=2", headers=headers)
        assert resp_all.status_code == 200
        lista = resp_all.json()
        assert lista["total"] == 3
        assert lista["total_paginas"] == 2
        assert len(lista["items"]) == 2

        resp_q = client.get("/documentos?q=4821", headers=headers)
        assert resp_q.json()["total"] == 1
        assert resp_q.json()["items"][0]["folio"] == "4821"
        assert resp_q.json()["items"][0]["fuente"] == "ia"

        resp_estado = client.get("/documentos?estado=error", headers=headers)
        assert resp_estado.json()["total"] == 1

        resp_fecha = client.get(
            "/documentos?fecha_desde=2026-12-01&fecha_hasta=2026-12-31&estado=validado",
            headers=headers,
        )
        assert resp_fecha.json()["total"] >= 1

        # 5) Exportar CSV solo validados
        resp_csv = client.get("/documentos/exportar.csv", headers=headers)
        assert resp_csv.status_code == 200
        assert "text/csv" in resp_csv.headers["content-type"]
        filas_csv = list(csv.DictReader(io.StringIO(resp_csv.text)))
        assert len(filas_csv) == 2  # excluye el documento en estado error
        assert {f["fuente"] for f in filas_csv} == {"ia", "xml"}

        # Filtro en exportar.csv
        resp_csv_q = client.get("/documentos/exportar.csv?q=4821", headers=headers)
        filas_q = list(csv.DictReader(io.StringIO(resp_csv_q.text)))
        assert len(filas_q) == 1
        assert filas_q[0]["folio"] == "4821"

        # 6) GET /metricas
        resp_met = client.get("/metricas", headers=headers)
        assert resp_met.status_code == 200
        met = resp_met.json()
        assert met["total_documentos"] == 3
        assert met["documentos_validados"] == 2
        assert met["linea_base_min"] == 4.5
        assert met["meta_min"] == 1.5
        assert met["tiempo_medio_min"] is not None
        assert met["tiempo_medio_min"] <= 1.5
        assert met["cumple_meta"] is True
        assert met["horas_ahorradas_estimadas"] > 0
        assert len(met["tiempo_por_semana"]) == 1
        assert met["por_estado"]["validado"] == 2
        assert met["por_estado"]["error"] == 1
        assert met["por_fuente"] == {"ia": 2, "xml": 1}
        assert met["por_origen"] == {"foto": 1, "pdf": 1, "xml": 1}

        por_campo = {c["campo"]: c for c in met["correcciones_por_campo_critico"]}
        assert por_campo["total"]["corregidos"] == 1
        assert por_campo["total"]["total"] == 2
        assert por_campo["total"]["porcentaje_corregidos"] == 50.0
        assert por_campo["rut_emisor"]["corregidos"] == 0
        assert por_campo["rut_emisor"]["exactitud_ia_porcentaje"] == 100.0

        assert met["costos"]["usd_clp"] == 950.0
        assert met["costos"]["documentos_con_costo"] == 2  # doc1 (0.0003) + xml (0.0)
        assert met["costos"]["costo_total_usd"] == 0.0003
        assert met["costos"]["costo_total_clp"] == 0.28 or met["costos"]["costo_total_clp"] == 0.29
