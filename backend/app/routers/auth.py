from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import crear_token_acceso, obtener_usuario_actual, verificar_password
from app.db import get_db
from app.models import Usuario

router = APIRouter(prefix="/auth", tags=["Autenticacion"])


class LoginRequest(BaseModel):
    email: str = Field(..., description="Correo electronico del usuario.")
    password: str = Field(..., min_length=1, description="Contrasena del usuario.")


class UsuarioResponse(BaseModel):
    id: int
    nombre: str
    email: str
    rol: str
    acepto_privacidad_en: datetime | None = None

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioResponse


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Inicia sesion y devuelve un token JWT",
)
def login(
    datos: LoginRequest,
    db: Session = Depends(get_db),
) -> LoginResponse:
    email_norm = datos.email.strip().lower()
    usuario = db.scalar(
        select(Usuario).where(func.lower(Usuario.email) == email_norm)
    )
    if usuario is None or not verificar_password(datos.password, usuario.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contrasena incorrectos.",
        )

    if usuario.acepto_privacidad_en is None:
        usuario.acepto_privacidad_en = datetime.now(timezone.utc)
        db.commit()
        db.refresh(usuario)

    token = crear_token_acceso(usuario)
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        usuario=UsuarioResponse.model_validate(usuario),
    )


@router.get(
    "/me",
    response_model=UsuarioResponse,
    summary="Devuelve los datos del usuario autenticado",
)
def obtener_perfil(
    usuario: Usuario = Depends(obtener_usuario_actual),
) -> UsuarioResponse:
    return UsuarioResponse.model_validate(usuario)
