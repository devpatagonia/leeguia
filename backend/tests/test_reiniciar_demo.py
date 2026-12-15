from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

import reiniciar_demo
from app.config import Settings
from app.db import Base
from app.models import Campo, Correccion, Documento, Item, Usuario


class TestReiniciarDemo:
    def test_falla_sin_confirmar(self, tmp_path: Path) -> None:
        cfg = Settings(
            _env_file=None,
            database_url=f"sqlite:///{(tmp_path / 'demo.db').as_posix()}",
            upload_dir=str(tmp_path / "uploads"),
        )
        with pytest.raises(reiniciar_demo.ErrorReinicioDemo, match="--confirmar"):
            reiniciar_demo.reiniciar_demo(confirmar=False, settings=cfg)

        # CLI sin --confirmar devuelve codigo 1
        assert reiniciar_demo.main([]) == 1

    def test_bloquea_base_leeguia_test(self, tmp_path: Path) -> None:
        cfg = Settings(
            _env_file=None,
            database_url="postgresql+psycopg://leeguia:leeguia_dev@localhost:5433/leeguia_test",
            upload_dir=str(tmp_path / "uploads"),
        )
        with pytest.raises(reiniciar_demo.ErrorReinicioDemo, match="leeguia_test"):
            reiniciar_demo.reiniciar_demo(confirmar=True, settings=cfg)

    def test_vacia_tablas_documentales_y_uploads_manteniendo_usuarios(
        self,
        tmp_path: Path,
    ) -> None:
        db_file = tmp_path / "leeguia_demo_local.db"
        uploads_dir = tmp_path / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        (uploads_dir / ".gitkeep").write_text("", encoding="utf-8")
        (uploads_dir / "guia_01.jpg").write_bytes(b"jpg-bytes")
        (uploads_dir / "factura_02.pdf").write_bytes(b"pdf-bytes")

        db_url = f"sqlite:///{db_file.as_posix()}"
        engine = create_engine(db_url)
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            ana = Usuario(
                nombre="Ana Rios",
                email="ana.rios@comercialnandu.cl",
                password_hash="hash_demo",
                rol="administracion",
            )
            db.add(ana)
            db.flush()

            doc = Documento(
                usuario_id=ana.id,
                origen="foto",
                ruta_archivo="guia_01.jpg",
                estado="validado",
            )
            db.add(doc)
            db.flush()

            campo = Campo(
                documento_id=doc.id,
                nombre="total",
                valor_ia="1465120",
                confianza=95,
                valor_final="1485120",
                corregido=True,
            )
            db.add(campo)
            db.flush()

            db.add(Item(documento_id=doc.id, descripcion="Pino 2x4", cantidad=10, monto=1248000))
            db.add(
                Correccion(
                    campo_id=campo.id,
                    usuario_id=ana.id,
                    valor_anterior="1465120",
                    valor_nuevo="1485120",
                    motivo="error_documento",
                )
            )
            db.commit()
        engine.dispose()

        cfg = Settings(
            _env_file=None,
            database_url=db_url,
            upload_dir=str(uploads_dir),
        )
        resumen = reiniciar_demo.reiniciar_demo(confirmar=True, settings=cfg)

        assert resumen["documentos_eliminados"] == 1
        assert resumen["campos_eliminados"] == 1
        assert resumen["items_eliminados"] == 1
        assert resumen["correcciones_eliminadas"] == 1
        assert resumen["archivos_uploads_eliminados"] == 2
        assert resumen["usuarios_intactos"] == 1

        # Verificar estado final en la BD aislada y en uploads/
        engine2 = create_engine(db_url)
        with Session(engine2) as db:
            assert db.scalar(select(func.count(Documento.id))) == 0
            assert db.scalar(select(func.count(Campo.id))) == 0
            assert db.scalar(select(func.count(Item.id))) == 0
            assert db.scalar(select(func.count(Correccion.id))) == 0
            assert db.scalar(select(func.count(Usuario.id))) == 1
        engine2.dispose()

        archivos_restantes = [p.name for p in uploads_dir.iterdir()]
        assert archivos_restantes == [".gitkeep"]
