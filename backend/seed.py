"""Crea la usuaria demo Ana Rios (Comercial Nandu SpA) usando SEED_EMAIL y SEED_PASSWORD de .env."""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.auth import hashear_password  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Usuario  # noqa: E402

NOMBRE_DEMO = "Ana Rios"
ROL_DEMO = "administracion"


def crear_usuario_demo(
    db: Session,
    email: str,
    password: str,
    nombre: str = NOMBRE_DEMO,
    rol: str = ROL_DEMO,
) -> tuple[Usuario, bool]:
    """Crea o actualiza la usuaria demo en base de datos. Devuelve (usuario, fue_creado)."""
    email_norm = email.strip().lower()
    if not email_norm:
        raise ValueError("SEED_EMAIL no puede estar vacio.")
    if not password:
        raise ValueError("SEED_PASSWORD no puede estar vacio.")

    existente = db.scalar(
        select(Usuario).where(func.lower(Usuario.email) == email_norm)
    )
    if existente is not None:
        existente.nombre = nombre
        existente.rol = rol
        existente.password_hash = hashear_password(password)
        db.commit()
        db.refresh(existente)
        return existente, False

    usuario = Usuario(
        nombre=nombre,
        email=email_norm,
        password_hash=hashear_password(password),
        rol=rol,
        acepto_privacidad_en=None,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario, True


def ejecutar_seed(settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    email = cfg.seed_email.strip()
    password = cfg.seed_password.get_secret_value()
    if not email or not password:
        raise SystemExit(
            "Error: debes configurar SEED_EMAIL y SEED_PASSWORD en .env antes de ejecutar backend/seed.py."
        )

    db = SessionLocal()
    try:
        usuario, creado = crear_usuario_demo(db=db, email=email, password=password)
        accion = "creada" if creado else "actualizada"
        print(
            f"Usuaria demo {accion}: {usuario.nombre} ({usuario.email}), "
            f"rol={usuario.rol}, id={usuario.id}."
        )
    finally:
        db.close()


if __name__ == "__main__":
    ejecutar_seed()
