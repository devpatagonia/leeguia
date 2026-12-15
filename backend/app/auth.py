from datetime import datetime, timedelta, timezone
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import Usuario

ALGORITMO_JWT = "HS256"

_password_hasher = PasswordHasher()
_bearer_scheme = HTTPBearer(auto_error=False)


def hashear_password(password_plano: str) -> str:
    """Genera un hash seguro con Argon2id."""
    return _password_hasher.hash(password_plano)


def verificar_password(password_plano: str, password_hash: str) -> bool:
    """Verifica una contrasena contra su hash Argon2."""
    try:
        return _password_hasher.verify(password_hash, password_plano)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def _obtener_jwt_secret(settings: Settings) -> str:
    secreto = settings.jwt_secret.get_secret_value().strip()
    if not secreto:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La variable de entorno JWT_SECRET no esta configurada.",
        )
    return secreto


def crear_token_acceso(
    usuario: Usuario,
    settings: Settings | None = None,
) -> str:
    """Emite un token JWT firmado con HS256 para el usuario autenticado."""
    cfg = settings or get_settings()
    secreto = _obtener_jwt_secret(cfg)
    ahora = datetime.now(timezone.utc)
    expiracion = ahora + timedelta(minutes=cfg.jwt_exp_minutos)
    payload: dict[str, Any] = {
        "sub": str(usuario.id),
        "email": usuario.email,
        "rol": usuario.rol,
        "iat": int(ahora.timestamp()),
        "exp": int(expiracion.timestamp()),
    }
    return jwt.encode(payload, secreto, algorithm=ALGORITMO_JWT)


def decodificar_token(
    token: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Decodifica y valida la firma y vigencia de un JWT."""
    cfg = settings or get_settings()
    secreto = _obtener_jwt_secret(cfg)
    try:
        return jwt.decode(token, secreto, algorithms=[ALGORITMO_JWT])
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticacion invalido o expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def obtener_usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """Dependencia FastAPI que valida el Bearer token y devuelve el usuario actual."""
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Se requiere autenticacion con token Bearer.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decodificar_token(credenciales.credentials)
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token sin identificador de usuario valido.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    usuario = db.get(Usuario, int(sub))
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado para el token entregado.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return usuario
