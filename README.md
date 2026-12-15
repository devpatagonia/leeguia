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
      normalizacion.py
      preprocesamiento.py
      reglas.py
      ia/
        extractor.py
      routers/
        extraccion.py
    tests/
      test_reglas.py
      test_normalizacion.py
      test_preprocesamiento.py
      test_extraccion.py
      test_evaluacion.py
  data/
    generar_dataset.py
    base/               # 20 documentos sinteticos + clave.json
    prueba/             # 30 documentos sinteticos + clave.json
  eval/
    evaluar.py
    resultados/         # reportes <modelo>_<fecha>.csv y .md
  frontend/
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
GEMINI_TIMEOUT_S=30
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
Set-Location ..
```

Esto crea las tablas `usuarios`, `documentos`, `campos`, `items` y `correcciones` en PostgreSQL.

### 5. Ejecutar las pruebas unitarias

Con el entorno virtual activo:

```powershell
Set-Location backend
pytest -v
Set-Location ..
```

Las pruebas cubren reglas deterministas (RUT modulo 11, IVA 19 %, neto + IVA = total, suma de items), normalizacion en el backend (RUT, montos y fechas), conversion de PDF a imagen con PyMuPDF, extractor Gemini, endpoint `POST /extraer-prueba` y script de evaluacion.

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
3. Selecciona una imagen (`JPEG`, `PNG`, `WEBP`) o un archivo `PDF` de una guia de despacho o factura en el campo `archivo`. Si envias un PDF, el backend convierte la primera pagina a PNG con PyMuPDF antes de llamar al modelo.
4. Haz clic en **Execute**.

Antes de aplicar las reglas y devolver la respuesta, el backend normaliza RUT a `12345678-9` (sin puntos y DV en mayuscula), montos a enteros en pesos y fechas a `YYYY-MM-DD`. El endpoint devuelve los datos normalizados, el resultado de las reglas con sus valores sugeridos y los metadatos de trazabilidad (`modelo_ia`, `version_prompt`, `latencia_ms`, `tokens_entrada`, `tokens_salida`), sin guardar todavia en base de datos.

Tambien puedes probarlo desde PowerShell con `curl.exe`:

```powershell
curl.exe -X POST "http://localhost:8001/extraer-prueba" -F "archivo=@C:\leeguia_software\data\prueba\doc_021.jpg;type=image/jpeg"
curl.exe -X POST "http://localhost:8001/extraer-prueba" -F "archivo=@C:\leeguia_software\data\prueba\doc_024.pdf;type=application/pdf"
```

## Generar el dataset sintetico

El generador crea 50 documentos sinteticos reproducibles con semilla fija (`20261215`), proveedores ficticios del Biobio con RUT validos por modulo 11, receptor Comercial Nandu SpA, 3 plantillas distintas, degradaciones realistas y 8 documentos exportados como PDF:

- `data/base/`: 20 documentos y `clave.json`.
- `data/prueba/`: 30 documentos y `clave.json`.

Desde la raiz del proyecto con el entorno virtual activo:

```powershell
.\.venv\Scripts\Activate.ps1
python data\generar_dataset.py
```

Opcionalmente puedes cambiar la semilla con `--semilla`:

```powershell
python data\generar_dataset.py --semilla 20261215
```

## Correr la evaluacion del modelo

El script `eval/evaluar.py` recorre `data/prueba/`, extrae cada documento usando el mismo extractor del backend (incluyendo conversion de PDF y normalizacion) y compara los 6 campos criticos (`rut_emisor`, `folio`, `fecha_emision`, `neto`, `iva`, `total`) contra `data/prueba/clave.json`.

Desde la raiz del proyecto con el entorno virtual activo y `.env` configurado:

```powershell
.\.venv\Scripts\Activate.ps1
python eval\evaluar.py
```

Opciones utiles:

- `--modelo`: nombre del modelo Gemini a evaluar (por defecto usa `GEMINI_MODEL` definido en `.env`).
- `--pausa`: pausa en segundos entre llamadas a la API (por defecto `5`, para respetar el nivel gratuito). Ante `timeout`, `429`, `500` o `503`, espera de forma creciente y reintenta hasta 3 intentos en total; si un documento sigue fallando, lo registra como `error` en el CSV y continua con el siguiente.
- `--timeout`: timeout por llamada en segundos (por defecto usa `GEMINI_TIMEOUT_S` de `.env`, valor por defecto `30`).
- `--limite`: evalua solo los primeros N documentos (util para una verificacion rapida).

Cada documento se escribe de forma incremental en `eval/resultados/<modelo>_<fecha>.csv` apenas termina, y el progreso muestra la hora de inicio de cada llamada.

Ejemplo indicando modelo y pausa:

```powershell
python eval\evaluar.py --modelo gemini-3.5-flash-lite --pausa 5
```

Al terminar, muestra el resumen en consola y guarda dos archivos en `eval/resultados/`:

- `eval/resultados/<modelo>_<fecha>.csv`: detalle por documento y por campo critico (valor esperado, extraido, confianza y acierto).
- `eval/resultados/<modelo>_<fecha>.md`: resumen con exactitud por campo, exactitud global, porcentaje de documentos con todos los campos criticos correctos, latencia media, tokens medios y exactitud de campos con confianza >= 80 frente a < 80.

## Detener los servicios

- Para detener FastAPI, presiona `Ctrl + C` en la consola donde corre `uvicorn`.
- Para detener PostgreSQL (desde la raiz del proyecto):

```powershell
docker compose down
```
