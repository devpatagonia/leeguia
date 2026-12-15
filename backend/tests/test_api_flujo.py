import csv
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pymupdf
import pytest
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


class TestDuplicadosNuevaFotoYDemo:
    def test_detecta_duplicado_ia_y_xml_impide_doble_validacion_y_permite_descartar_o_mantener(
        self,
        db_session: Session,
        monkeypatch,
    ) -> None:
        client = TestClient(app)
        headers, _ = _autenticar_ana(client, db_session)

        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="9001", total=1485120),
        )

        # Original IA
        r1 = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("guia_orig.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert r1.status_code == 201
        orig = r1.json()
        assert orig["duplicado_de"] is None
        assert orig["estado"] == "listo"

        # Validar el original
        rv1 = client.put(f"/documentos/{orig['id']}/validar", headers=headers)
        assert rv1.status_code == 200
        assert rv1.json()["estado"] == "validado"

        # Intentar validar por segunda vez sin confirmacion explicita -> 409
        rv1_dup = client.put(f"/documentos/{orig['id']}/validar", headers=headers)
        assert rv1_dup.status_code == 409

        # Subir duplicado IA con mismo rut_emisor, tipo_documento y folio
        r2 = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("guia_dup.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert r2.status_code == 201
        dup1 = r2.json()
        assert dup1["duplicado_de"] == orig["id"]
        assert dup1["duplicado_info"]["id"] == orig["id"]
        assert dup1["duplicado_info"]["folio"] == "9001"
        assert dup1["estado"] == "por_revisar"

        # No permite validar el duplicado sin confirmacion explicita -> 409
        assert client.put(f"/documentos/{dup1['id']}/validar", headers=headers).status_code == 409

        # Descartar el duplicado -> estado descartado
        r_desc = client.put(f"/documentos/{dup1['id']}/descartar", headers=headers)
        assert r_desc.status_code == 200
        assert r_desc.json()["estado"] == "descartado"

        # Subir otro duplicado y elegir mantener -> limpia duplicado_de y permite validar
        r3 = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("guia_dup2.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        dup2 = r3.json()
        assert dup2["duplicado_de"] == orig["id"]

        r_mant = client.put(f"/documentos/{dup2['id']}/mantener", headers=headers)
        assert r_mant.status_code == 200
        assert r_mant.json()["duplicado_de"] is None
        assert r_mant.json()["estado"] == "listo"

        # Tambien detecta duplicado al importar XML dos veces
        xml_bytes = (DATA_XML_DIR / "dte_001.xml").read_bytes()
        rx1 = client.post(
            "/documentos/xml",
            headers=headers,
            files={"archivo": ("dte_001.xml", xml_bytes, "application/xml")},
        )
        assert rx1.status_code == 201
        assert rx1.json()["duplicado_de"] is None

        rx2 = client.post(
            "/documentos/xml",
            headers=headers,
            files={"archivo": ("dte_001.xml", xml_bytes, "application/xml")},
        )
        assert rx2.status_code == 201
        assert rx2.json()["duplicado_de"] == rx1.json()["id"]
        assert rx2.json()["estado"] == "por_revisar"

        # Confirmar duplicado explicitamente con confirmar_duplicado=true si funciona
        rx2_val = client.put(
            f"/documentos/{rx2.json()['id']}/validar",
            headers=headers,
            json={"confirmar_duplicado": True},
        )
        assert rx2_val.status_code == 200
        assert rx2_val.json()["estado"] == "validado"

    def test_pedir_nueva_foto_y_filtro_cola_pendientes(
        self,
        db_session: Session,
        monkeypatch,
    ) -> None:
        client = TestClient(app)
        headers, _ = _autenticar_ana(client, db_session)

        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="7701", total=1465120, conf_total=60),
        )
        r_doc = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("borrosa.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        doc_id = r_doc.json()["id"]
        assert r_doc.json()["estado"] == "por_revisar"

        # Solicitar nueva foto a bodega
        r_nf = client.put(
            f"/documentos/{doc_id}/pedir-nueva-foto",
            headers=headers,
            json={"motivo": "Total borroso en la esquina inferior"},
        )
        assert r_nf.status_code == 200
        assert r_nf.json()["estado"] == "requiere_nueva_foto"
        assert "borroso" in r_nf.json()["mensaje_error"]

        # La cola de pendientes (por_revisar,listo) no incluye requiere_nueva_foto ni validado
        r_pend = client.get("/documentos?estado=por_revisar,listo", headers=headers)
        assert r_pend.status_code == 200
        assert r_pend.json()["total"] == 0

        # Pero si aparece en historial filtrando por requiere_nueva_foto
        r_hist = client.get("/documentos?estado=requiere_nueva_foto", headers=headers)
        assert r_hist.status_code == 200
        assert r_hist.json()["total"] == 1

    def test_rechazar_documento_por_error_del_proveedor(
        self,
        db_session: Session,
        monkeypatch,
    ) -> None:
        client = TestClient(app)
        headers, _ = _autenticar_ana(client, db_session)

        # Alta confianza en total pero total inconsistente (error del proveedor)
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="8801", total=1465120, conf_total=96),
        )
        r_doc = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("error_proveedor.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert r_doc.status_code == 201
        doc_id = r_doc.json()["id"]
        assert r_doc.json()["estado"] == "por_revisar"

        r_rej = client.put(
            f"/documentos/{doc_id}/rechazar",
            headers=headers,
            json={"motivo": "Total impreso no cuadra con neto mas IVA (error del proveedor)."},
        )
        assert r_rej.status_code == 200
        assert r_rej.json()["estado"] == "rechazado"
        assert "proveedor" in r_rej.json()["mensaje_error"]

        # Un documento rechazado no se puede validar ni aparece en pendientes por revisar
        r_val = client.put(f"/documentos/{doc_id}/validar", headers=headers)
        assert r_val.status_code == 400

        r_pend = client.get("/documentos?estado=por_revisar,listo", headers=headers)
        assert r_pend.status_code == 200
        assert r_pend.json()["total"] == 0

        r_hist = client.get("/documentos?estado=rechazado", headers=headers)
        assert r_hist.status_code == 200
        assert r_hist.json()["total"] == 1
        assert r_hist.json()["items"][0]["id"] == doc_id

    def test_motivo_correccion_tiempo_atencion_exactitud_ia_y_errores_proveedor(
        self,
        db_session: Session,
        monkeypatch,
    ) -> None:
        from datetime import datetime, timedelta, timezone

        client = TestClient(app)
        headers, _ = _autenticar_ana(client, db_session)

        # 1) Doc con error del documento (total errado con alta confianza -> motivo por defecto error_documento)
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="9101", total=1465120, conf_total=95),
        )
        r1 = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("err_total.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert r1.status_code == 201
        id1 = r1.json()["id"]

        # Abrir en P3 dos veces: abierto_en debe fijarse solo la primera vez
        r1_abrir_1 = client.post(f"/documentos/{id1}/abrir", headers=headers)
        assert r1_abrir_1.status_code == 200
        abierto_1 = r1_abrir_1.json()["abierto_en"]
        assert abierto_1 is not None

        r1_abrir_2 = client.post(f"/documentos/{id1}/abrir", headers=headers)
        assert r1_abrir_2.status_code == 200
        assert r1_abrir_2.json()["abierto_en"] == abierto_1

        # Corregir total sin enviar motivo -> por defecto error_documento
        r1_corr = client.put(
            f"/documentos/{id1}/campos/total",
            headers=headers,
            json={"valor": 1485120},
        )
        assert r1_corr.status_code == 200
        assert r1_corr.json()["correcciones"][-1]["motivo"] == "error_documento"

        r1_val = client.put(f"/documentos/{id1}/validar", headers=headers)
        assert r1_val.status_code == 200

        # Ajustar timestamps para comprobar tiempo de atencion (1 min) distinto de tiempo subida (4 min)
        doc1 = db_session.get(Documento, id1)
        assert doc1 is not None
        ahora = datetime.now(timezone.utc)
        doc1.subido_en = ahora - timedelta(minutes=4)
        doc1.abierto_en = ahora - timedelta(minutes=1)
        doc1.validado_en = ahora
        db_session.commit()

        # 2) Doc con error de lectura IA (baja confianza, motivo lectura_ia explicito)
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="9102", total=1465120, conf_total=62),
        )
        r2 = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("err_ia.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        id2 = r2.json()["id"]
        client.post(f"/documentos/{id2}/abrir", headers=headers)
        r2_corr = client.put(
            f"/documentos/{id2}/campos/total",
            headers=headers,
            json={"valor": 1485120, "motivo": "lectura_ia"},
        )
        assert r2_corr.status_code == 200
        assert r2_corr.json()["correcciones"][-1]["motivo"] == "lectura_ia"
        assert client.put(f"/documentos/{id2}/validar", headers=headers).status_code == 200

        doc2 = db_session.get(Documento, id2)
        assert doc2 is not None
        doc2.subido_en = ahora - timedelta(minutes=6)
        doc2.abierto_en = ahora - timedelta(minutes=2)
        doc2.validado_en = ahora
        db_session.commit()

        # 3) Doc rechazado por IVA mal calculado (error del proveedor) -> excluido de exactitud IA, incluido en errores_proveedor
        res_iva_malo = _resultado_ia_simulado(folio="9103", total=1448000, conf_total=95)
        res_iva_malo.datos.iva.valor = 200000
        res_iva_malo.datos.iva.confianza = 96
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: res_iva_malo,
        )
        r3 = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("err_iva.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        id3 = r3.json()["id"]
        r3_rej = client.put(
            f"/documentos/{id3}/rechazar",
            headers=headers,
            json={"motivo": "IVA mal calculado por el proveedor"},
        )
        assert r3_rej.status_code == 200

        # Verificar GET /metricas
        r_met = client.get("/metricas", headers=headers)
        assert r_met.status_code == 200
        m = r_met.json()

        # Tiempo desde subida promedio: (4 + 6) / 2 = 5.0 min
        # Tiempo de atencion promedio: (1 + 2) / 2 = 1.5 min
        assert m["tiempo_medio_min"] == pytest.approx(5.0, abs=0.05)
        assert m["tiempo_atencion_medio_min"] == pytest.approx(1.5, abs=0.05)
        assert m["cumple_meta_atencion"] is True
        assert len(m["tiempo_atencion_por_semana"]) == 1

        # Exactitud IA de 'total': 2 validados (excluye el rechazado), solo 1 fue lectura_ia (excluye error_documento) -> 50 %
        mapa_campos = {c["campo"]: c for c in m["correcciones_por_campo_critico"]}
        assert mapa_campos["total"]["total"] == 2
        assert mapa_campos["total"]["corregidos"] == 1
        assert mapa_campos["total"]["errores_documento"] == 1
        assert mapa_campos["total"]["exactitud_ia_porcentaje"] == 50.0
        # IVA en los 2 validados no fue corregido -> 100 % (rechazado no afecta)
        assert mapa_campos["iva"]["exactitud_ia_porcentaje"] == 100.0

        # Errores de proveedor detectados: 1 total (corregido con error_documento) + 1 iva (rechazado) = 2
        ep = m["errores_proveedor"]
        assert ep["total_detectados"] == 2
        assert ep["por_regla"]["total"] == 1
        assert ep["por_regla"]["iva"] == 1
        assert ep["por_regla"]["rut"] == 0
        assert ep["documentos_rechazados"] == 1
        assert ep["documentos_corregidos"] == 1

    def test_duplicados_tres_opciones_bloqueo_doble_validacion_y_otros_campos_metricas(
        self,
        db_session: Session,
        monkeypatch,
    ) -> None:
        client = TestClient(app)
        headers, _ = _autenticar_ana(client, db_session)

        # 1) Subir y validar documento original (folio 5500)
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="5500", total=1485120, conf_total=96),
        )
        r_orig = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("orig.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert r_orig.status_code == 201
        id_orig = r_orig.json()["id"]
        assert client.put(f"/documentos/{id_orig}/validar", headers=headers).status_code == 200

        # 2) Subir duplicado (folio 5500) y elegir "Quedarme con este y descartar el original"
        r_rep = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("rep.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        assert r_rep.status_code == 201
        id_rep = r_rep.json()["id"]
        assert r_rep.json()["duplicado_de"] == id_orig

        r_reemplazar = client.put(f"/documentos/{id_rep}/reemplazar-original", headers=headers)
        assert r_reemplazar.status_code == 200
        assert r_reemplazar.json()["duplicado_de"] is None

        # El original debe quedar descartado y el nuevo se puede validar sin dejar 2 validados
        r_orig_post = client.get(f"/documentos/{id_orig}", headers=headers)
        assert r_orig_post.json()["estado"] == "descartado"
        assert client.put(f"/documentos/{id_rep}/validar", headers=headers).status_code == 200

        # 3) Subir otro con folio distinto (5501), corregirlo a 5500 (colision con el validado)
        monkeypatch.setattr(
            router_documentos,
            "ejecutar_extraccion_ia",
            lambda **kwargs: _resultado_ia_simulado(folio="5501", total=1485120, conf_total=96),
        )
        r_col = client.post(
            "/documentos",
            headers=headers,
            files={"archivo": ("colision.jpg", _imagen_jpeg_bytes(), "image/jpeg")},
        )
        id_col = r_col.json()["id"]
        assert r_col.json()["duplicado_de"] is None

        # Corregir folio a 5500 activa el aviso de duplicado y bloquea validacion con 409
        r_corr_folio = client.put(
            f"/documentos/{id_col}/campos/folio",
            headers=headers,
            json={"valor": "5500", "motivo": "lectura_ia"},
        )
        assert r_corr_folio.status_code == 200
        assert r_corr_folio.json()["duplicado_de"] == id_rep

        r_val_bloqueado = client.put(f"/documentos/{id_col}/validar", headers=headers)
        assert r_val_bloqueado.status_code == 409

        # Solo eligiendo la tercera opcion ("Son documentos distintos" -> /mantener) se permite validar ambos
        r_distintos = client.put(f"/documentos/{id_col}/mantener", headers=headers)
        assert r_distintos.status_code == 200
        assert r_distintos.json()["duplicado_permitido"] is True
        assert r_distintos.json()["duplicado_de"] is None

        # Corregir campo no critico (razon_social_emisor) con lectura_ia antes de validar
        r_corr_rs = client.put(
            f"/documentos/{id_col}/campos/razon_social_emisor",
            headers=headers,
            json={"valor": "Aridos y Maderas Quilleco SpA", "motivo": "lectura_ia"},
        )
        assert r_corr_rs.status_code == 200

        r_val_ok = client.put(f"/documentos/{id_col}/validar", headers=headers)
        assert r_val_ok.status_code == 200
        assert r_val_ok.json()["estado"] == "validado"

        # Verificar fila "otros_campos_ia" en GET /metricas:
        # 2 documentos validados (id_rep e id_col) * 2 campos no criticos = 4 campos no criticos, 1 corregido -> 75 %
        r_met = client.get("/metricas", headers=headers)
        assert r_met.status_code == 200
        otros = r_met.json()["otros_campos_ia"]
        assert otros["campo"] == "otros_campos"
        assert otros["total"] == 4
        assert otros["corregidos"] == 1
        assert otros["exactitud_ia_porcentaje"] == 75.0

    def test_documentos_demo_activan_las_reglas_y_valores_sugeridos_esperados(self) -> None:
        import json
        from app.reglas import evaluar_documento

        dir_demo = Path(__file__).resolve().parents[2] / "data" / "demo"
        clave = json.loads((dir_demo / "clave.json").read_text(encoding="utf-8"))
        assert len(clave["documentos"]) == 3

        for doc in clave["documentos"]:
            assert (dir_demo / doc["archivo"]).exists()
            extraccion = ExtraccionDocumento(
                tipo_documento=CampoTipoDocumento(
                    valor=TipoDocumento(doc["tipo_documento"]), confianza=98
                ),
                rut_emisor=CampoTexto(valor=doc["rut_emisor"], confianza=96),
                razon_social_emisor=CampoTexto(valor=doc["razon_social_emisor"], confianza=96),
                folio=CampoTexto(valor=doc["folio"], confianza=98),
                fecha_emision=CampoTexto(valor=doc["fecha_emision"], confianza=97),
                rut_receptor=CampoTexto(valor=doc["rut_receptor"], confianza=95),
                items=[ItemExtraido(**it) for it in doc["items"]],
                neto=CampoEntero(valor=doc["neto"], confianza=96),
                iva=CampoEntero(valor=doc["iva"], confianza=96),
                total=CampoEntero(valor=doc["total"], confianza=95),
            )
            resumen = evaluar_documento(extraccion)
            esperado = doc["error_intencional"]
            assert resumen.valida is False
            assert resumen.estado_sugerido == "por_revisar"
            assert len(resumen.errores) == 1
            assert resumen.errores[0].regla == esperado["regla_esperada"]
            assert resumen.errores[0].campo == esperado["campo_afectado"]
            assert resumen.errores[0].valor_sugerido == esperado["valor_sugerido_esperado"]

