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
        0002_agregar_costo_usd.py
    app/
      main.py
      config.py
      db.py
      models.py
      schemas.py
      normalizacion.py
      preprocesamiento.py
      reglas.py
      ia/
        extractor.py
        proveedores/
          base.py
          gemini.py
          openrouter.py
      routers/
        extraccion.py
    tests/
      test_reglas.py
      test_normalizacion.py
      test_preprocesamiento.py
      test_extraccion.py
      test_openrouter.py
      test_evaluacion.py
  data/
    generar_dataset.py
    base/               # 20 documentos sinteticos + clave.json
    prueba/             # 30 documentos sinteticos + clave.json
    dificil/            # 10 documentos dificiles + clave.json
  eval/
    evaluar.py
    resultados/         # reportes <modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.csv y .md
  frontend/
  uploads/
```

## Requisitos previos (Windows)

- Python 3.12 o superior disponible en `PATH`.
- Docker Desktop en ejecucion (incluye `docker compose`).
- Clave de API de Google Gemini (`GEMINI_API_KEY`) y/o de OpenRouter (`OPENROUTER_API_KEY`).

## Puesta en marcha en Windows (PowerShell)

Todos los comandos siguientes se ejecutan desde PowerShell en la raiz del repositorio (`C:\leeguia_software`).

### 1. Crear el archivo de variables de entorno

```powershell
Copy-Item .env.example .env
```

Abre `.env` y configura el proveedor principal y, opcionalmente, el respaldo:

```dotenv
# Proveedor principal y respaldo opcional (gemini | openrouter)
PROVEEDOR_IA=gemini
PROVEEDOR_IA_RESPALDO=

# Google Gemini directo
GEMINI_API_KEY=tu_clave_real_de_gemini
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_MODEL_RESPALDO=
GEMINI_TIMEOUT_S=30

# OpenRouter (API compatible con OpenAI)
OPENROUTER_API_KEY=
OPENROUTER_MODEL=google/gemini-3.5-flash-lite
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1

# Tipo de cambio para reporte de costos en CLP
USD_CLP=950
```

- `PROVEEDOR_IA_RESPALDO` (opcional: `gemini` u `openrouter`) permite respaldo entre proveedores: si el proveedor principal agota los intentos por `503` o `timeout`, el extractor intenta una vez con el respaldo y registra en los metadatos que proveedor y modelo respondieron finalmente.
- Si usas `PROVEEDOR_IA=gemini` sin `PROVEEDOR_IA_RESPALDO`, tambien puedes configurar `GEMINI_MODEL_RESPALDO` para respaldo entre modelos dentro de Gemini.
- OpenRouter informa el costo por llamada en `usage.cost` (registrado en `costo_usd`); Gemini directo devuelve `costo_usd: null`.
- Nunca subas `.env` al repositorio ni escribas claves en el codigo fuente.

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

Si PowerShell bloquea la ejecucion del script de activacion, habilitalo para la sesion y vuelve a activar:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### 4. Ejecutar las migraciones con Alembic

Con PostgreSQL levantado y el entorno virtual activo:

```powershell
Set-Location backend
alembic upgrade head
Set-Location ..
```

Esto aplica el esquema inicial (`usuarios`, `documentos`, `campos`, `items`, `correcciones`) y agrega la columna `costo_usd` en `documentos`.

### 5. Ejecutar las pruebas unitarias

Con el entorno virtual activo:

```powershell
Set-Location backend
pytest -v
Set-Location ..
```

Las pruebas cubren reglas deterministas (RUT modulo 11, IVA 19 %, neto + IVA = total, suma de items), normalizacion en el backend (RUT, montos y fechas), conversion de PDF a imagen con PyMuPDF, proveedores Gemini y OpenRouter (simulado sin llamadas reales), respaldo entre proveedores, timeouts, endpoint `POST /extraer-prueba` y script de evaluacion con costos.

### 6. Levantar el servidor FastAPI en el puerto 8001

Desde `backend/` (con el entorno virtual activo):

```powershell
Set-Location backend
uvicorn app.main:app --reload --port 8001
```

Verifica que la API responde en `http://localhost:8001/health`.

### 7. Probar el endpoint POST /extraer-prueba (imagen o PDF)

1. Abre `http://localhost:8001/docs` en el navegador.
2. Despliega `POST /extraer-prueba` y haz clic en **Try it out**.
3. Selecciona una imagen (`JPEG`, `PNG`, `WEBP`) o un archivo `PDF` de una guia de despacho o factura en el campo `archivo`. Si envias un PDF, el backend convierte la primera pagina a PNG con PyMuPDF antes de llamar al proveedor de IA.
4. Haz clic en **Execute**.

Antes de aplicar las reglas y devolver la respuesta, el backend normaliza RUT a `12345678-9`, montos a enteros y fechas a `YYYY-MM-DD`. Los metadatos incluyen `proveedor`, `modelo_ia`, `version_prompt`, `latencia_ms`, `tokens_entrada`, `tokens_salida`, `costo_usd` y `uso_respaldo`. Ante un timeout, el endpoint corta la peticion y responde `504` con `{"estado": "error", "motivo": "..."}`.

Tambien puedes probarlo desde PowerShell con `curl.exe`:

```powershell
curl.exe -X POST "http://localhost:8001/extraer-prueba" -F "archivo=@C:\leeguia_software\data\prueba\doc_021.jpg;type=image/jpeg"
curl.exe -X POST "http://localhost:8001/extraer-prueba" -F "archivo=@C:\leeguia_software\data\prueba\doc_024.pdf;type=application/pdf"
```

## Generar el dataset sintetico

El generador crea 60 documentos sinteticos reproducibles con semilla fija (`20261215`), proveedores ficticios del Biobio con RUT validos por modulo 11, receptor Comercial Nandu SpA (`76854019-5`), 3 plantillas distintas y degradaciones realistas:

- `data/base/`: 20 documentos (incluye 3 PDF) y `clave.json`.
- `data/prueba/`: 30 documentos (incluye 5 PDF) y `clave.json`.
- `data/dificil/`: 10 documentos exigentes pero legibles (3 con desenfoque fuerte, 2 a 600 px de ancho, 2 con perspectiva de foto de celular sobre mesa, 2 con mancha o pliegue sobre un monto y 1 con el total parcialmente cortado en el borde) y `clave.json`.

Desde la raiz del proyecto con el entorno virtual activo:

```powershell
.\.venv\Scripts\Activate.ps1
python data\generar_dataset.py
```

## Correr la evaluacion del modelo

El script `eval/evaluar.py` recorre `data/prueba/` o `data/dificil/`, extrae cada documento usando el mismo extractor del backend (incluyendo conversion de PDF, normalizacion, reintentos y respaldo) y compara los 6 campos criticos (`rut_emisor`, `folio`, `fecha_emision`, `neto`, `iva`, `total`) contra `clave.json`.

Opciones disponibles:

- `--proveedor`: `gemini` u `openrouter` (por defecto usa `PROVEEDOR_IA` de `.env`).
- `--conjunto`: `prueba` o `dificil` (por defecto `prueba`).
- `--archivos`: lista de nombres de archivo especificos para re-evaluar solo esos casos.
- `--modelo`: nombre del modelo (por defecto usa `GEMINI_MODEL` u `OPENROUTER_MODEL` segun el proveedor).
- `--pausa`: pausa en segundos entre llamadas a la API (por defecto `5`).
- `--max-intentos`: maximo de intentos en el proveedor principal por documento (por defecto `3`). Reintenta ante `429`, `500`, `502`, `503` y `timeout` con espera creciente; si agota intentos por `503` o `timeout`, intenta una vez con el respaldo configurado.
- `--timeout`: timeout por llamada en segundos (por defecto `GEMINI_TIMEOUT_S`, valor `30`).
- `--limite`: limita la cantidad de documentos a evaluar.

Ejemplos en PowerShell:

```powershell
# Evaluar con Gemini directo sobre prueba
python eval\evaluar.py --proveedor gemini --conjunto prueba --pausa 5

# Evaluar con OpenRouter sobre prueba y medir costos USD/CLP
python eval\evaluar.py --proveedor openrouter --conjunto prueba --pausa 2

# Evaluar el conjunto dificil con OpenRouter
python eval\evaluar.py --proveedor openrouter --conjunto dificil --pausa 2

# Repetir solo algunos documentos especificos
python eval\evaluar.py --proveedor openrouter --conjunto prueba --archivos doc_024.pdf doc_031.jpg --max-intentos 3
```

Cada documento se escribe de forma incremental en `eval/resultados/<modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.csv` apenas termina, mostrando la hora local de cada llamada. Al concluir, genera el resumen en `eval/resultados/<modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.md` separando:

- Disponibilidad (% que respondio dentro de los intentos), documentos que necesitaron reintento y total de reintentos por tipo (`503`, `502`, `429`, `timeout`, `500`).
- Exactitud por campo, exactitud global y % de documentos completos calculados unicamente sobre los documentos que respondieron.
- Exactitud de campos con confianza >= 80 frente a < 80.
- Latencia media, mediana (p50) y p95, ademas de tokens medios.
- Costo medio por documento, costo total y costo estimado por 1.000 documentos en USD y CLP (segun `USD_CLP`).

## Detener los servicios

- Para detener FastAPI, presiona `Ctrl + C` en la consola donde corre `uvicorn`.
- Para detener PostgreSQL (desde la raiz del proyecto):

```powershell
docker compose down
```
