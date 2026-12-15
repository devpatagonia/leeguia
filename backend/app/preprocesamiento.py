from pathlib import Path

import pymupdf

MIME_TYPES_IMAGEN = {
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/png": "image/png",
    "image/webp": "image/webp",
}

MIME_TYPE_PDF = "application/pdf"

EXTENSIONES_A_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": MIME_TYPE_PDF,
}

DPI_RENDER_PDF = 200


class ErrorPreprocesamiento(Exception):
    """Error controlado durante el preprocesamiento de imagenes o PDF."""


class ErrorFormatoNoSoportado(ErrorPreprocesamiento):
    """Error cuando el archivo no es una imagen soportada ni un PDF."""


def resolver_mime_type(content_type: str | None, nombre_archivo: str | None = None) -> str:
    """Resuelve el MIME type normalizado a partir del header HTTP y la extension."""
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct in MIME_TYPES_IMAGEN:
        return MIME_TYPES_IMAGEN[ct]
    if ct == MIME_TYPE_PDF:
        return MIME_TYPE_PDF

    if nombre_archivo and ct in ("", "application/octet-stream"):
        ext = Path(nombre_archivo).suffix.lower()
        if ext in EXTENSIONES_A_MIME:
            return EXTENSIONES_A_MIME[ext]

    raise ErrorFormatoNoSoportado(
        "Tipo de archivo no soportado. Envia una imagen JPEG, PNG, WEBP o un PDF."
    )


def pdf_primera_pagina_a_png(pdf_bytes: bytes, dpi: int = DPI_RENDER_PDF) -> bytes:
    """Convierte la primera pagina de un PDF a imagen PNG usando PyMuPDF."""
    if not pdf_bytes:
        raise ErrorPreprocesamiento("El archivo PDF esta vacio.")

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as documento:
            if len(documento) == 0:
                raise ErrorPreprocesamiento("El archivo PDF no contiene paginas.")
            primera_pagina = documento[0]
            pixmap = primera_pagina.get_pixmap(dpi=dpi)
            return pixmap.tobytes("png")
    except ErrorPreprocesamiento:
        raise
    except Exception as exc:
        raise ErrorPreprocesamiento(
            f"No se pudo convertir el PDF a imagen ({type(exc).__name__}): {exc}"
        ) from exc


def preparar_imagen_para_ia(
    contenido: bytes,
    mime_type: str | None,
    nombre_archivo: str | None = None,
    dpi: int = DPI_RENDER_PDF,
) -> tuple[bytes, str]:
    """Devuelve (bytes_imagen, mime_type_imagen) listo para enviar al modelo multimodal.

    Si el archivo es un PDF, renderiza su primera pagina a PNG con PyMuPDF.
    """
    if not contenido:
        raise ErrorPreprocesamiento("El archivo recibido esta vacio.")

    mime_resuelto = resolver_mime_type(mime_type, nombre_archivo=nombre_archivo)
    if mime_resuelto == MIME_TYPE_PDF:
        png_bytes = pdf_primera_pagina_a_png(contenido, dpi=dpi)
        return png_bytes, "image/png"

    return contenido, mime_resuelto
