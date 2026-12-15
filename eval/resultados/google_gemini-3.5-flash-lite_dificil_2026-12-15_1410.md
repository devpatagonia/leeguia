# Evaluacion de extraccion: google/gemini-3.5-flash-lite (dificil)

- Fecha y hora: 2026-12-15_1410
- Conjunto: `dificil`
- Proveedor principal: `openrouter`
- Modelo principal: `google/gemini-3.5-flash-lite`
- Respaldo configurado: `gemini/gemini-3.5-flash-lite`
- Version de prompt: `v1.2`
- Detalle CSV: `google_gemini-3.5-flash-lite_dificil_2026-12-15_1410.csv`

## Disponibilidad y reintentos

| Metrica | Resultado |
| --- | --- |
| Disponibilidad (respondieron dentro de los intentos) | 100.00 % (10/10) |
| Documentos fallidos (sin respuesta tras reintentos) | 0/10 |
| Documentos resueltos con respaldo | 0 |
| Documentos que necesitaron reintento | 0/10 (0.00 %) |
| Total de reintentos por 503 | 0 |
| Total de reintentos por 502 | 0 |
| Total de reintentos por 429 | 0 |
| Total de reintentos por timeout | 0 |
| Total de reintentos por 500 | 0 |
| Total de reintentos | 0 |

## Exactitud de lectura (solo sobre documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Documentos considerados para exactitud | 10 |
| Exactitud global (campos criticos) | 100.00 % (60/60) |
| Documentos con todos los campos criticos correctos | 100.00 % (10/10) |

### Exactitud por campo critico

| Campo | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| `rut_emisor` | 10 | 10 | 100.00 % |
| `folio` | 10 | 10 | 100.00 % |
| `fecha_emision` | 10 | 10 | 100.00 % |
| `neto` | 10 | 10 | 100.00 % |
| `iva` | 10 | 10 | 100.00 % |
| `total` | 10 | 10 | 100.00 % |

### Exactitud por nivel de confianza (umbral 80)

| Grupo de confianza | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| Confianza >= 80 | 60 | 60 | 100.00 % |
| Confianza < 80 | 0 | 0 | N/A |

## Latencia y consumo de tokens (documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Latencia media | 3569.4 ms |
| Latencia mediana (p50) | 3596.5 ms |
| Latencia p95 | 4093.2 ms |
| Tokens de entrada medios | 3998.3 |
| Tokens de salida medios | 702.4 |
| Tokens totales medios | 4700.7 |

## Costos (tipo de cambio USD_CLP = 950)

| Metrica | USD | CLP |
| --- | ---: | ---: |
| Documentos con costo informado | 10/10 | - |
| Costo medio por documento | USD 0.002955 | CLP 2,81 |
| Costo total de la evaluacion | USD 0.029555 | CLP 28,08 |
| Costo estimado por 1.000 documentos | USD 2.9555 | CLP 2.808 |
