# LeeGuía: contexto del proyecto para el agente

Lee este archivo completo antes de escribir código. Los detalles de negocio están en `docs/`:

- `docs/pauta-ev4.md`: pauta y rúbrica de la evaluación (lo que se califica).
- `docs/preinforme.md`: problema, alcance del MVP, métricas, riesgos y stack.
- `docs/mockups.md` y `docs/mockups/*.png`: pantallas P1 a P5, versión móvil, arquitectura (`arquitectura.png`) y flujo (`flujo.png`). La interfaz debe seguir estos mockups.

## Qué es

Aplicación web que lee con IA guías de despacho y facturas chilenas que llegan sin XML (foto, PDF escaneado) y las convierte en datos validados. Organización ficticia: Comercial Ñandú SpA. Todos los datos son sintéticos. Proyecto académico individual (Gerald Salazar), entrega el 18-12-2026.

Principio: **la IA lee y las reglas verifican.**

## Stack

- Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic, psycopg 3.
- IA: SDK `google-genai`, modelo multimodal Gemini de la familia Flash, con salida JSON estructurada (`response_schema` con modelos Pydantic). El nombre del modelo va en la variable de entorno `GEMINI_MODEL`, nunca fijo en el código.
- Base de datos: PostgreSQL en Docker (`docker compose`).
- Frontend: React + TypeScript + Vite.
- Pruebas: pytest.

## Puertos (en este PC corre otro proyecto con Docker en 8000 y 5432)

- PostgreSQL de LeeGuía: puerto del host **5433** (dentro del contenedor, 5432).
- API: **8001**.
- Frontend: 5173.
- Nombre del proyecto compose: `leeguia` (`name: leeguia` en `docker-compose.yml`), para que contenedores y volúmenes no se mezclen con otros proyectos.

## Estructura

```
leeguia/
  PROYECTO.md
  README.md
  docker-compose.yml
  .env.example          # se versiona; .env no
  .gitignore
  docs/
  backend/
    app/
      main.py
      config.py         # pydantic-settings, lee .env
      db.py
      models.py         # SQLAlchemy
      schemas.py        # Pydantic (incluye el esquema que se pide al modelo)
      ia/extractor.py   # llamada a Gemini, prompt versionado
      reglas.py         # validaciones sin IA
      routers/
    alembic/
    tests/
    requirements.txt
  frontend/
  eval/                 # script de evaluación del modelo sobre el set de prueba
  data/                 # documentos sintéticos y clave de respuestas (no datos reales)
  uploads/              # archivos subidos (ignorado por git)
```

## Flujo de un documento (ver docs/mockups/arquitectura.png)

1. `POST /documentos`: recibe foto, PDF o XML; guarda el original; registra `subido_en` (inicia el cronómetro).
2. Preprocesamiento: PDF a imagen; aviso si la imagen es ilegible.
3. Extracción con IA: imagen a JSON con el esquema de abajo.
4. Reglas sin IA (`reglas.py`).
5. Si todos los campos críticos tienen confianza >= 80 y las reglas pasan: estado `listo`. Si no: `por_revisar`, con los campos marcados.
6. `PUT /documentos/{id}/validar`: guarda los valores finales; registra `validado_en` (fin del cronómetro).

Si existe XML del DTE, se lee sin IA y los campos quedan con confianza 100.

## Esquema de extracción

Cada campo devuelve `valor`, `confianza` (entero 0 a 100) y `bbox` opcional `[ymin, xmin, ymax, xmax]` normalizado 0 a 1000 (para dibujar la marca sobre el documento, como en P3).

Campos: `tipo_documento` (guia_despacho | factura), `rut_emisor`, `razon_social_emisor`, `folio`, `fecha_emision`, `rut_receptor`, `items` (descripcion, cantidad, monto), `neto`, `iva`, `total`.

Campos críticos para la métrica: RUT emisor, folio, fecha, neto, IVA, total.

Montos como enteros en pesos (sin puntos). Fechas en ISO `YYYY-MM-DD`. RUT normalizado `12345678-9`.

## Reglas (reglas.py, con pruebas unitarias)

- Dígito verificador del RUT por módulo 11 (K y 0 incluidos).
- IVA = round(neto * 0,19), con tolerancia de 1 peso.
- neto + IVA = total.
- Suma de ítems = neto (solo advertencia).
- Cuando una regla falla, devolver qué regla falló y el valor sugerido calculado (P3b lo muestra).

## Modelo de datos

- `usuarios`: id, nombre, email, hash de contraseña, rol, aceptó_privacidad_en.
- `documentos`: id, usuario_id, origen (foto | pdf | xml), ruta_archivo, estado (procesando | por_revisar | listo | validado | error), modelo_ia, version_prompt, tokens_entrada, tokens_salida, latencia_ms, subido_en, validado_en.
- `campos`: id, documento_id, nombre, valor_ia, confianza, bbox, valor_final, corregido (bool).
- `items`: id, documento_id, descripcion, cantidad, monto.
- `correcciones`: id, campo_id, usuario_id, valor_anterior, valor_nuevo, creado_en.

Guardar `modelo_ia` y `version_prompt` en cada documento es parte del plan de ciclo de vida (trazabilidad para el monitoreo y el re-entrenamiento): no omitirlo.

## Reglas de código

- **Nunca usar emojis** en ningún lugar del código: comentarios, strings, logs, mensajes ni README.
- Identificadores y comentarios en español cuando se refieran al dominio (folio, neto, guia); está bien el inglés para lo técnico.
- La API key solo se lee desde `.env` (`GEMINI_API_KEY`). Nunca escribirla en el código ni en logs.
- Manejo de errores explícito cuando falla la API de IA: el documento queda en estado `error` con el motivo, y la app no se cae.
- Cada paso debe poder ejecutarse siguiendo el README, sin pasos implícitos.
