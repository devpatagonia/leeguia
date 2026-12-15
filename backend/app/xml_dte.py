import time
import xml.etree.ElementTree as ET

from app.normalizacion import normalizar_extraccion, normalizar_monto
from app.schemas import (
    CampoEntero,
    CampoTexto,
    CampoTipoDocumento,
    ExtraccionDocumento,
    ItemExtraido,
    TipoDocumento,
)


class ErrorXMLDTE(Exception):
    """Error controlado cuando el archivo XML no es un DTE SII valido."""


def _nombre_local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _buscar_hijo(elemento: ET.Element | None, nombre: str) -> ET.Element | None:
    if elemento is None:
        return None
    for hijo in elemento:
        if _nombre_local(hijo.tag) == nombre:
            return hijo
    return None


def _buscar_descendiente(raiz: ET.Element, nombre: str) -> ET.Element | None:
    if _nombre_local(raiz.tag) == nombre:
        return raiz
    for elem in raiz.iter():
        if _nombre_local(elem.tag) == nombre:
            return elem
    return None


def _texto_hijo(elemento: ET.Element | None, nombre: str) -> str | None:
    hijo = _buscar_hijo(elemento, nombre)
    if hijo is None or hijo.text is None:
        return None
    limpio = hijo.text.strip()
    return limpio or None


def _mapear_tipo_dte(codigo: str | None) -> TipoDocumento | None:
    if codigo == "52":
        return TipoDocumento.GUIA_DESPACHO
    if codigo in ("33", "34"):
        return TipoDocumento.FACTURA
    return None


def _parsear_float(texto: str | None, defecto: float = 1.0) -> float:
    if texto is None:
        return defecto
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        return defecto


def parsear_xml_dte(xml_bytes: bytes) -> tuple[ExtraccionDocumento, int]:
    """Parsea un XML de DTE del SII sin IA y devuelve (ExtraccionDocumento, latencia_ms).

    Todos los campos extraidos desde XML quedan con confianza 100 y bbox None.
    """
    if not xml_bytes or not xml_bytes.strip():
        raise ErrorXMLDTE("El archivo XML esta vacio.")

    inicio = time.perf_counter()
    try:
        raiz = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ErrorXMLDTE(f"El archivo XML esta mal formado: {exc}") from exc

    nodo_doc = _buscar_descendiente(raiz, "Documento")
    if nodo_doc is None:
        raise ErrorXMLDTE(
            "El XML no contiene un nodo <Documento> valido de DTE del SII."
        )

    encabezado = _buscar_hijo(nodo_doc, "Encabezado")
    if encabezado is None:
        raise ErrorXMLDTE("El DTE no contiene nodo <Encabezado>.")

    id_doc = _buscar_hijo(encabezado, "IdDoc")
    emisor = _buscar_hijo(encabezado, "Emisor")
    receptor = _buscar_hijo(encabezado, "Receptor")
    totales = _buscar_hijo(encabezado, "Totales")

    tipo_doc = _mapear_tipo_dte(_texto_hijo(id_doc, "TipoDTE"))
    folio = _texto_hijo(id_doc, "Folio")
    fecha_emision = _texto_hijo(id_doc, "FchEmis")

    rut_emisor = _texto_hijo(emisor, "RUTEmisor")
    razon_social_emisor = _texto_hijo(emisor, "RznSoc")
    rut_receptor = _texto_hijo(receptor, "RUTRecep")

    neto = normalizar_monto(_texto_hijo(totales, "MntNeto"))
    iva = normalizar_monto(_texto_hijo(totales, "IVA"))
    total = normalizar_monto(_texto_hijo(totales, "MntTotal"))

    items: list[ItemExtraido] = []
    for hijo in nodo_doc:
        if _nombre_local(hijo.tag) != "Detalle":
            continue
        descripcion = _texto_hijo(hijo, "NmbItem") or "Item sin descripcion"
        cantidad = _parsear_float(_texto_hijo(hijo, "QtyItem"), defecto=1.0)
        monto_item = normalizar_monto(_texto_hijo(hijo, "MontoItem"))
        items.append(
            ItemExtraido(
                descripcion=descripcion,
                cantidad=cantidad,
                monto=monto_item if monto_item is not None else 0,
            )
        )

    extraccion_cruda = ExtraccionDocumento(
        tipo_documento=CampoTipoDocumento(valor=tipo_doc, confianza=100, bbox=None),
        rut_emisor=CampoTexto(valor=rut_emisor, confianza=100, bbox=None),
        razon_social_emisor=CampoTexto(
            valor=razon_social_emisor, confianza=100, bbox=None
        ),
        folio=CampoTexto(valor=folio, confianza=100, bbox=None),
        fecha_emision=CampoTexto(valor=fecha_emision, confianza=100, bbox=None),
        rut_receptor=CampoTexto(valor=rut_receptor, confianza=100, bbox=None),
        items=items,
        neto=CampoEntero(valor=neto, confianza=100, bbox=None),
        iva=CampoEntero(valor=iva, confianza=100, bbox=None),
        total=CampoEntero(valor=total, confianza=100, bbox=None),
    )

    extraccion_norm = normalizar_extraccion(extraccion_cruda)
    latencia_ms = round((time.perf_counter() - inicio) * 1000)
    return extraccion_norm, latencia_ms
