# LeeGuia

Aplicacion web para leer con IA guias de despacho y facturas chilenas que llegan sin XML (foto o PDF escaneado) y convertirlas en datos validados.

Principio de diseno: **la IA lee y las reglas verifican.**

## Puertos asignados

- PostgreSQL 16 (Docker, proyecto `leeguia`): puerto del host `5433` (interno `5432`).
- API FastAPI: `8001`.
- Frontend (CORS habilitado): `5173` (`http://localhost:5173`).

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
    seed.py             # crea la usuaria demo Ana Rios desde .env
    reiniciar_demo.py   # vacia documentos y uploads/ manteniendo usuarios (requiere --confirmar)
    alembic/
      env.py
      versions/
        0001_esquema_inicial.py
        0002_agregar_costo_usd.py
        0003_agregar_proveedor_ia.py
        0004_duplicados_y_estados.py
        0005_estado_rechazado.py
        0006_motivo_y_abierto_en.py
        0007_duplicado_permitido.py
    app/
      main.py
      config.py
      db.py
      models.py
      schemas.py
      auth.py
      xml_dte.py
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
        auth.py
        documentos.py
        metricas.py
        extraccion.py
    tests/
      conftest.py
      test_aislamiento.py
      test_reglas.py
      test_normalizacion.py
      test_preprocesamiento.py
      test_xml_dte.py
      test_extraccion.py
      test_openrouter.py
      test_evaluacion.py
      test_api_flujo.py
  data/
    generar_dataset.py
    base/               # 20 documentos sinteticos + clave.json
    prueba/             # 30 documentos sinteticos + clave.json
    dificil/            # 10 documentos dificiles + clave.json
    demo/               # 3 documentos con errores del proveedor + clave.json
    xml/                # 5 DTE XML de ejemplo del SII + clave.json
  eval/
    evaluar.py
    resultados/         # reportes <modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.csv y .md
  frontend/
    .env.example        # VITE_API_URL=http://localhost:8001
    index.html
    package.json
    src/
      api/
      components/
      context/
      pages/
      styles/
      utils/
  uploads/
```

## Requisitos previos (Windows)

- Python 3.12 o superior disponible en `PATH`.
- Node.js 20 o superior (incluye `npm`) para el frontend.
- Docker Desktop en ejecucion (incluye `docker compose`).
- Clave de API de Google Gemini (`GEMINI_API_KEY`) y/o de OpenRouter (`OPENROUTER_API_KEY`).

## Puesta en marcha en Windows (PowerShell)

Todos los comandos siguientes se ejecutan desde PowerShell en la raiz del repositorio (`C:\leeguia_software`).

### 1. Crear y completar el archivo `.env`

```powershell
Copy-Item .env.example .env
```

Abre `.env` y configura las credenciales de autenticacion, usuaria demo y proveedor de IA:

```dotenv
# Base de datos
DATABASE_URL=postgresql+psycopg://leeguia:leeguia_dev@localhost:5433/leeguia

# Autenticacion y usuaria demo (backend/seed.py)
JWT_SECRET=genera_una_clave_larga_y_aleatoria_aqui
JWT_EXP_MINUTOS=480
SEED_EMAIL=ana.rios@comercialnandu.cl
SEED_PASSWORD=tu_contrasena_demo_segura

# Proveedor principal y respaldo opcional (gemini | openrouter)
PROVEEDOR_IA=openrouter
PROVEEDOR_IA_RESPALDO=gemini

# Google Gemini directo
GEMINI_API_KEY=tu_clave_gemini
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_MODEL_RESPALDO=
GEMINI_TIMEOUT_S=30

# OpenRouter (API compatible con OpenAI)
OPENROUTER_API_KEY=tu_clave_openrouter
OPENROUTER_MODEL=google/gemini-3.5-flash-lite
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1

# Tipo de cambio para reporte de costos en CLP
USD_CLP=950

# CORS
CORS_ORIGINS=http://localhost:5173
```

Nunca subas `.env` al repositorio ni escribas claves en el codigo fuente.

### 2. Levantar PostgreSQL 16 con Docker Compose

```powershell
docker compose up -d
docker compose ps
```

El contenedor `leeguia_postgres` queda escuchando en `localhost:5433` con el proyecto Compose `leeguia`.

### 3. Crear el entorno virtual e instalar dependencias

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

### 4. Ejecutar las migraciones de Alembic

Con PostgreSQL levantado y el entorno virtual activo:

```powershell
Set-Location backend
alembic upgrade head
Set-Location ..
```

Esto crea y actualiza las tablas `usuarios`, `documentos` (incluyendo `proveedor_ia`, `modelo_ia`, `version_prompt`, `tokens_entrada`, `tokens_salida`, `latencia_ms`, `costo_usd`, `duplicado_de`, `abierto_en` y estados `descartado`, `requiere_nueva_foto` y `rechazado`), `campos`, `items` y `correcciones` (con `motivo`: `lectura_ia` o `error_documento`).

### 5. Crear la usuaria demo (Ana Rios)

Con las migraciones aplicadas y `SEED_EMAIL` / `SEED_PASSWORD` configurados en `.env`:

```powershell
python backend\seed.py
```

El script es idempotente: crea a **Ana Rios** (Comercial Nandu SpA, rol `administracion`) o actualiza su hash Argon2 si ya existe. El campo `acepto_privacidad_en` se registra automaticamente en su primer inicio de sesion.

### 6. Levantar el servidor FastAPI en el puerto 8001

```powershell
Set-Location backend
uvicorn app.main:app --reload --port 8001
```

Verifica que la API responde en `http://localhost:8001/health`.

### 7. Levantar el frontend (React + TypeScript + Vite) en el puerto 5173

En una segunda ventana de PowerShell desde la raiz del repositorio (`C:\leeguia_software`):

```powershell
Copy-Item frontend\.env.example frontend\.env
Set-Location frontend
npm install
npm run dev
```

Abre `http://localhost:5173` en el navegador e inicia sesion con `SEED_EMAIL` y `SEED_PASSWORD` (Ana Rios · Comercial Nandu SpA).

Para compilar una version de produccion y verificar tipos TypeScript:

```powershell
Set-Location frontend
npm run build
```

### 8. Probar la API desde `http://localhost:8001/docs`

1. Abre `http://localhost:8001/docs`.
2. **Iniciar sesion**: despliega `POST /auth/login`, haz clic en **Try it out**, envia `{"email": "<tu SEED_EMAIL>", "password": "<tu SEED_PASSWORD>"}` y copia el valor de `access_token` (en este primer login se registra `acepto_privacidad_en`).
3. **Autorizar en Swagger UI**: haz clic en el boton **Authorize** (arriba a la derecha), pega el `access_token` en el campo Bearer y presiona **Authorize**.
4. **Verificar sesion**: ejecuta `GET /auth/me`.
5. **Subir un documento con IA**: ejecuta `POST /documentos` subiendo una imagen o PDF (por ejemplo `data\prueba\doc_021.jpg` o `data\prueba\doc_024.pdf`). La API guarda el original en `uploads/`, extrae con el proveedor configurado (con respaldo y reintentos), aplica reglas y guarda documento, campos e items.
6. **Importar un XML del SII sin IA**: ejecuta `POST /documentos/xml` subiendo `data\xml\dte_001.xml`. Queda con confianza `100` y costo `0`.
7. **Consultar historial y detalle**:
   - `GET /documentos` con filtros opcionales (`q`, `estado`, `fecha_desde`, `fecha_hasta`, `pagina`, `por_pagina`).
   - `GET /documentos/{id}` para ver campos, items, reglas e historial de correcciones.
   - `GET /documentos/{id}/archivo` para descargar el archivo original.
8. **Corregir un campo (si hace falta)**: ejecuta `PUT /documentos/{id}/campos/{nombre}` con `{"valor": ...}`. Registra la correccion y vuelve a aplicar las reglas.
9. **Validar el documento**: ejecuta `PUT /documentos/{id}/validar`. Si alguna regla de severidad `error` falla, lo rechaza con HTTP `400`; si todo cuadra, copia `valor_ia` a `valor_final` en los campos no corregidos, registra `validado_en` y deja el estado `validado`.
10. **Exportar CSV y revisar metricas**:
    - `GET /documentos/exportar.csv` descarga los documentos validados segun los filtros.
    - `GET /metricas` devuelve tiempo medio vs linea base (`4,5 min`) y meta (`1,5 min`), desglose semanal, horas ahorradas estimadas, porcentaje de campos corregidos por campo critico, costos en USD y CLP, y conteo por estado y origen (`ia` vs `xml`).
11. **Endpoint de prueba sin persistencia**: `POST /extraer-prueba` sigue disponible para probar una imagen o PDF sin guardar en base de datos.

## Ejecutar las pruebas unitarias e integrales

Con PostgreSQL levantado en el puerto `5433` y el entorno virtual activo:

```powershell
Set-Location backend
pytest -v
Set-Location ..
```

- Las pruebas nunca leen el `.env` real ni salen a internet (`conftest.py` limpia variables de entorno, desactiva `env_file` y bloquea `httpx`, `httpx2` y sockets externos).
- Las pruebas de endpoints usan una base separada `leeguia_test` en el mismo contenedor PostgreSQL (creada automaticamente si no existe) y nunca tocan la base `leeguia`.

## Generar el dataset sintetico (imagenes, PDF y XML)

El generador crea de forma reproducible (semilla `20261215`) los cinco conjuntos con RUT receptor `76854019-5` (Comercial Nandu SpA):

- `data/base/`: 20 documentos (incluye 3 PDF) y `clave.json`.
- `data/prueba/`: 30 documentos (incluye 5 PDF) y `clave.json`.
- `data/dificil/`: 10 documentos exigentes pero legibles y `clave.json`.
- `data/demo/`: 3 documentos de demostracion con errores impresos del proveedor (total distinto de neto + IVA, IVA mal calculado y RUT emisor con digito verificador invalido) y `clave.json`, ideales para probar la pantalla de correccion con valor sugerido.
- `data/xml/`: 5 XML de DTE del SII coherentes con el dataset y `clave.json`.

```powershell
python data\generar_dataset.py
```

## Correr la evaluacion del modelo

```powershell
# Evaluar con OpenRouter sobre prueba o dificil
python eval\evaluar.py --proveedor openrouter --conjunto prueba --pausa 2
python eval\evaluar.py --proveedor openrouter --conjunto dificil --pausa 2

# Evaluar con Gemini directo o repetir archivos puntuales
python eval\evaluar.py --proveedor gemini --conjunto prueba --archivos doc_024.pdf doc_031.jpg --max-intentos 3
```

Los resultados se guardan de forma incremental en `eval/resultados/<modelo>_<conjunto>_<YYYY-MM-DD_HHMM>.csv` y su resumen en `.md` (disponibilidad, reintentos por tipo, exactitud sobre respondidos, latencia media/mediana/p95 y costos en USD y CLP).

## Reiniciar datos de demostracion

Para dejar limpia la base de datos antes de una demostracion (vacia `documentos`, `campos`, `items`, `correcciones` y los archivos de `uploads/`, manteniendo intacta la tabla `usuarios`):

```powershell
python backend\reiniciar_demo.py --confirmar
```

El script exige explicitamente `--confirmar`, usa unicamente `DATABASE_URL` y bloquea cualquier ejecucion contra `leeguia_test`.

## Detener los servicios

- Para detener FastAPI, presiona `Ctrl + C` en la consola donde corre `uvicorn`.
- Para detener PostgreSQL (desde la raiz del proyecto):

```powershell
docker compose down
```
