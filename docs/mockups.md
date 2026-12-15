<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>LeeGuía</strong></p>
<p><img src="./mockups/03-resultado.png" title="Pantalla de resultado"
style="width:5.41667in;height:3.38542in"
alt="Pantalla de resultado de la IA" /></p>
<p>Lectura automática de guías de despacho y facturas con IA para
Comercial Ñandú SpA (organización ficticia)</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# 1. Descripción del producto

LeeGuía es una aplicación web que convierte en datos validados las guías
de despacho y facturas que una pyme recibe sin XML: papel entregado por
el transportista, PDF escaneados y fotos enviadas por WhatsApp. Un
modelo multimodal lee el documento y devuelve los campos con un nivel de
confianza; luego reglas sin IA verifican el RUT (módulo 11), que el IVA
sea el 19 % del neto y que neto más IVA dé el total. **La IA lee y las
reglas verifican.**

Las pantallas de este documento usan el caso de Comercial Ñandú SpA, una
distribuidora ficticia de materiales de construcción en Los Ángeles, y
una guía de Áridos y Maderas Quilleco Ltda. en la que la IA leyó mal el
total (1.465.120 en vez de 1.485.120). Todos los datos son ficticios.

## Necesidades funcionales

- Subir una foto o un PDF desde el PC o desde el celular de bodega, o
  importar el XML cuando exista.

- Ver la lectura de la IA sobre el propio documento, con la confianza de
  cada dato.

- Corregir solo lo que no cuadra, con el valor calculado por las reglas
  como sugerencia.

- Consultar el historial con sus cambios y medir el tiempo y la
  exactitud contra la línea base.

# 2. Público objetivo

| **Persona**         | **Contexto de uso**                                                  | **Qué necesita de la interfaz**                                                                                                 |
|---------------------|----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| Ana, administración | PC de escritorio, en la oficina, procesando varios documentos al día | Precisión, comparar con la foto sin cambiar de ventana, avanzar rápido por la fila del día y saber qué cambió y quién lo cambió |
| Jorge, bodega       | Celular, de pie, junto al camión, a veces al aire libre              | Una sola acción por pantalla, botones grandes, aviso claro si la foto sirve y corregir ahí mismo con la guía en la mano         |
| Dueño o gerente     | Revisión mensual, PC o celular                                       | Saber si la herramienta ahorra tiempo y en qué datos se equivoca                                                                |

# 7. Mockups de alta fidelidad

## P1 · Acceso

<img src="./mockups/01-acceso.png" title="01-acceso.png"
style="width:9.16667in;height:5.72917in" alt="01-acceso.png" />

*La mesa ocupa la pantalla y la guía con sus marcas anticipa qué hace el
producto. El formulario es corto y el aviso de privacidad aclara que los
documentos no se usan para entrenar modelos.*

## P2 · Subir documento

<img src="./mockups/02-subir.png" title="02-subir.png"
style="width:9.16667in;height:5.72917in" alt="02-subir.png" />

*La zona de carga tiene la proporción de una hoja, con esquinas de
encuadre ámbar. Debajo, tres consejos de captura con pictogramas
propios. A la derecha, la cola del día y la opción de importar XML sin
IA.*

## P3 · Resultado de la IA

<img src="./mockups/03-resultado.png" title="03-resultado.png"
style="width:9.16667in;height:5.72917in" alt="03-resultado.png" />

*La lectura se dibuja sobre el papel y el panel lista cada dato con su
confianza. El total queda marcado en coral y "Confirmar guía" se
mantiene deshabilitado hasta revisarlo.*

## P3b · Corrección

<img src="./mockups/04-correccion.png" title="04-correccion.png"
style="width:9.16667in;height:5.72917in" alt="04-correccion.png" />

*La mesa hace zoom sobre el total y oscurece el resto. El panel compara
lo leído con lo calculado, muestra qué regla falló y ofrece el valor
sugerido o pedir otra foto.*

## P4 · Historial

<img src="./mockups/05-historial.png" title="05-historial.png"
style="width:9.16667in;height:5.72917in" alt="05-historial.png" />

*Registro agrupado por día con origen, estado y tiempo. Al elegir una
fila se ven la hoja, quién la subió y confirmó, y el cambio realizado.*

## P5 · Métricas

<img src="./mockups/06-metricas.png" title="06-metricas.png"
style="width:9.16667in;height:5.72917in" alt="06-metricas.png" />

*Un solo gráfico protagonista compara el tiempo semanal con la línea
base y la meta. A la derecha, la exactitud por dato con la meta del 95 %
marcada.*

## Celular de bodega

<img src="./mockups/07-movil.png" title="07-movil.png"
style="width:9.16667in;height:5.72917in" alt="07-movil.png" />

*La captura muestra si la guía está completa y con buena luz antes de
disparar. El resultado reduce el papel a un recorte y deja el dato
dudoso como única acción.*

#  Descripción funcional de cada pantalla

| **Pantalla**   | **Qué hace la persona**                                                            | **Qué hace el sistema**                                                                                             |
|----------------|------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------|
| P1 Acceso      | Ingresa con correo y contraseña                                                    | Identifica empresa y rol; registra la aceptación del aviso de privacidad                                            |
| P2 Subir       | Arrastra o elige una foto o PDF, usa la cámara o importa un XML                    | Revisa formato y nitidez, inicia el cronómetro y muestra la cola del día con su estado                              |
| P3 Resultado   | Revisa la lectura y pasa al dato marcado                                           | Envía la imagen al modelo, recibe JSON con confianza, aplica las reglas y bloquea la confirmación si algo no cuadra |
| P3b Corrección | Compara con el recorte, acepta el valor calculado o escribe otro, o pide otra foto | Calcula el valor sugerido, guarda el par valor IA y valor final, y vuelve a validar                                 |
| P4 Historial   | Busca, filtra, abre un documento y exporta CSV                                     | Muestra estado, origen, tiempo y registro de cambios por documento                                                  |
| P5 Métricas    | Revisa el mes                                                                      | Calcula tiempo medio, exactitud por dato y horas ahorradas frente a la línea base                                   |
| Celular        | Fotografía la guía al recibirla y corrige ahí mismo                                | Indica si el encuadre y la luz sirven antes de tomar la foto                                                        |

# Anexo A. Diagrama de arquitectura

<img src="./mockups/arquitectura.png" title="LeeGuia_Arquitectura.png"
style="width:9.6875in;height:5.375in" alt="LeeGuia_Arquitectura.png" />

*Arquitectura del MVP y recorrido de un documento. Archivo editable:
LeeGuia_Arquitectura.drawio.*

# Anexo B. Diagrama de flujo de uso

<img src="./mockups/flujo.png" title="LeeGuia_Flujo.png"
style="width:6.25in;height:7.11458in" alt="LeeGuia_Flujo.png" />

*Flujo de uso con las salidas cuando la IA se equivoca o tiene baja
confianza. Archivo editable: LeeGuia_Flujo.drawio.*
