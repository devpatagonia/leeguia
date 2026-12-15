from fastapi import FastAPI

from app.routers import extraccion

app = FastAPI(
    title="LeeGuia API",
    description=(
        "Backend de LeeGuia para lectura automatica y validacion de guias "
        "de despacho y facturas chilenas sin XML."
    ),
    version="0.1.0",
)


@app.get("/health", tags=["Sistema"], summary="Verifica el estado del servicio")
def health() -> dict[str, str]:
    return {"estado": "ok"}


app.include_router(extraccion.router)
