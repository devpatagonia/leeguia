# Evaluacion de extraccion: google/gemini-3.5-flash-lite (prueba)

- Fecha y hora: 2026-12-15_1407
- Conjunto: `prueba`
- Proveedor principal: `openrouter`
- Modelo principal: `google/gemini-3.5-flash-lite`
- Respaldo configurado: `gemini/gemini-3.5-flash-lite`
- Version de prompt: `v1.2`
- Detalle CSV: `google_gemini-3.5-flash-lite_prueba_2026-12-15_1407.csv`

## Disponibilidad y reintentos

| Metrica | Resultado |
| --- | --- |
| Disponibilidad (respondieron dentro de los intentos) | 100.00 % (30/30) |
| Documentos fallidos (sin respuesta tras reintentos) | 0/30 |
| Documentos resueltos con respaldo | 0 |
| Documentos que necesitaron reintento | 0/30 (0.00 %) |
| Total de reintentos por 503 | 0 |
| Total de reintentos por 502 | 0 |
| Total de reintentos por 429 | 0 |
| Total de reintentos por timeout | 0 |
| Total de reintentos por 500 | 0 |
| Total de reintentos | 0 |

## Exactitud de lectura (solo sobre documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Documentos considerados para exactitud | 30 |
| Exactitud global (campos criticos) | 100.00 % (180/180) |
| Documentos con todos los campos criticos correctos | 100.00 % (30/30) |

### Exactitud por campo critico

| Campo | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| `rut_emisor` | 30 | 30 | 100.00 % |
| `folio` | 30 | 30 | 100.00 % |
| `fecha_emision` | 30 | 30 | 100.00 % |
| `neto` | 30 | 30 | 100.00 % |
| `iva` | 30 | 30 | 100.00 % |
| `total` | 30 | 30 | 100.00 % |

### Exactitud por nivel de confianza (umbral 80)

| Grupo de confianza | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| Confianza >= 80 | 180 | 180 | 100.00 % |
| Confianza < 80 | 0 | 0 | N/A |

## Latencia y consumo de tokens (documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Latencia media | 3942.0 ms |
| Latencia mediana (p50) | 3842.5 ms |
| Latencia p95 | 4837.4 ms |
| Tokens de entrada medios | 3999.0 |
| Tokens de salida medios | 792.7 |
| Tokens totales medios | 4791.7 |

## Costos (tipo de cambio USD_CLP = 950)

| Metrica | USD | CLP |
| --- | ---: | ---: |
| Documentos con costo informado | 30/30 | - |
| Costo medio por documento | USD 0.003181 | CLP 3,02 |
| Costo total de la evaluacion | USD 0.095441 | CLP 90,67 |
| Costo estimado por 1.000 documentos | USD 3.1814 | CLP 3.022 |
