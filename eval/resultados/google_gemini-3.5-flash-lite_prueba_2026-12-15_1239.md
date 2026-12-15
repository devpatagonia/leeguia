# Evaluacion de extraccion: google/gemini-3.5-flash-lite (prueba)

- Fecha y hora: 2026-12-15_1239
- Conjunto: `prueba`
- Proveedor principal: `openrouter`
- Modelo principal: `google/gemini-3.5-flash-lite`
- Respaldo configurado: `gemini/gemini-3.5-flash-lite`
- Version de prompt: `v1.1`
- Detalle CSV: `google_gemini-3.5-flash-lite_prueba_2026-12-15_1239.csv`

## Disponibilidad y reintentos

| Metrica | Resultado |
| --- | --- |
| Disponibilidad (respondieron dentro de los intentos) | 100.00 % (3/3) |
| Documentos fallidos (sin respuesta tras reintentos) | 0/3 |
| Documentos resueltos con respaldo | 0 |
| Documentos que necesitaron reintento | 0/3 (0.00 %) |
| Total de reintentos por 503 | 0 |
| Total de reintentos por 502 | 0 |
| Total de reintentos por 429 | 0 |
| Total de reintentos por timeout | 0 |
| Total de reintentos por 500 | 0 |
| Total de reintentos | 0 |

## Exactitud de lectura (solo sobre documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Documentos considerados para exactitud | 3 |
| Exactitud global (campos criticos) | 100.00 % (18/18) |
| Documentos con todos los campos criticos correctos | 100.00 % (3/3) |

### Exactitud por campo critico

| Campo | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| `rut_emisor` | 3 | 3 | 100.00 % |
| `folio` | 3 | 3 | 100.00 % |
| `fecha_emision` | 3 | 3 | 100.00 % |
| `neto` | 3 | 3 | 100.00 % |
| `iva` | 3 | 3 | 100.00 % |
| `total` | 3 | 3 | 100.00 % |

### Exactitud por nivel de confianza (umbral 80)

| Grupo de confianza | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| Confianza >= 80 | 18 | 18 | 100.00 % |
| Confianza < 80 | 0 | 0 | N/A |

## Latencia y consumo de tokens (documentos que respondieron)

| Metrica | Resultado |
| --- | --- |
| Latencia media | 3770.3 ms |
| Latencia mediana (p50) | 3903.0 ms |
| Latencia p95 | 3924.6 ms |
| Tokens de entrada medios | 3948.0 |
| Tokens de salida medios | 759.3 |
| Tokens totales medios | 4707.3 |

## Costos (tipo de cambio USD_CLP = 950)

| Metrica | USD | CLP |
| --- | ---: | ---: |
| Documentos con costo informado | 3/3 | - |
| Costo medio por documento | USD 0.003083 | CLP 2,93 |
| Costo total de la evaluacion | USD 0.009248 | CLP 8,79 |
| Costo estimado por 1.000 documentos | USD 3.0827 | CLP 2.929 |
