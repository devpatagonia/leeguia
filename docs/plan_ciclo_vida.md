# LeeGuía: plan de ciclo de vida del modelo

Aplicaciones de Inteligencia Artificial (TI2082) · Evaluación Sumativa 4 · Gerald Salazar  
Repositorio: [github.com/devpatagonia/leeguia](https://github.com/devpatagonia/leeguia)

LeeGuía usa Gemini 3.5 Flash Lite por API (OpenRouter; Gemini directo de respaldo), sin modelo propio. Se gestiona el **conjunto modelo + prompt + reglas**, evaluado contra el mismo set de prueba.

## 1. Versionado

| Qué | Cómo | Dónde |
|---|---|---|
| Código, reglas, prompt y esquema | Git; `VERSION_PROMPT` (hoy v1.2); migraciones Alembic | Repositorio |
| Modelo y proveedor | Variables de entorno: se cambia sin tocar código | `.env` / `.env.example` |
| Datos de evaluación | 60 documentos sintéticos, semilla fija, `clave.json` por conjunto | `data/` |
| Resultados | CSV y resumen por corrida, con modelo, conjunto y fecha | `eval/resultados/` |
| Trazabilidad | Cada documento guarda proveedor, modelo, prompt, tokens, latencia y costo | Tabla `documentos` |

## 2. Qué se monitorea (panel de métricas)

| Indicador | Medido | Alerta si |
|---|---|---|
| Exactitud de lectura en campos críticos | 100 % (40 docs evaluados) | < 95 % en una semana |
| Correcciones por error de lectura de la IA | 1 (razón social) | > 5 % de los campos |
| Disponibilidad del proveedor | 100 % (90 % en nivel gratuito) | uso de respaldo > 5 % |
| Latencia p95 | 4,3 s | > 10 s |
| Costo por documento | CLP 2,78 | > CLP 5 |
| Tiempo de atención (meta 1,5; base 4,5 min) | 0,7 min | > 1,5 min |

## 3. Cuándo se re-entrena (re-evaluación y ajuste)

**Disparadores:** exactitud bajo 95 % o correcciones de lectura sobre 5 % por dos semanas; un proveedor con formato nuevo acumula 3 errores; el proveedor de IA retira un modelo o cambia su precio (ya pasó: `gemini-2.5-flash` dejó de estar disponible durante el desarrollo); y siempre antes de cambiar prompt o modelo.

**Procedimiento:** se suman al set de prueba los documentos reales corregidos (cada corrección guarda valor leído y valor final), se corre `eval/evaluar.py` sobre los conjuntos prueba y difícil, y el cambio se acepta solo si la exactitud no baja y el costo no sube más de 50 %. Rollback: volver a la versión anterior en `.env` o Git. El prompt v1.2 se reevaluó así sobre 40 documentos.

## 4. Roles que sostienen la solución

| Rol | Responsabilidad |
|---|---|
| Ingeniero de datos | Set de evaluación, datos etiquetados desde correcciones, anonimización, respaldos |
| Ingeniero ML / IA | Prompt, elección de modelo, evaluación, umbrales y reglas; revisión semanal del panel |
| DevOps | Docker, despliegue y rollback, claves, disponibilidad, límites y alertas de costo |
| Usuaria clave | Valida documentos y reporta errores y proveedores nuevos |

En el MVP una persona cubre los roles técnicos. En producción, solo nivel de pago: no usa los documentos para entrenar (Ley 19.628 / 21.719).
