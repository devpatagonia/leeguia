from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.config import get_settings
from app.ia.extractor import (
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    extraer_documento_desde_imagen,
)
from app.reglas import evaluar_documento
from app.schemas import RespuestaExtraccionPrueba

router = APIRouter(tags=["Extraccion"])

MIME_TYPES_PERMITIDOS = {
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/png": "image/png",
    "image/webp": "image/webp",
}
MAX_TAMANO_BYTES = 15 * 1024 * 1024  # 15 MB


@router.post(
    "/extraer-prueba",
    response_model=RespuestaExtraccionPrueba,
    summary="Extrae y valida una imagen sin guardar en base de datos",
)
async def extraer_prueba(
    archivo: UploadFile = File(
        ...,
        description="Imagen de guia de despacho o factura (JPEG, PNG o WEBP).",
    ),
) -> RespuestaExtraccionPrueba:
    content_type = (archivo.content_type or "").lower()
    mime_normalizado = MIME_TYPES_PERMITIDOS.get(content_type)
    if mime_normalizado is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Tipo de archivo no soportado. "
                "Envia una imagen JPEG, PNG o WEBP."
            ),
        )

    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo subido esta vacio.",
        )

    if len(contenido) > MAX_TAMANO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="La imagen supera el tamano maximo permitido de 15 MB.",
        )

    settings = get_settings()
    try:
        resultado_ia = extraer_documento_desde_imagen(
            imagen_bytes=contenido,
            mime_type=mime_normalizado,
            settings=settings,
        )
    except ErrorConfiguracionIA as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ErrorExtraccionIA as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    validacion = evaluar_documento(
        resultado_ia.datos,
        umbral_confianza=settings.umbral_confianza,
    )

    return RespuestaExtraccionPrueba(
        datos=resultado_ia.datos,
        validacion=validacion,
        metadatos=resultado_ia.metadatos,
    )
