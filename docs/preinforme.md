**LeeGuía**

Lectura automática de guías de despacho y facturas con Inteligencia
Artificial

Estudiante: Gerald Salazar, Sebastián Vázquez

Docente: Enso Guidotti

Asignatura: Aplicaciones de inteligencia artificial

Fecha: 02-12-2026

# 1. Identificación

| **Campo**    | **Detalle**                                                                                                                                                                                                                 |
|--------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Proyecto     | LeeGuía: aplicación web que lee con IA guías de despacho y facturas recibidas sin XML y las convierte en datos validados.                                                                                                   |
| Integrante   | Gerald Salazar, Sebastián Vasquez                                                                                                                                                                                           |
| Organización | Comercial Ñandú SpA, distribuidora de materiales de ferretería y construcción en Los Ángeles, Biobío, con 9 trabajadores. **Organización ficticia**: caso modelado para el curso; sus volúmenes se declaran como supuestos. |
| Área         | Automatización administrativa.                                                                                                                                                                                              |

# 2. ¿Cuál es el dolor?

Desde 2018 la factura electrónica es obligatoria en Chile y los
documentos tributarios electrónicos (DTE) se emiten en XML \[1\], por lo
que pueden importarse sin digitar. Sin embargo, a una pyme siguen
llegando documentos **sin XML utilizable**: copias en papel de guías de
despacho que el transportista entrega en bodega, facturas de proveedores
extranjeros o informales en PDF escaneado y fotos enviadas por WhatsApp.
En Comercial Ñandú la encargada de administración digita esos documentos
campo por campo (RUT, folio, fecha, ítems, neto, IVA y total) en la
planilla de compras e inventario. Esto toma tiempo y produce errores que
recién aparecen al cuadrar el mes.

**Evidencia:**

- **Medición propia:** digitación manual de 20 documentos sintéticos con
  formato de DTE, cronometrando cada uno y comparando contra una clave
  de respuestas. Resultado: <span class="mark">4,5</span> min por
  documento en promedio y <span class="mark">3</span> errores en
  <span class="mark">240</span> campos (<span class="mark">1,3
  %</span>).

- **Datos publicados:** costo medio de procesar manualmente una factura
  de US\$12,88 (Ardent Partners, AP Metrics 2025) \[2\]; tasa de error
  de digitación en facturas de 1,6 % a 2 % (IOFM) \[3\]; costo medio de
  resolver un error de US\$53 (IOFM) \[4\]. Son cifras internacionales y
  se usan solo como referencia.

- **Supuesto del caso:** 25 documentos de compra por día hábil (unos 500
  al mes), de los cuales el 30 % llega sin XML: unos 150 al mes. Con la
  medición propia, eso equivale a <span class="mark">11,3</span> horas
  al mes solo en digitación.

# 3. ¿A quién le afecta?

- **Usuario final:** encargada de administración y bodega, que recibe,
  digita y archiva los documentos. También el bodeguero que recibe la
  guía al llegar la mercadería.

- **Quién decide la adopción:** el dueño y gerente de la pyme, que
  aprueba el gasto en software y necesita un cierre mensual y un
  inventario sin errores. El contador externo se beneficia de forma
  indirecta al recibir datos limpios.

# 4. ¿Por qué IA?

| **Alternativa**                                      | **Qué cubre**                    | **Por qué no basta**                                                                                                                                          |
|------------------------------------------------------|----------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Digitación manual (situación actual)                 | Todo tipo de documento           | Es lenta, genera errores y no escala con el volumen.                                                                                                          |
| Importar el XML del DTE (sin IA)                     | Documentos electrónicos con XML  | Se mantiene dentro de la solución, pero no cubre papel, fotos ni PDF escaneados.                                                                              |
| OCR tradicional con plantillas o regex por proveedor | Formatos fijos y conocidos       | Cada proveedor usa otro diseño. Un cambio de formato, una foto torcida o un proveedor nuevo rompe las reglas, y hay que mantener una plantilla por proveedor. |
| IA multimodal (elegida)                              | Cualquier diseño, foto o escaneo | Interpreta la estructura del documento y devuelve los campos con un nivel de confianza, sin plantillas.                                                       |

**Tipo de IA:** visión y lenguaje (extracción inteligente de
documentos). Un modelo multimodal recibe la imagen y devuelve un JSON
con un esquema fijo. Las reglas if/else se usan donde sí bastan: dígito
verificador del RUT (módulo 11), IVA igual al 19 % del neto y neto más
IVA igual al total. **La IA lee y las reglas verifican.**

# 5. Impacto esperado

| **Paso**  | **Antes**                                                      | **Después (con LeeGuía)**                                                    |
|-----------|----------------------------------------------------------------|------------------------------------------------------------------------------|
| Recepción | El papel o la foto queda en una bandeja hasta que haya tiempo. | Se fotografía o sube al recibirlo, desde el celular o el PC.                 |
| Ingreso   | Digitación de 12 o más campos por documento.                   | La IA llena los campos y la usuaria solo valida.                             |
| Control   | Los errores se detectan al cuadrar a fin de mes.               | RUT, IVA y total se validan al instante; los campos dudosos se resaltan.     |
| Consulta  | Búsqueda en carpetas físicas.                                  | Historial con búsqueda por proveedor, folio o fecha, con la imagen original. |
| Gestión   | No se sabe cuánto tiempo consume la tarea.                     | Panel con el tiempo por documento y el % de campos corregidos.               |

# 6. Modelo de negocio y propuesta de valor

| **Lienzo**           | **Respuesta**                                                                                                                                                                                                                                                                                                           |
|----------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Segmento de usuarios | Usa: personal administrativo y de bodega de pymes de distribución, ferretería y comercio que reciben documentos sin XML. Paga y decide: dueño o gerente de la pyme. Segmento secundario: oficinas contables que procesan documentos de varios clientes.                                                                 |
| Propuesta de valor   | Convierte la foto o el PDF de una guía o factura en datos validados en menos de 1,5 minutos, con la imagen al lado y alertas cuando algo no cuadra. Elimina la digitación y reduce errores en montos y RUT.                                                                                                             |
| Canal de entrega     | Aplicación web responsiva, usable desde el celular de bodega y el PC de administración. Exporta a CSV o Excel para la planilla o el sistema contable.                                                                                                                                                                   |
| Ahorro o ingreso     | Para la pyme: cerca de <span class="mark">8,8</span> horas al mes menos de digitación y menos errores de cuadratura. Para el proyecto: suscripción mensual por tramos de documentos (por ejemplo, un plan básico de hasta 300 documentos al mes), con precio a fijar después de medir el costo por documento en el MVP. |
| Costos clave         | Uso de la API de IA por documento (se medirá en tokens durante el MVP), hosting del backend y la base de datos, almacenamiento de imágenes, tiempo de desarrollo (unas 4 semanas para el MVP), soporte y mantención.                                                                                                    |

# 7. Métrica de éxito

| **Indicador**                                                                                  | **Línea base**                                                                                                                        | **Meta**                                                                              | **Cómo se mide**                                                                                                            |
|------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| **Tiempo por documento** (min), desde que se sube hasta que queda validado. Métrica principal. | <span class="mark">4,5</span> min con digitación manual (medición propia, 20 documentos).                                             | 1,5 min o menos (reducción de 65 % o más).                                            | Marca de tiempo automática al subir y al validar; promedio sobre 30 documentos de prueba distintos de los de la línea base. |
| **Exactitud por campo crítico** (RUT, folio, fecha, neto, IVA, total).                         | <span class="mark">98,7 %</span> con digitación manual (<span class="mark">3</span> errores en <span class="mark">240</span> campos). | 95 % o más correcto directamente desde la IA y 99,5 % o más después de la validación. | Comparación contra la clave de respuestas del set de prueba. En uso real, % de campos que la usuaria corrige.               |

# 8. Datos

- **Origen (MVP):** set de 50 documentos sintéticos creados por el
  estudiante con el formato de guía de despacho y factura electrónica
  del SII, con empresas y RUT ficticios: 20 para la línea base y 30 para
  medir la meta. Incluye fotos inclinadas, con sombra o de baja
  resolución, y PDF escaneados. **No se usan documentos reales de
  terceros.**

- **Datos personales:** en operación real, una factura puede contener el
  RUT y el nombre de un proveedor persona natural, y la app guarda el
  nombre y el correo de sus usuarios. El marco aplicable es la Ley
  19.628, modificada por la Ley 21.719, cuya vigencia estaba prevista
  para el 1 de diciembre de 2026; hay un proyecto en trámite que propone
  postergarla \[5\].

- **Consentimiento y resguardo:** la pyme acepta términos de uso y un
  aviso de privacidad al registrarse; los datos se usan solo con fin
  contable y tributario. Contraseñas con hash, HTTPS, acceso por rol,
  imágenes en almacenamiento privado, retención configurable y
  eliminación a solicitud. Requisito para elegir el proveedor de IA: que
  no use los documentos para entrenar sus modelos.

# 9. Riesgos y supuestos críticos

| **Tipo**            | **Riesgo o supuesto**                                                                                   | **Mitigación**                                                                                                                                                                   |
|---------------------|---------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Técnico             | Fotos borrosas, inclinadas o con sombra bajan la precisión.                                             | Guía de captura en pantalla, aviso de imagen ilegible y solicitud de otra foto; umbral de confianza por campo.                                                                   |
| IA y datos          | El modelo puede "inventar" o confundir un monto o un RUT.                                               | Validación con reglas (módulo 11, IVA 19 %, neto + IVA = total); revisión obligatoria bajo el umbral de confianza; la imagen siempre visible al validar.                         |
| Supuesto de negocio | Que el 30 % de los documentos llegue sin XML. Si es mucho menor, el ahorro no justifica la herramienta. | Validarlo contando documentos durante 2 semanas en una pyme real. Si es bajo, ampliar a otros documentos en papel: órdenes de compra, cotizaciones y comprobantes de transporte. |
| Costo y dependencia | El precio por documento o una caída del servicio de la API.                                             | Medir tokens por documento en el MVP; usar el XML cuando exista; OCR local (Tesseract o PaddleOCR) como respaldo.                                                                |
| Adopción            | La usuaria desconfía y vuelve a digitar todo.                                                           | Imagen junto a los campos, corrección en un clic y panel que muestra el tiempo ahorrado.                                                                                         |

# 10. Alcance del MVP y stack preliminar

<table>
<colgroup>
<col style="width: 50%" />
<col style="width: 50%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Entra en la Evaluación Sumativa 4</strong></th>
<th><strong>Queda fuera</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><p>Inicio de sesión con un rol de usuario.</p>
<p>Subir foto o PDF y extraer los campos con IA a JSON.</p>
<p>Pantalla de validación con confianza por campo.</p>
<p>Reglas de RUT, IVA y total.</p>
<p>Importar el XML del DTE cuando exista (sin IA).</p>
<p>Historial con búsqueda y exportación a CSV.</p>
<p>Panel con el tiempo por documento y el % corregido.</p></td>
<td><p>Integración directa con el SII o con un ERP.</p>
<p>Varias empresas por cuenta y cobro de suscripciones.</p>
<p>App móvil nativa (se usa web responsiva).</p>
<p>Entrenar un modelo propio.</p>
<p>Lectura de ítems con más de una página.</p></td>
</tr>
</tbody>
</table>

**Stack:** frontend en React con TypeScript (Vite); backend en Python
con FastAPI y validación de esquemas con Pydantic; base de datos
PostgreSQL; imágenes en almacenamiento privado. **IA:** modelo
multimodal por API con salida JSON estructurada; se evaluarán Gemini
(familia Flash) y OpenAI (familia mini) según precisión y costo en el
set de prueba, con OCR local como respaldo.

# Referencias

\[1\] EDICOM. Factura electrónica en Chile: cómo cumplir con el SII y
emitir DTE. https://edicomgroup.com/es/blog/factura-electronica-chile

\[2\] ImageToTable. El ingreso manual de datos cuesta entre \$12 y \$22
por factura (cita Ardent Partners, AP Metrics 2025).
https://imagetotable.ai/es/blog/hidden-cost-manual-data-entry-ai-solution

\[3\] ImageToTable. Tasas de error en la entrada manual de datos
(recopila IOFM y Sterling Commerce).
https://imagetotable.ai/es/references/manual-data-entry-error-rate

\[4\] ImageToTable. El costo real del procesamiento manual de facturas
en manufactura (cita IOFM).
https://imagetotable.ai/es/blog/manual-invoice-processing-cost-manufacturing

\[5\] Biblioteca del Congreso Nacional. Balance legislativo Ley 21.719.
https://www.bcn.cl/balance-legislativo/detalle/ficha_LEY_21719_2024-12-13
— Garrigues. Proyecto que posterga la entrada en vigencia de la Ley
21.719.
https://www.garrigues.com/es_ES/noticia/chile-redefine-marco-privacidad-ciberseguridad-nuevas-reglas-cumplimiento-cambios
