"""Reinicia los datos de demostracion (documentos, campos, items, correcciones y uploads/).

Deja intacta la tabla usuarios. Exige --confirmar y nunca toca leeguia_test ni otra base
distinta de DATABASE_URL.

Uso desde la raiz del repositorio:
    python backend/reiniciar_demo.py --confirmar
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session

# Asegurar que backend/ este en sys.path al ejecutar desde la raiz
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings  # noqa: E402
from app.models import Campo, Correccion, Documento, Item, Usuario  # noqa: E402


class ErrorReinicioDemo(RuntimeError):
    """Error controlado cuando no se cumplen las condiciones de seguridad del reinicio."""


def validar_base_objetivo(database_url: str) -> str:
    """Valida que DATABASE_URL este configurada y no apunte a leeguia_test."""
    if not database_url or not database_url.strip():
        raise ErrorReinicioDemo("DATABASE_URL no esta definida.")

    url = make_url(database_url)
    nombre_bd = (url.database or "").strip()
    if not nombre_bd:
        raise ErrorReinicioDemo("DATABASE_URL no indica una base de datos valida.")

    if nombre_bd.lower() == "leeguia_test" or "leeguia_test" in database_url.lower():
        raise ErrorReinicioDemo(
            "Operacion bloqueada: reiniciar_demo.py nunca puede ejecutarse contra leeguia_test."
        )

    return nombre_bd


def reiniciar_demo(
    confirmar: bool,
    settings: Settings | None = None,
) -> dict[str, int | str]:
    """Vacia documentos, campos, items, correcciones y archivos de uploads/ manteniendo usuarios."""
    if not confirmar:
        raise ErrorReinicioDemo(
            "Debes pasar --confirmar para vaciar documentos, campos, items, correcciones y uploads/."
        )

    cfg = settings or get_settings()
    nombre_bd = validar_base_objetivo(cfg.database_url)

    engine = create_engine(cfg.database_url, pool_pre_ping=True)
    try:
        with Session(engine) as db:
            n_correcciones = int(db.scalar(select(func.count(Correccion.id))) or 0)
            n_items = int(db.scalar(select(func.count(Item.id))) or 0)
            n_campos = int(db.scalar(select(func.count(Campo.id))) or 0)
            n_documentos = int(db.scalar(select(func.count(Documento.id))) or 0)

            dialecto = engine.dialect.name
            if dialecto == "postgresql":
                db.execute(
                    text(
                        "TRUNCATE TABLE correcciones, items, campos, documentos "
                        "RESTART IDENTITY CASCADE"
                    )
                )
            else:
                db.execute(delete(Correccion))
                db.execute(delete(Item))
                db.execute(delete(Campo))
                db.execute(delete(Documento))

            db.commit()
            n_usuarios = int(db.scalar(select(func.count(Usuario.id))) or 0)
    finally:
        engine.dispose()

    archivos_borrados = 0
    carpeta_uploads = cfg.upload_path
    if carpeta_uploads.exists() and carpeta_uploads.is_dir():
        for ruta in carpeta_uploads.iterdir():
            if ruta.is_file() and ruta.name != ".gitkeep":
                ruta.unlink()
                archivos_borrados += 1

    return {
        "base_datos": nombre_bd,
        "documentos_eliminados": n_documentos,
        "campos_eliminados": n_campos,
        "items_eliminados": n_items,
        "correcciones_eliminadas": n_correcciones,
        "archivos_uploads_eliminados": archivos_borrados,
        "usuarios_intactos": n_usuarios,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Vacia documentos, campos, items, correcciones y archivos de uploads/ "
            "en la base definida por DATABASE_URL, dejando intacta la tabla usuarios."
        )
    )
    parser.add_argument(
        "--confirmar",
        action="store_true",
        help="Requerido para confirmar el borrado de los datos de demostracion.",
    )
    args = parser.parse_args(argv)

    try:
        resumen = reiniciar_demo(confirmar=args.confirmar)
    except ErrorReinicioDemo as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Reinicio completado en base '{resumen['base_datos']}': "
        f"{resumen['documentos_eliminados']} documentos, "
        f"{resumen['campos_eliminados']} campos, "
        f"{resumen['items_eliminados']} items, "
        f"{resumen['correcciones_eliminadas']} correcciones y "
        f"{resumen['archivos_uploads_eliminados']} archivos de uploads/ eliminados. "
        f"Tabla usuarios intacta ({resumen['usuarios_intactos']} registros)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
