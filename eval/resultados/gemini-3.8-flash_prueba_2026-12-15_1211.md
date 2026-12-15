# Evaluacion de extraccion: gemini-3.8-flash (prueba)

- Fecha y hora: 2026-12-15_1211
- Conjunto: `prueba`
- Modelo principal: `gemini-3.8-flash`
- Modelo de respaldo: `gemini-3.8-flash`
- Version de prompt: `v1.1`
- Detalle CSV: `gemini-3.8-flash_prueba_2026-12-15_1211.csv`

## Disponibilidad y reintentos

| Metrica | Resultado |
| --- | --- |
| Disponibilidad (respondieron dentro de los intentos) | 0.00 % (0/2) |
| Documentos fallidos (sin respuesta tras reintentos) | 2/2 |
| Documentos resueltos con modelo de respaldo | 0 |
| Documentos que necesitaron reintento | 2/2 (100.00 %) |
| Total de reintentos por 503 | 4 |
| Total de reintentos por 429 | 0 |
| Total de reintentos por timeout | 0 |
| Total de reintentos por 500 | 0 |
| Total de reintentos | 4 |

## Exactitud de lectura (solo sobre documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Documentos considerados para exactitud | 0 |
| Exactitud global (campos criticos) | N/A (0/0) |
| Documentos con todos los campos criticos correctos | N/A (0/0) |

### Exactitud por campo critico

| Campo | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| `rut_emisor` | 0 | 0 | N/A |
| `folio` | 0 | 0 | N/A |
| `fecha_emision` | 0 | 0 | N/A |
| `neto` | 0 | 0 | N/A |
| `iva` | 0 | 0 | N/A |
| `total` | 0 | 0 | N/A |

### Exactitud por nivel de confianza (umbral 80)

| Grupo de confianza | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| Confianza >= 80 | 0 | 0 | N/A |
| Confianza < 80 | 0 | 0 | N/A |

## Latencia y consumo de tokens (documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Latencia media | N/A |
| Latencia mediana (p50) | N/A |
| Latencia p95 | N/A |
| Tokens de entrada medios | N/A |
| Tokens de salida medios | N/A |
| Tokens totales medios | N/A |

## Documentos fallidos por error de API o timeout

| Archivo | Intentos | Detalle |
| --- | ---: | --- |
| `doc_021.jpg` | 3 | Tiempo de espera agotado (30 s) al consultar el modelo gemini-3.8-flash. |
| `doc_022.jpg` | 3 | Tiempo de espera agotado (30 s) al consultar el modelo gemini-3.8-flash. |
