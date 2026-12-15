import csv
import json
from pathlib import Path
import sys

from PIL import Image
import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import Settings
from app.ia.extractor import (
    VERSION_PROMPT,
    ErrorExtraccionIA,
    ErrorTimeoutIA,
    es_error_reintentable,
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
from eval.evaluar import (
    es_error_429,
    evaluar_conjunto,
    extraer_con_reintentos,
)


def _resultado_fake(
    rut_emisor: str = "76123456-0",
    folio: str = "1001",
    fecha: str = "2026-05-10",
    neto: int = 100000,
    iva: int = 19000,
    total: int = 119000,
    conf_total: int = 95,
    latencia_ms: int = 500,
    tokens_in: int = 300,
    tokens_out: int = 150,
) -> ResultadoExtraccionIA:
    return ResultadoExtraccionIA(
        datos=ExtraccionDocumento(
            tipo_documento=CampoTipoDocumento(valor=TipoDocumento.FACTURA, confianza=98),
            rut_emisor=CampoTexto(valor=rut_emisor, confianza=96),
            razon_social_emisor=CampoTexto(valor="Proveedor Biobio SpA", confianza=95),
            folio=CampoTexto(valor=folio, confianza=97),
            fecha_emision=CampoTexto(valor=fecha, confianza=95),
            rut_receptor=CampoTexto(valor="77412890-5", confianza=94),
            items=[ItemExtraido(descripcion="Cemento", cantidad=10, monto=neto)],
            neto=CampoEntero(valor=neto, confianza=95),
            iva=CampoEntero(valor=iva, confianza=95),
            total=CampoEntero(valor=total, confianza=conf_total),
        ),
        metadatos=MetadatosExtraccion(
            modelo_ia="modelo-test",
            version_prompt=VERSION_PROMPT,
            latencia_ms=latencia_ms,
            tokens_entrada=tokens_in,
            tokens_salida=tokens_out,
        ),
    )


class TestReintentosErroresTransitorios:
    def test_detecta_errores_reintentables(self) -> None:
        assert es_error_429(ErrorExtraccionIA("429 RESOURCE_EXHAUSTED")) is True
        assert es_error_reintentable(ErrorTimeoutIA("Tiempo de espera agotado")) is True
        assert es_error_reintentable(ErrorExtraccionIA("429 RESOURCE_EXHAUSTED")) is True
        assert es_error_reintentable(ErrorExtraccionIA("500 Internal Server Error")) is True
        assert es_error_reintentable(ErrorExtraccionIA("503 Service Unavailable")) is True
        assert es_error_reintentable(ErrorExtraccionIA("400 Invalid Argument")) is False

    def test_reintenta_timeout_con_espera_creciente_y_recupera_en_tercer_intento(self) -> None:
        intentos = {"n": 0}
        pausas: list[float] = []

        def _extractor_timeout(**kwargs):
            intentos["n"] += 1
            if intentos["n"] <= 2:
                raise ErrorTimeoutIA("Tiempo de espera agotado (30 s)")
            return _resultado_fake()

        settings = Settings(gemini_api_key="clave-test", gemini_model="modelo-test")
        res = extraer_con_reintentos(
            imagen_bytes=b"\x89PNG\r\n\x1a\n123",
            mime_type="image/png",
            modelo="modelo-test",
            settings=settings,
            max_intentos=3,
            espera_base_reintento=2.0,
            extractor_fn=_extractor_timeout,
            sleep_fn=pausas.append,
        )

        assert res.datos.folio.valor == "1001"
        assert intentos["n"] == 3
        assert pausas == [2.0, 4.0]  # espera creciente

    @pytest.mark.parametrize(
        "mensaje_error",
        [
            "500 Internal Server Error",
            "503 Service Unavailable",
            "429 RESOURCE_EXHAUSTED",
        ],
    )
    def test_reintenta_500_503_y_429_y_recupera(self, mensaje_error: str) -> None:
        intentos = {"n": 0}
        pausas: list[float] = []

        def _extractor_inestable(**kwargs):
            intentos["n"] += 1
            if intentos["n"] == 1:
                raise ErrorExtraccionIA(mensaje_error)
            return _resultado_fake()

        settings = Settings(gemini_api_key="clave-test", gemini_model="modelo-test")
        res = extraer_con_reintentos(
            imagen_bytes=b"\x89PNG\r\n\x1a\n123",
            mime_type="image/png",
            modelo="modelo-test",
            settings=settings,
            max_intentos=3,
            espera_base_reintento=3.0,
            extractor_fn=_extractor_inestable,
            sleep_fn=pausas.append,
        )

        assert res.datos.folio.valor == "1001"
        assert intentos["n"] == 2
        assert pausas == [3.0]

    def test_falla_tras_agotar_tres_intentos_en_timeout(self) -> None:
        intentos = {"n": 0}
        pausas: list[float] = []

        def _siempre_timeout(**kwargs):
            intentos["n"] += 1
            raise ErrorTimeoutIA("Tiempo de espera agotado (30 s)")

        settings = Settings(gemini_api_key="clave-test", gemini_model="modelo-test")
        with pytest.raises(ErrorTimeoutIA):
            extraer_con_reintentos(
                imagen_bytes=b"\x89PNG\r\n\x1a\n123",
                mime_type="image/png",
                modelo="modelo-test",
                settings=settings,
                max_intentos=3,
                espera_base_reintento=1.5,
                extractor_fn=_siempre_timeout,
                sleep_fn=pausas.append,
            )

        assert intentos["n"] == 3  # maximo 3 intentos totales
        assert pausas == [1.5, 3.0]


class TestEvaluacionCompleta:
    def _crear_dir_prueba(self, dir_prueba: Path, docs: list[dict]) -> None:
        dir_prueba.mkdir(parents=True, exist_ok=True)
        for doc in docs:
            img = Image.new("RGB", (200, 200), (255, 255, 255))
            img.save(dir_prueba / doc["archivo"], format="JPEG")
        clave = {
            "semilla": 1,
            "conjunto": "prueba",
            "total_documentos": len(docs),
            "documentos": docs,
        }
        (dir_prueba / "clave.json").write_text(json.dumps(clave), encoding="utf-8")

    def test_evalua_docs_calcula_metricas_y_guarda_csv_y_md(self, tmp_path: Path) -> None:
        dir_prueba = tmp_path / "prueba"
        dir_salida = tmp_path / "resultados"
        self._crear_dir_prueba(
            dir_prueba,
            [
                {
                    "archivo": "doc_001.jpg",
                    "formato": "jpg",
                    "plantilla": "clasica_sii",
                    "rut_emisor": "76123456-0",
                    "folio": "1001",
                    "fecha_emision": "2026-05-10",
                    "neto": 100000,
                    "iva": 19000,
                    "total": 119000,
                },
                {
                    "archivo": "doc_002.jpg",
                    "formato": "jpg",
                    "plantilla": "moderna_corporativa",
                    "rut_emisor": "76123456-0",
                    "folio": "2002",
                    "fecha_emision": "2026-06-15",
                    "neto": 200000,
                    "iva": 38000,
                    "total": 238000,
                },
            ],
        )

        respuestas = [
            _resultado_fake(
                rut_emisor="76.123.456-0",
                folio="N° 1001",
                fecha="10/05/2026",
                neto=100000,
                iva=19000,
                total=119000,
                conf_total=95,
                latencia_ms=400,
                tokens_in=300,
                tokens_out=100,
            ),
            _resultado_fake(
                rut_emisor="76123456-0",
                folio="2002",
                fecha="2026-06-15",
                neto=200000,
                iva=38000,
                total=230000,
                conf_total=60,
                latencia_ms=600,
                tokens_in=500,
                tokens_out=200,
            ),
        ]
        llamadas = {"i": 0}
        pausas: list[float] = []

        def _fake_extractor(**kwargs):
            r = respuestas[llamadas["i"]]
            llamadas["i"] += 1
            return r

        settings = Settings(gemini_api_key="clave-test", gemini_model="modelo-test")
        metricas, ruta_csv, ruta_md = evaluar_conjunto(
            dir_prueba=dir_prueba,
            dir_salida=dir_salida,
            modelo="gemini-test",
            pausa=2.0,
            settings=settings,
            extractor_fn=_fake_extractor,
            sleep_fn=pausas.append,
            fecha_str="2026-12-15",
        )

        assert ruta_csv.name == "gemini-test_2026-12-15.csv"
        assert ruta_md.name == "gemini-test_2026-12-15.md"
        assert ruta_csv.exists()
        assert ruta_md.exists()
        assert pausas == [2.0]

        assert metricas["exactitud_global"]["correctos"] == 11
        assert metricas["exactitud_global"]["total"] == 12
        assert metricas["documentos_todos_correctos"]["correctos"] == 1
        assert metricas["documentos_todos_correctos"]["porcentaje"] == 50.0
        assert metricas["latencia_media_ms"] == 500.0
        assert metricas["tokens_entrada_medios"] == 400.0
        assert metricas["tokens_salida_medios"] == 150.0
        assert metricas["exactitud_confianza_alta"]["correctos"] == 11
        assert metricas["exactitud_confianza_alta"]["porcentaje"] == 100.0
        assert metricas["exactitud_confianza_baja"]["correctos"] == 0
        assert metricas["exactitud_confianza_baja"]["porcentaje"] == 0.0

        with ruta_csv.open("r", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        assert len(filas) == 2
        assert filas[0]["todos_correctos"] == "True"
        assert filas[1]["todos_correctos"] == "False"

        md = ruta_md.read_text(encoding="utf-8")
        assert "Exactitud global" in md
        assert "Confianza >= 80" in md
        assert "Confianza < 80" in md

    def test_timeout_en_un_documento_guarda_incremental_registra_error_y_continua(
        self,
        tmp_path: Path,
    ) -> None:
        dir_prueba = tmp_path / "prueba"
        dir_salida = tmp_path / "resultados"
        self._crear_dir_prueba(
            dir_prueba,
            [
                {
                    "archivo": "doc_001.jpg",
                    "formato": "jpg",
                    "plantilla": "clasica_sii",
                    "rut_emisor": "76123456-0",
                    "folio": "1001",
                    "fecha_emision": "2026-05-10",
                    "neto": 100000,
                    "iva": 19000,
                    "total": 119000,
                },
                {
                    "archivo": "doc_002.jpg",
                    "formato": "jpg",
                    "plantilla": "moderna_corporativa",
                    "rut_emisor": "76123456-0",
                    "folio": "2002",
                    "fecha_emision": "2026-06-15",
                    "neto": 200000,
                    "iva": 38000,
                    "total": 238000,
                },
                {
                    "archivo": "doc_003.jpg",
                    "formato": "jpg",
                    "plantilla": "compacta_bodega",
                    "rut_emisor": "76123456-0",
                    "folio": "3003",
                    "fecha_emision": "2026-07-20",
                    "neto": 300000,
                    "iva": 57000,
                    "total": 357000,
                },
            ],
        )

        ruta_csv_esperada = dir_salida / "gemini-test_2026-12-15.csv"
        filas_vistas_en_doc2: list[int] = []
        estado = {"llamada": 0}

        def _fake_extractor(**kwargs):
            estado["llamada"] += 1
            if estado["llamada"] == 1:
                return _resultado_fake(folio="1001")
            if estado["llamada"] in (2, 3, 4):
                # Al iniciar el doc 2, el doc 1 ya debe estar guardado en el CSV incremental
                with ruta_csv_esperada.open("r", encoding="utf-8") as f:
                    filas_vistas_en_doc2.append(len(list(csv.DictReader(f))))
                raise ErrorTimeoutIA("Tiempo de espera agotado (30 s) al consultar gemini-test.")
            return _resultado_fake(
                folio="3003",
                fecha="2026-07-20",
                neto=300000,
                iva=57000,
                total=357000,
            )

        settings = Settings(
            gemini_api_key="clave-test",
            gemini_model="gemini-test",
            gemini_timeout_s=30.0,
        )
        metricas, ruta_csv, ruta_md = evaluar_conjunto(
            dir_prueba=dir_prueba,
            dir_salida=dir_salida,
            modelo="gemini-test",
            pausa=0.0,
            max_intentos=3,
            espera_base_reintento=0.1,
            settings=settings,
            extractor_fn=_fake_extractor,
            sleep_fn=lambda _: None,
            fecha_str="2026-12-15",
        )

        # Se verifico guardado incremental antes de que terminara doc_002
        assert filas_vistas_en_doc2 == [1, 1, 1]

        # La evaluacion no se aborto: proceso los 3 docs, 2 ok y 1 error
        assert metricas["total_documentos"] == 3
        assert metricas["documentos_ok"] == 2
        assert metricas["documentos_error"] == 1
        assert metricas["documentos_todos_correctos"]["correctos"] == 2

        with ruta_csv.open("r", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        assert len(filas) == 3
        assert filas[0]["estado"] == "ok"
        assert filas[1]["estado"] == "error"
        assert "Tiempo de espera agotado" in filas[1]["error"]
        assert filas[2]["estado"] == "ok"
        assert filas[2]["todos_correctos"] == "True"

        md = ruta_md.read_text(encoding="utf-8")
        assert "Documentos fallidos (error/timeout) | 1/3" in md
        assert "doc_002.jpg" in md
