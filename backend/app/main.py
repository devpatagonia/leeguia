from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import auth, documentos, extraccion, metricas

settings = get_settings()

app = FastAPI(
    title="LeeGuia API",
    description=(
        "Backend de LeeGuia para lectura automatica y validacion de guias "
        "de despacho y facturas chilenas sin XML."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.lista_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Sistema"], summary="Verifica el estado del servicio")
def health() -> dict[str, str]:
    return {"estado": "ok"}


app.include_router(auth.router)
app.include_router(documentos.router)
app.include_router(metricas.router)
app.include_router(extraccion.router)
