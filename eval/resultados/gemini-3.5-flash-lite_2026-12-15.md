# Evaluacion de extraccion: gemini-3.5-flash-lite

- Fecha: 2026-12-15
- Modelo: `gemini-3.5-flash-lite`
- Version de prompt: `v1.1`
- Documentos evaluados: 30 (exitosos: 27, fallidos: 3)
- Detalle CSV: `gemini-3.5-flash-lite_2026-12-15.csv`

## Resumen general

| Metrica | Resultado |
| --- | --- |
| Documentos exitosos | 27/30 |
| Documentos fallidos (error/timeout) | 3/30 |
| Exactitud global (campos criticos) | 90.00 % (162/180) |
| Documentos con todos los campos criticos correctos | 90.00 % (27/30) |
| Latencia media | 7219.4 ms |
| Tokens de entrada medios | 1281.0 |
| Tokens de salida medios | 788.5 |
| Tokens totales medios | 2069.5 |

## Exactitud por campo critico

| Campo | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| `rut_emisor` | 27 | 30 | 90.00 % |
| `folio` | 27 | 30 | 90.00 % |
| `fecha_emision` | 27 | 30 | 90.00 % |
| `neto` | 27 | 30 | 90.00 % |
| `iva` | 27 | 30 | 90.00 % |
| `total` | 27 | 30 | 90.00 % |

## Exactitud por nivel de confianza (umbral 80)

| Grupo de confianza | Correctos | Total | Exactitud |
| --- | ---: | ---: | ---: |
| Confianza >= 80 | 162 | 162 | 100.00 % |
| Confianza < 80 | 0 | 0 | N/A |

## Documentos con discrepancias o errores

| Archivo | Estado | Campos correctos | Detalle |
| --- | --- | ---: | --- |
| `doc_028.jpg` | error | 0/6 | Fallo la llamada al servicio de IA (ServerError): 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}} |
| `doc_034.jpg` | error | 0/6 | Fallo la llamada al servicio de IA (ServerError): 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}} |
| `doc_035.jpg` | error | 0/6 | Fallo la llamada al servicio de IA (ServerError): 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}} |
