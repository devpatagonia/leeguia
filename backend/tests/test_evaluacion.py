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
    modelo_ia: str = "modelo-test",
    uso_respaldo: bool = False,
) -> ResultadoExtraccionIA:
    return ResultadoExtraccionIA(
        datos=ExtraccionDocumento(
            tipo_documento=CampoTipoDocumento(valor=TipoDocumento.FACTURA, confianza=98),
            rut_emisor=CampoTexto(valor=rut_emisor, confianza=96),
            razon_social_emisor=CampoTexto(valor="Proveedor Biobio SpA", confianza=95),
            folio=CampoTexto(valor=folio, confianza=97),
            fecha_emision=CampoTexto(valor=fecha, confianza=95),
            rut_receptor=CampoTexto(valor="76854019-5", confianza=94),
            items=[ItemExtraido(descripcion="Cemento", cantidad=10, monto=neto)],
            neto=CampoEntero(valor=neto, confianza=95),
            iva=CampoEntero(valor=iva, confianza=95),
            total=CampoEntero(valor=total, confianza=conf_total),
        ),
        metadatos=MetadatosExtraccion(
            modelo_ia=modelo_ia,
            version_prompt=VERSION_PROMPT,
            latencia_ms=latencia_ms,
            tokens_entrada=tokens_in,
            tokens_salida=tokens_out,
            uso_respaldo=uso_respaldo,
        ),
    )


class TestReintentosYRespaldo:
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
        stats: dict = {}

        def _extractor_timeout(**kwargs):
            intentos["n"] += 1
            if intentos["n"] <= 2:
                raise ErrorTimeoutIA("Tiempo de espera agotado (30 s)")
            return _resultado_fake()

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-test",
            gemini_model="modelo-test",
            gemini_model_respaldo="",
        )
        res = extraer_con_reintentos(
            imagen_bytes=b"\x89PNG\r\n\x1a\n123",
            mime_type="image/png",
            modelo="modelo-test",
            settings=settings,
            max_intentos=3,
            espera_base_reintento=2.0,
            extractor_fn=_extractor_timeout,
            sleep_fn=pausas.append,
            estadisticas_out=stats,
        )

        assert res.datos.folio.valor == "1001"
        assert intentos["n"] == 3
        assert pausas == [2.0, 4.0]
        assert stats["necesito_reintento"] is True
        assert stats["reintentos_timeout"] == 2
        assert stats["uso_respaldo"] is False

    @pytest.mark.parametrize(
        ("mensaje_error", "clave_stat"),
        [
            ("500 Internal Server Error", "reintentos_500"),
            ("503 Service Unavailable", "reintentos_503"),
            ("429 RESOURCE_EXHAUSTED", "reintentos_429"),
        ],
    )
    def test_reintenta_500_503_y_429_y_registra_tipo(
        self,
        mensaje_error: str,
        clave_stat: str,
    ) -> None:
        intentos = {"n": 0}
        pausas: list[float] = []
        stats: dict = {}

        def _extractor_inestable(**kwargs):
            intentos["n"] += 1
            if intentos["n"] == 1:
                raise ErrorExtraccionIA(mensaje_error)
            return _resultado_fake()

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-test",
            gemini_model="modelo-test",
            gemini_model_respaldo="",
        )
        res = extraer_con_reintentos(
            imagen_bytes=b"\x89PNG\r\n\x1a\n123",
            mime_type="image/png",
            modelo="modelo-test",
            settings=settings,
            max_intentos=3,
            espera_base_reintento=3.0,
            extractor_fn=_extractor_inestable,
            sleep_fn=pausas.append,
            estadisticas_out=stats,
        )

        assert res.datos.folio.valor == "1001"
        assert intentos["n"] == 2
        assert pausas == [3.0]
        assert stats[clave_stat] == 1

    def test_falla_tras_agotar_tres_intentos_en_timeout_sin_respaldo(self) -> None:
        intentos = {"n": 0}
        pausas: list[float] = []

        def _siempre_timeout(**kwargs):
            intentos["n"] += 1
            raise ErrorTimeoutIA("Tiempo de espera agotado (30 s)")

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-test",
            gemini_model="modelo-test",
            gemini_model_respaldo="",
        )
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

        assert intentos["n"] == 3
        assert pausas == [1.5, 3.0]

    def test_intenta_una_vez_con_modelo_respaldo_tras_agotar_503(self) -> None:
        modelos_llamados: list[str] = []
        stats: dict = {}

        def _extractor_con_respaldo(**kwargs):
            modelo = kwargs["modelo_override"]
            modelos_llamados.append(modelo)
            if modelo == "modelo-principal":
                raise ErrorExtraccionIA("503 Service Unavailable")
            return _resultado_fake(modelo_ia=modelo)

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-test",
            gemini_model="modelo-principal",
            gemini_model_respaldo="modelo-respaldo",
        )
        res = extraer_con_reintentos(
            imagen_bytes=b"\x89PNG\r\n\x1a\n123",
            mime_type="image/png",
            modelo="modelo-principal",
            settings=settings,
            max_intentos=3,
            espera_base_reintento=0.1,
            extractor_fn=_extractor_con_respaldo,
            sleep_fn=lambda _: None,
            estadisticas_out=stats,
        )

        assert modelos_llamados == [
            "modelo-principal",
            "modelo-principal",
            "modelo-principal",
            "modelo-respaldo",
        ]
        assert res.metadatos.modelo_ia == "modelo-respaldo"
        assert res.metadatos.uso_respaldo is True
        assert stats["uso_respaldo"] is True
        assert stats["modelo_respondio"] == "modelo-respaldo"
        assert stats["reintentos_503"] == 2
        assert stats["intentos"] == 4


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

    def test_separa_disponibilidad_de_exactitud_calcula_p95_y_guarda_incremental(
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

        ruta_csv_esperada = dir_salida / "gemini-test_prueba_2026-12-15_1205.csv"
        filas_vistas_en_doc2: list[int] = []
        llamada = {"n": 0}

        def _fake_extractor(**kwargs):
            llamada["n"] += 1
            # Doc 1: OK a la primera (200 ms)
            if llamada["n"] == 1:
                return _resultado_fake(folio="1001", latencia_ms=200)
            # Doc 2: falla los 3 intentos por 503 (2 reintentos de 503)
            if llamada["n"] in (2, 3, 4):
                with ruta_csv_esperada.open("r", encoding="utf-8") as f:
                    filas_vistas_en_doc2.append(len(list(csv.DictReader(f))))
                raise ErrorExtraccionIA("503 Service Unavailable")
            # Doc 3: 1 timeout y luego OK (600 ms)
            if llamada["n"] == 5:
                raise ErrorTimeoutIA("Tiempo de espera agotado (30 s)")
            return _resultado_fake(
                folio="3003",
                fecha="2026-07-20",
                neto=300000,
                iva=57000,
                total=357000,
                latencia_ms=600,
            )

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-test",
            gemini_model="gemini-test",
            gemini_model_respaldo="",
            gemini_timeout_s=30.0,
        )
        metricas, ruta_csv, ruta_md = evaluar_conjunto(
            dir_prueba=dir_prueba,
            dir_salida=dir_salida,
            modelo="gemini-test",
            conjunto="prueba",
            pausa=0.0,
            max_intentos=3,
            espera_base_reintento=0.1,
            settings=settings,
            extractor_fn=_fake_extractor,
            sleep_fn=lambda _: None,
            fecha_str="2026-12-15_1205",
        )

        assert ruta_csv.name == "gemini-test_prueba_2026-12-15_1205.csv"
        assert ruta_md.name == "gemini-test_prueba_2026-12-15_1205.md"
        assert filas_vistas_en_doc2 == [1, 1, 1]

        # Disponibilidad: 2 de 3 respondieron (66.67 %)
        assert metricas["disponibilidad"]["respondieron"] == 2
        assert metricas["disponibilidad"]["total"] == 3
        assert metricas["disponibilidad"]["porcentaje"] == 66.67

        # Exactitud calculada SOLO sobre los 2 documentos que respondieron -> 100 %
        assert metricas["exactitud_global"]["correctos"] == 12
        assert metricas["exactitud_global"]["total"] == 12
        assert metricas["exactitud_global"]["porcentaje"] == 100.0
        assert metricas["documentos_todos_correctos"]["correctos"] == 2
        assert metricas["documentos_todos_correctos"]["total"] == 2
        assert metricas["documentos_todos_correctos"]["porcentaje"] == 100.0

        # Reintentos: doc 2 tuvo 2 reintentos (503) y doc 3 tuvo 1 reintento (timeout)
        assert metricas["documentos_con_reintento"]["cantidad"] == 2
        assert metricas["reintentos_por_tipo"]["503"] == 2
        assert metricas["reintentos_por_tipo"]["timeout"] == 1
        assert metricas["reintentos_por_tipo"]["429"] == 0
        assert metricas["reintentos_por_tipo"]["total"] == 3

        # Latencia: [200, 600] -> media=400, mediana=400, p95=580
        assert metricas["latencia_media_ms"] == 400.0
        assert metricas["latencia_mediana_ms"] == 400.0
        assert metricas["latencia_p95_ms"] == 580.0

        with ruta_csv.open("r", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        assert len(filas) == 3
        assert filas[1]["estado"] == "error"
        assert filas[1]["reintentos_503"] == "2"
        assert filas[2]["reintentos_timeout"] == "1"

        md = ruta_md.read_text(encoding="utf-8")
        assert "Disponibilidad" in md
        assert "Latencia mediana" in md
        assert "Latencia p95" in md
        assert "Total de reintentos por 503 | 2" in md

    def test_filtra_por_conjunto_dificil_y_lista_de_archivos(self, tmp_path: Path) -> None:
        dir_dificil = tmp_path / "dificil"
        dir_salida = tmp_path / "resultados"
        self._crear_dir_prueba(
            dir_dificil,
            [
                {
                    "archivo": "doc_051.jpg",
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
                    "archivo": "doc_052.jpg",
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

        settings = Settings(
            proveedor_ia="gemini",
            proveedor_ia_respaldo="",
            gemini_api_key="clave-test",
            gemini_model="gemini-test",
            gemini_model_respaldo="",
        )
        metricas, ruta_csv, ruta_md = evaluar_conjunto(
            dir_prueba=dir_dificil,
            dir_salida=dir_salida,
            modelo="gemini-test",
            conjunto="dificil",
            archivos=["doc_052.jpg"],
            pausa=0.0,
            settings=settings,
            extractor_fn=lambda **kwargs: _resultado_fake(
                folio="2002",
                fecha="2026-06-15",
                neto=200000,
                iva=38000,
                total=238000,
            ),
            sleep_fn=lambda _: None,
            fecha_str="2026-12-15_1210",
        )

        assert ruta_csv.name == "gemini-test_dificil_2026-12-15_1210.csv"
        assert ruta_md.name == "gemini-test_dificil_2026-12-15_1210.md"
        assert metricas["total_documentos"] == 1
        assert metricas["exactitud_global"]["porcentaje"] == 100.0

        with pytest.raises(ValueError):
            evaluar_conjunto(
                dir_prueba=dir_dificil,
                dir_salida=dir_salida,
                modelo="gemini-test",
                conjunto="dificil",
                archivos=["no_existe.jpg"],
                settings=settings,
            )
