# LeeGuia

Aplicacion web para leer con IA guias de despacho y facturas chilenas que llegan sin XML (foto o PDF escaneado) y convertirlas en datos validados.

Principio de diseno: **la IA lee y las reglas verifican.**

## Puertos asignados

- PostgreSQL 16 (Docker, proyecto `leeguia`): puerto del host `5433` (interno `5432`).
- API FastAPI: `8001`.
- Frontend (en etapas siguientes): `5173`.

## Estructura actual del proyecto

```text
leeguia_software/
  PROYECTO.md
  README.md
  docker-compose.yml
  .env.example
  .gitignore
  docs/
  backend/
    alembic.ini
    pytest.ini
    requirements.txt
    alembic/
      env.py
      versions/
        0001_esquema_inicial.py
    app/
      main.py
      config.py
      db.py
      models.py
      schemas.py
      reglas.py
      ia/
        extractor.py
      routers/
        extraccion.py
    tests/
      test_reglas.py
      test_extraccion.py
  frontend/
  eval/
  data/
  uploads/
```

## Requisitos previos (Windows)

- Python 3.12 o superior disponible en `PATH`.
- Docker Desktop en ejecucion (incluye `docker compose`).
- Una clave de API de Google Gemini (`GEMINI_API_KEY`).

## Puesta en marcha en Windows (PowerShell)

Todos los comandos siguientes se ejecutan desde PowerShell en la raiz del repositorio (`C:\leeguia_software`).

### 1. Crear el archivo de variables de entorno

```powershell
Copy-Item .env.example .env
```

Abre `.env` y completa al menos:

```dotenv
GEMINI_API_KEY=tu_clave_real_de_gemini
GEMINI_MODEL=gemini-2.5-flash
```

Nunca subas `.env` al repositorio ni escribas la clave en el codigo fuente.

### 2. Levantar PostgreSQL 16 con Docker Compose

```powershell
docker compose up -d
docker compose ps
```

El contenedor `leeguia_postgres` queda escuchando en `localhost:5433` con el proyecto Compose `leeguia`.

### 3. Crear el entorno virtual e instalar dependencias

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

Si PowerShell bloquea la ejecucion del script de activacion, habilitalo para el usuario actual y vuelve a activar:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### 4. Ejecutar la migracion inicial con Alembic

Con PostgreSQL levantado y el entorno virtual activo:

```powershell
Set-Location backend
alembic upgrade head
```

Esto crea las tablas `usuarios`, `documentos`, `campos`, `items` y `correcciones` en PostgreSQL.

### 5. Ejecutar las pruebas unitarias

Desde `backend/` (con el entorno virtual activo):

```powershell
pytest -v
```

### 6. Levantar el servidor FastAPI en el puerto 8001

Desde `backend/` (con el entorno virtual activo):

```powershell
uvicorn app.main:app --reload --port 8001
```

Verifica que la API responde en `http://localhost:8001/health`.

### 7. Probar el endpoint POST /extraer-prueba

1. Abre `http://localhost:8001/docs` en el navegador.
2. Despliega `POST /extraer-prueba` y haz clic en **Try it out**.
3. Selecciona una imagen (`JPEG`, `PNG` o `WEBP`) de una guia de despacho o factura en el campo `archivo`.
4. Haz clic en **Execute**.

La respuesta devuelve el JSON extraido por Gemini, el resultado de las reglas de validacion (`rut_modulo_11`, `iva_19_porciento`, `neto_mas_iva_igual_total`, `suma_items_igual_neto`) con sus valores sugeridos, y los metadatos de trazabilidad (`modelo_ia`, `version_prompt`, `latencia_ms`, `tokens_entrada`, `tokens_salida`), sin guardar todavia en base de datos.

Tambien puedes probarlo desde PowerShell con `curl.exe`:

```powershell
curl.exe -X POST "http://localhost:8001/extraer-prueba" -F "archivo=@C:\ruta\a\tu_imagen.jpg;type=image/jpeg"
```

### 8. Detener los servicios

- Para detener FastAPI, presiona `Ctrl + C` en la consola donde corre `uvicorn`.
- Para detener PostgreSQL (desde la raiz del proyecto):

```powershell
docker compose down
```
