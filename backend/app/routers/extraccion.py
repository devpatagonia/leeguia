from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.ia.extractor import (
    ErrorConfiguracionIA,
    ErrorExtraccionIA,
    ErrorTimeoutIA,
    extraer_documento_desde_imagen,
)
from app.normalizacion import normalizar_extraccion
from app.preprocesamiento import (
    ErrorFormatoNoSoportado,
    ErrorPreprocesamiento,
    preparar_imagen_para_ia,
)
from app.reglas import evaluar_documento
from app.schemas import RespuestaExtraccionPrueba

router = APIRouter(tags=["Extraccion"])

MAX_TAMANO_BYTES = 15 * 1024 * 1024  # 15 MB


@router.post(
    "/extraer-prueba",
    response_model=RespuestaExtraccionPrueba,
    summary="Extrae y valida una imagen o PDF sin guardar en base de datos",
)
async def extraer_prueba(
    archivo: UploadFile = File(
        ...,
        description="Imagen (JPEG, PNG o WEBP) o PDF de guia de despacho o factura.",
    ),
) -> RespuestaExtraccionPrueba | JSONResponse:
    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo subido esta vacio.",
        )

    if len(contenido) > MAX_TAMANO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el tamano maximo permitido de 15 MB.",
        )

    try:
        imagen_bytes, mime_imagen = preparar_imagen_para_ia(
            contenido=contenido,
            mime_type=archivo.content_type,
            nombre_archivo=archivo.filename,
        )
    except ErrorFormatoNoSoportado as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ErrorPreprocesamiento as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    settings = get_settings()
    try:
        resultado_ia = await run_in_threadpool(
            extraer_documento_desde_imagen,
            imagen_bytes=imagen_bytes,
            mime_type=mime_imagen,
            settings=settings,
        )
    except ErrorConfiguracionIA as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "estado": "error",
                "motivo": str(exc),
                "detail": str(exc),
            },
        )
    except ErrorTimeoutIA as exc:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={
                "estado": "error",
                "motivo": str(exc),
                "detail": str(exc),
            },
        )
    except ErrorExtraccionIA as exc:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "estado": "error",
                "motivo": str(exc),
                "detail": str(exc),
            },
        )

    datos_normalizados = normalizar_extraccion(resultado_ia.datos)
    validacion = evaluar_documento(
        datos_normalizados,
        umbral_confianza=settings.umbral_confianza,
    )

    return RespuestaExtraccionPrueba(
        datos=datos_normalizados,
        validacion=validacion,
        metadatos=resultado_ia.metadatos,
    )
