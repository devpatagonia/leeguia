"""Generador de dataset sintetico de guias de despacho y facturas chilenas (LeeGuia).

Produce 60 documentos sinteticos reproducibles con Pillow y semilla fija:
- data/base/    (20 documentos + clave.json)
- data/prueba/  (30 documentos + clave.json)
- data/dificil/ (10 documentos dificiles + clave.json)

Todos los proveedores, direcciones, RUT y montos son ficticios.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta
import io
import json
import math
from pathlib import Path
import random
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.reglas import calcular_dv_rut  # noqa: E402

SEMILLA_DEFECTO = 20261215
ANCHO_DOC = 1240
ALTO_DOC = 1754  # Proporcion A4 a ~150 DPI

MESES_NOMBRE = [
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


@dataclass(frozen=True)
class ProveedorFicticio:
    cuerpo_rut: str
    razon_social: str
    giro: str
    direccion: str
    comuna: str
    oficina_sii: str
    telefono: str
    plantilla: str

    @property
    def rut_normalizado(self) -> str:
        return f"{self.cuerpo_rut}-{calcular_dv_rut(self.cuerpo_rut)}"

    @property
    def rut_con_puntos(self) -> str:
        cuerpo = int(self.cuerpo_rut)
        dv = calcular_dv_rut(self.cuerpo_rut)
        return f"{cuerpo:,}".replace(",", ".") + f"-{dv}"


# RUT de Comercial Nandu SpA coincidente con los mockups: 76854019-5
RECEPTOR_CUERPO_RUT = "76854019"
RECEPTOR_RUT_NORM = f"{RECEPTOR_CUERPO_RUT}-{calcular_dv_rut(RECEPTOR_CUERPO_RUT)}"
RECEPTOR_RUT_PUNTOS = (
    f"{int(RECEPTOR_CUERPO_RUT):,}".replace(",", ".")
    + f"-{calcular_dv_rut(RECEPTOR_CUERPO_RUT)}"
)
RECEPTOR_INFO = {
    "razon_social": "Comercial Ñandú SpA",
    "rut_normalizado": RECEPTOR_RUT_NORM,
    "rut_con_puntos": RECEPTOR_RUT_PUNTOS,
    "giro": "Distribucion de materiales de ferreteria y construccion",
    "direccion": "Av. Alemania 1245",
    "comuna": "Los Angeles",
    "region": "Biobio",
}


# Cuerpos de RUT elegidos para incluir DV numericos, DV K y DV 0
PROVEEDORES: list[ProveedorFicticio] = [
    ProveedorFicticio(
        cuerpo_rut="76123456",
        razon_social="Aridos y Maderas Quilleco Ltda.",
        giro="Extraccion de aridos y venta de maderas",
        direccion="Camino a Quilleco Km 4,5",
        comuna="Quilleco",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 231 4410",
        plantilla="clasica_sii",
    ),
    ProveedorFicticio(
        cuerpo_rut="76890123",
        razon_social="Ferreteria Industrial Biobio SpA",
        giro="Comercio al por mayor de articulos de ferreteria",
        direccion="Av. Sor Vicenta 2480",
        comuna="Los Angeles",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 240 8820",
        plantilla="moderna_corporativa",
    ),
    ProveedorFicticio(
        cuerpo_rut="77234560",
        razon_social="Distribuidora Constructora Laja S.A.",
        giro="Venta de materiales de construccion y cementos",
        direccion="Balmaceda 890",
        comuna="Laja",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 246 1190",
        plantilla="compacta_bodega",
    ),
    ProveedorFicticio(
        cuerpo_rut="76543210",
        razon_social="Maderas y Tableros Mulchen Ltda.",
        giro="Aserradero y comercializacion de tableros",
        direccion="Panamericana Sur Km 536",
        comuna="Mulchen",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 256 3200",
        plantilla="clasica_sii",
    ),
    ProveedorFicticio(
        cuerpo_rut="77654321",
        razon_social="Aceros y Perfiles Talcahuano SpA",
        giro="Fabricacion y distribucion de perfiles metalicos",
        direccion="Av. Colon 3410",
        comuna="Talcahuano",
        oficina_sii="TALCAHUANO",
        telefono="+56 41 258 9040",
        plantilla="moderna_corporativa",
    ),
    ProveedorFicticio(
        cuerpo_rut="76345675",
        razon_social="Cementos y Morteros del Sur Ltda.",
        giro="Distribucion de cementos, cal y morteros",
        direccion="Av. Paicavi 1920",
        comuna="Concepcion",
        oficina_sii="CONCEPCION",
        telefono="+56 41 223 7710",
        plantilla="clasica_sii",
    ),
    ProveedorFicticio(
        cuerpo_rut="76912340",
        razon_social="Pinturas y Terminaciones Cabrero SpA",
        giro="Venta de pinturas, barnices y revestimientos",
        direccion="General Cruz 415",
        comuna="Cabrero",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 241 6605",
        plantilla="moderna_corporativa",
    ),
    ProveedorFicticio(
        cuerpo_rut="77123450",
        razon_social="Electricidad y Gasfiteria Nacimiento Ltda.",
        giro="Articulos electricos, tuberias y sanitarios",
        direccion="San Martin 622",
        comuna="Nacimiento",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 251 2088",
        plantilla="compacta_bodega",
    ),
    ProveedorFicticio(
        cuerpo_rut="76456780",
        razon_social="Barraca de Fierro Coronel S.A.",
        giro="Comercializacion de fierro, mallas y techumbres",
        direccion="Parque Industrial Escuadron Sitio 14",
        comuna="Coronel",
        oficina_sii="CONCEPCION",
        telefono="+56 41 275 4300",
        plantilla="compacta_bodega",
    ),
    ProveedorFicticio(
        cuerpo_rut="77890125",
        razon_social="Insumos de Obra Santa Barbara SpA",
        giro="Venta de herramientas e insumos de construccion",
        direccion="Rosas 310",
        comuna="Santa Barbara",
        oficina_sii="LOS ANGELES",
        telefono="+56 43 258 1450",
        plantilla="clasica_sii",
    ),
    ProveedorFicticio(
        cuerpo_rut="76246810",
        razon_social="Aislaciones y Cubiertas Chiguayante Ltda.",
        giro="Materiales aislantes y cubiertas metalicas",
        direccion="Av. Manuel Rodriguez 1540",
        comuna="Chiguayante",
        oficina_sii="CONCEPCION",
        telefono="+56 41 236 5120",
        plantilla="moderna_corporativa",
    ),
    ProveedorFicticio(
        cuerpo_rut="77357913",
        razon_social="Fijaciones y Pernos San Pedro SpA",
        giro="Venta al por mayor de pernos, clavos y anclajes",
        direccion="Av. Pedro Aguirre Cerda 980",
        comuna="San Pedro de la Paz",
        oficina_sii="CONCEPCION",
        telefono="+56 41 237 8900",
        plantilla="compacta_bodega",
    ),
]


CATALOGO_ITEMS: list[tuple[str, int, int, int, bool]] = [
    ("Cemento Portland especial saco 25 kg", 4200, 4900, 80, False),
    ("Ripio lavado seleccionado m3", 28000, 36000, 16, True),
    ("Arena gruesa lavada m3", 26000, 34000, 14, True),
    ("Pino dimensionado 2x4x3,2 m", 2800, 3600, 120, False),
    ("Plancha OSB estructural 11,1 mm", 12500, 16500, 45, False),
    ("Fierro estriado A630 10 mm x 6 m", 5400, 6800, 90, False),
    ("Clavos corrientes 3 pulgadas bolsa 5 kg", 8900, 11500, 20, False),
    ("Tornillo drywall 6x1 caja 500 un", 6500, 8900, 25, False),
    ("Tubo PVC sanitario 110 mm x 6 m", 11200, 14800, 30, False),
    ("Plancha zinc acanalada 0,35 mm x 3,66 m", 9800, 12900, 50, False),
    ("Pintura latex blanco tineta 5 galones", 34000, 46000, 12, False),
    ("Malla Acma C-92 2,6 x 5 m", 29500, 38000, 18, False),
    ("Ladrillo fiscal cocido unidad", 320, 450, 400, False),
    ("Bloque hormigon 14x19x39 cm", 950, 1350, 250, False),
    ("Perfil metalcon estructural 60x38x6 m", 7400, 9600, 60, False),
    ("Adhesivo ceramico doble accion 25 kg", 5200, 6900, 40, False),
    ("Plancha yeso carton 10 mm 1,2x2,4 m", 6800, 8600, 50, False),
    ("Lana mineral aislante rollo 50 mm", 19500, 26000, 15, False),
    ("Alambre recocido N 18 rollo 5 kg", 10500, 13800, 18, False),
    ("Carretilla concretera 90 L rueda maciza", 48000, 62000, 6, False),
    ("Disco corte metal 4,5 pulgadas caja 10 un", 7900, 10800, 15, False),
    ("Silicona neutra transparente tubo 300 ml", 3900, 5400, 24, False),
    ("Cable electrico NYA 2,5 mm rollo 100 m", 36000, 48000, 8, False),
    ("Bisagra acero pomel 3,5 pulgadas par", 2400, 3500, 30, False),
    ("Esmalte sintetico gris galon", 18500, 24500, 14, False),
    ("Grava chancada 3/4 m3", 31000, 39000, 12, True),
]


PERFILES_DIFICIL: list[tuple[str, list[str]]] = [
    ("desenfoque_fuerte", ["desenfoque_fuerte", "rotacion", "jpeg"]),
    ("desenfoque_fuerte", ["desenfoque_fuerte", "sombra", "jpeg"]),
    ("desenfoque_fuerte", ["desenfoque_fuerte", "rotacion", "sombra", "jpeg"]),
    ("ancho_600px", ["ancho_600px", "rotacion", "jpeg"]),
    ("ancho_600px", ["ancho_600px", "sombra", "jpeg"]),
    ("perspectiva_celular", ["perspectiva_celular", "sombra", "jpeg"]),
    ("perspectiva_celular", ["perspectiva_celular", "jpeg"]),
    ("mancha_sobre_monto", ["mancha_monto", "rotacion", "jpeg"]),
    ("pliegue_sobre_monto", ["pliegue_monto", "rotacion", "jpeg"]),
    ("total_cortado_borde", ["total_cortado_borde", "jpeg"]),
]


def _cargar_fuente(nombres: list[str], tamano: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    carpeta_fuentes = Path(r"C:\Windows\Fonts")
    for nombre in nombres:
        ruta = carpeta_fuentes / nombre
        if ruta.exists():
            return ImageFont.truetype(str(ruta), size=tamano)
        try:
            return ImageFont.truetype(nombre, size=tamano)
        except OSError:
            continue
    return ImageFont.load_default()


def _fmt_clp(monto: int) -> str:
    return "$ " + f"{monto:,}".replace(",", ".")


def _fmt_num(monto: int) -> str:
    return f"{monto:,}".replace(",", ".")


def _fmt_cantidad(cantidad: float) -> str:
    if float(cantidad).is_integer():
        return str(int(cantidad))
    return f"{cantidad:.1f}".replace(".", ",")


def _formatear_fecha_impresa(fecha_iso: str, estilo: str) -> str:
    anio, mes, dia = (int(p) for p in fecha_iso.split("-"))
    if estilo == "slash":
        return f"{dia:02d}/{mes:02d}/{anio}"
    if estilo == "guion":
        return f"{dia:02d}-{mes:02d}-{anio}"
    if estilo == "texto":
        return f"{dia} de {MESES_NOMBRE[mes]} de {anio}"
    return fecha_iso


def _dibujar_timbre_pdf417(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    ancho: int,
    alto: int,
    rng: random.Random,
    color: tuple[int, int, int] = (20, 20, 20),
) -> None:
    """Dibuja un patron visual tipo timbre electronico SII (PDF417 sintetico)."""
    draw.rectangle([x, y, x + ancho, y + alto], outline=color, width=1)
    filas = 14
    cols = 42
    pad = 8
    celda_w = (ancho - 2 * pad) / cols
    celda_h = (alto - 2 * pad) / filas

    for f in range(filas):
        for c in range(cols):
            if c in (0, 2, cols - 1, cols - 3) or rng.random() < 0.48:
                x0 = int(x + pad + c * celda_w)
                y0 = int(y + pad + f * celda_h)
                x1 = int(x0 + max(1, celda_w - 1))
                y1 = int(y0 + max(1, celda_h - 1))
                draw.rectangle([x0, y0, x1, y1], fill=color)


def _recortar_texto(
    draw: ImageDraw.ImageDraw,
    texto: str,
    fuente: ImageFont.ImageFont,
    ancho_max: int,
) -> str:
    if draw.textlength(texto, font=fuente) <= ancho_max:
        return texto
    recortado = texto
    while len(recortado) > 5 and draw.textlength(recortado + "...", font=fuente) > ancho_max:
        recortado = recortado[:-1]
    return recortado + "..."


def _render_plantilla_clasica_sii(doc: dict, rng: random.Random) -> Image.Image:
    """Plantilla A: formato clasico SII con recuadro rojo superior derecho y tabla cuadriculada."""
    img = Image.new("RGB", (ANCHO_DOC, ALTO_DOC), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    f_titulo_emp = _cargar_fuente(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 30)
    f_sub = _cargar_fuente(["arial.ttf", "DejaVuSans.ttf"], 20)
    f_sii_bold = _cargar_fuente(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 24)
    f_sii_folio = _cargar_fuente(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 28)
    f_sec = _cargar_fuente(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 20)
    f_celda = _cargar_fuente(["arial.ttf", "DejaVuSans.ttf"], 20)
    f_celda_b = _cargar_fuente(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 21)
    f_peq = _cargar_fuente(["arial.ttf", "DejaVuSans.ttf"], 16)

    rojo = (188, 28, 28)
    negro = (22, 22, 26)
    gris = (90, 95, 105)
    borde = (60, 65, 75)
    fondo_th = (236, 239, 244)

    prov: ProveedorFicticio = doc["proveedor"]
    titulo_doc = (
        "GUIA DE DESPACHO ELECTRONICA"
        if doc["tipo_documento"] == "guia_despacho"
        else "FACTURA ELECTRONICA"
    )

    draw.text((70, 75), prov.razon_social.upper(), fill=negro, font=f_titulo_emp)
    draw.text((70, 122), f"Giro: {prov.giro}", fill=gris, font=f_sub)
    draw.text((70, 152), f"Casa Matriz: {prov.direccion}, {prov.comuna}", fill=gris, font=f_sub)
    draw.text((70, 182), f"Region del Biobio - Fono: {prov.telefono}", fill=gris, font=f_sub)

    rx0, ry0, rx1, ry1 = 760, 60, 1170, 245
    draw.rectangle([rx0, ry0, rx1, ry1], outline=rojo, width=4)
    draw.rectangle([rx0 + 6, ry0 + 6, rx1 - 6, ry1 - 6], outline=rojo, width=1)

    cx = (rx0 + rx1) // 2
    rut_emisor_imp = doc.get("rut_emisor_impreso", prov.rut_con_puntos)
    draw.text((cx, ry0 + 36), f"R.U.T.: {rut_emisor_imp}", fill=rojo, font=f_sii_bold, anchor="mm")
    if doc["tipo_documento"] == "guia_despacho":
        draw.text((cx, ry0 + 82), "GUIA DE DESPACHO", fill=rojo, font=f_sii_bold, anchor="mm")
        draw.text((cx, ry0 + 112), "ELECTRONICA", fill=rojo, font=f_sii_bold, anchor="mm")
    else:
        draw.text((cx, ry0 + 96), titulo_doc, fill=rojo, font=f_sii_bold, anchor="mm")
    draw.text((cx, ry0 + 154), f"N° {doc['folio']}", fill=rojo, font=f_sii_folio, anchor="mm")
    draw.text((cx, ry1 + 24), f"S.I.I. - {prov.oficina_sii}", fill=rojo, font=f_sec, anchor="mm")

    fecha_imp = _formatear_fecha_impresa(doc["fecha_emision"], "texto")
    draw.text((70, 265), f"Fecha de Emision: {fecha_imp}", fill=negro, font=f_celda_b)

    draw.rectangle([70, 310, 1170, 465], outline=borde, width=2)
    draw.text((90, 326), "SENOR(ES):", fill=gris, font=f_sec)
    draw.text((240, 326), RECEPTOR_INFO["razon_social"], fill=negro, font=f_celda_b)
    draw.text((780, 326), "R.U.T.:", fill=gris, font=f_sec)
    draw.text((870, 326), RECEPTOR_INFO["rut_con_puntos"], fill=negro, font=f_celda_b)

    draw.text((90, 366), "GIRO:", fill=gris, font=f_sec)
    draw.text((240, 366), RECEPTOR_INFO["giro"], fill=negro, font=f_celda)

    draw.text((90, 406), "DIRECCION:", fill=gris, font=f_sec)
    draw.text((240, 406), RECEPTOR_INFO["direccion"], fill=negro, font=f_celda)
    draw.text((780, 406), "COMUNA:", fill=gris, font=f_sec)
    draw.text((895, 406), RECEPTOR_INFO["comuna"], fill=negro, font=f_celda)

    if doc["tipo_documento"] == "guia_despacho":
        draw.text((70, 480), "Tipo de Traslado: Operacion constituye venta", fill=gris, font=f_sub)
    else:
        draw.text((70, 480), "Condicion de Pago: Credito 30 dias", fill=gris, font=f_sub)

    ty0 = 520
    ty_fin = 1140
    draw.rectangle([70, ty0, 1170, ty0 + 48], fill=fondo_th, outline=borde, width=2)
    draw.rectangle([70, ty0, 1170, ty_fin], outline=borde, width=2)

    cols_x = [70, 185, 765, 955, 1170]
    for cx_col in cols_x[1:-1]:
        draw.line([(cx_col, ty0), (cx_col, ty_fin)], fill=borde, width=1)

    draw.text((128, ty0 + 24), "CANT.", fill=negro, font=f_sec, anchor="mm")
    draw.text((475, ty0 + 24), "DESCRIPCION", fill=negro, font=f_sec, anchor="mm")
    draw.text((860, ty0 + 24), "P. UNITARIO", fill=negro, font=f_sec, anchor="mm")
    draw.text((1062, ty0 + 24), "VALOR", fill=negro, font=f_sec, anchor="mm")

    y_fila = ty0 + 68
    for item in doc["items"]:
        precio_unit = round(item["monto"] / item["cantidad"])
        desc = _recortar_texto(draw, item["descripcion"], f_celda, 550)
        draw.text((168, y_fila), _fmt_cantidad(item["cantidad"]), fill=negro, font=f_celda, anchor="rm")
        draw.text((202, y_fila), desc, fill=negro, font=f_celda, anchor="lm")
        draw.text((938, y_fila), _fmt_num(precio_unit), fill=negro, font=f_celda, anchor="rm")
        draw.text((1152, y_fila), _fmt_num(item["monto"]), fill=negro, font=f_celda, anchor="rm")
        draw.line([(70, y_fila + 32), (1170, y_fila + 32)], fill=(220, 224, 230), width=1)
        y_fila += 66

    _dibujar_timbre_pdf417(draw, 85, 1215, 420, 175, rng)
    draw.text((295, 1412), "Timbre Electronico SII", fill=gris, font=f_peq, anchor="mm")
    draw.text((295, 1435), "Res. 80 de 2014 - Verifique documento: www.sii.cl", fill=gris, font=f_peq, anchor="mm")

    tx0, ty_tot, tx1 = 740, 1215, 1170
    draw.rectangle([tx0, ty_tot, tx1, ty_tot + 185], outline=borde, width=2)
    draw.line([(tx0, ty_tot + 60), (tx1, ty_tot + 60)], fill=borde, width=1)
    draw.line([(tx0, ty_tot + 120), (tx1, ty_tot + 120)], fill=borde, width=2)

    draw.text((tx0 + 20, ty_tot + 30), "MONTO NETO", fill=gris, font=f_sec, anchor="lm")
    draw.text((tx1 - 20, ty_tot + 30), _fmt_clp(doc["neto"]), fill=negro, font=f_celda_b, anchor="rm")

    draw.text((tx0 + 20, ty_tot + 90), "I.V.A. 19%", fill=gris, font=f_sec, anchor="lm")
    draw.text((tx1 - 20, ty_tot + 90), _fmt_clp(doc["iva"]), fill=negro, font=f_celda_b, anchor="rm")

    draw.rectangle([tx0 + 1, ty_tot + 121, tx1 - 1, ty_tot + 184], fill=fondo_th)
    draw.text((tx0 + 20, ty_tot + 153), "TOTAL", fill=negro, font=f_sii_bold, anchor="lm")
    draw.text((tx1 - 20, ty_tot + 153), _fmt_clp(doc["total"]), fill=negro, font=f_sii_bold, anchor="rm")

    draw.rectangle([70, 1495, 1170, 1650], outline=borde, width=1)
    draw.text((90, 1515), "Nombre: _____________________________   R.U.T.: ___________________", fill=gris, font=f_sub)
    draw.text((90, 1560), "Fecha:  _____________________________   Recinto: __________________", fill=gris, font=f_sub)
    draw.text((90, 1605), "Firma:  _____________________________", fill=gris, font=f_sub)

    return img


def _render_plantilla_moderna_corporativa(doc: dict, rng: random.Random) -> Image.Image:
    """Plantilla B: diseno corporativo moderno con barra superior azul y tarjeta de totales."""
    img = Image.new("RGB", (ANCHO_DOC, ALTO_DOC), (252, 253, 255))
    draw = ImageDraw.Draw(img)

    f_emp = _cargar_fuente(["segoeuib.ttf", "calibrib.ttf", "arialbd.ttf"], 32)
    f_sub = _cargar_fuente(["segoeui.ttf", "calibri.ttf", "arial.ttf"], 20)
    f_sii = _cargar_fuente(["segoeuib.ttf", "arialbd.ttf"], 23)
    f_folio = _cargar_fuente(["segoeuib.ttf", "arialbd.ttf"], 28)
    f_sec = _cargar_fuente(["segoeuib.ttf", "arialbd.ttf"], 20)
    f_celda = _cargar_fuente(["segoeui.ttf", "calibri.ttf", "arial.ttf"], 21)
    f_celda_b = _cargar_fuente(["segoeuib.ttf", "calibrib.ttf", "arialbd.ttf"], 22)
    f_peq = _cargar_fuente(["segoeui.ttf", "arial.ttf"], 16)

    azul = (24, 58, 102)
    azul_claro = (236, 243, 251)
    rojo = (182, 34, 34)
    texto = (28, 34, 43)
    gris = (95, 104, 118)
    linea = (198, 208, 222)

    prov: ProveedorFicticio = doc["proveedor"]

    draw.rectangle([0, 0, ANCHO_DOC, 26], fill=azul)

    draw.text((70, 68), prov.razon_social, fill=azul, font=f_emp)
    draw.text((70, 118), prov.giro, fill=gris, font=f_sub)
    draw.text((70, 148), f"{prov.direccion} - {prov.comuna}, Biobio", fill=gris, font=f_sub)
    draw.text((70, 178), f"Contacto: {prov.telefono}", fill=gris, font=f_sub)

    rx0, ry0, rx1, ry1 = 765, 58, 1170, 238
    draw.rectangle([rx0, ry0, rx1, ry1], fill=(255, 255, 255), outline=rojo, width=4)
    cx = (rx0 + rx1) // 2
    rut_emisor_imp = doc.get("rut_emisor_impreso", prov.rut_con_puntos)
    draw.text((cx, ry0 + 34), f"R.U.T. {rut_emisor_imp}", fill=rojo, font=f_sii, anchor="mm")
    if doc["tipo_documento"] == "guia_despacho":
        draw.text((cx, ry0 + 78), "GUIA DE DESPACHO", fill=rojo, font=f_sii, anchor="mm")
        draw.text((cx, ry0 + 106), "ELECTRONICA", fill=rojo, font=f_sii, anchor="mm")
    else:
        draw.text((cx, ry0 + 92), "FACTURA ELECTRONICA", fill=rojo, font=f_sii, anchor="mm")
    draw.text((cx, ry0 + 148), f"N° {doc['folio']}", fill=rojo, font=f_folio, anchor="mm")
    draw.text((cx, ry1 + 22), f"S.I.I. - {prov.oficina_sii}", fill=rojo, font=f_sec, anchor="mm")

    draw.rectangle([70, 290, 1170, 470], fill=azul_claro, outline=linea, width=2)
    fecha_imp = _formatear_fecha_impresa(doc["fecha_emision"], "slash")

    draw.text((95, 310), "DATOS DEL RECEPTOR", fill=azul, font=f_sec)
    draw.text((830, 310), f"Fecha Emision: {fecha_imp}", fill=azul, font=f_celda_b)

    draw.text((95, 348), f"Razon Social: {RECEPTOR_INFO['razon_social']}", fill=texto, font=f_celda_b)
    draw.text((830, 348), f"RUT: {RECEPTOR_INFO['rut_con_puntos']}", fill=texto, font=f_celda_b)

    draw.text((95, 386), f"Giro: {RECEPTOR_INFO['giro']}", fill=texto, font=f_celda)
    draw.text(
        (95, 424),
        f"Direccion: {RECEPTOR_INFO['direccion']}, {RECEPTOR_INFO['comuna']}",
        fill=texto,
        font=f_celda,
    )

    ty0 = 515
    draw.rectangle([70, ty0, 1170, ty0 + 50], fill=azul)
    draw.text((95, ty0 + 25), "ITEM / DESCRIPCION", fill=(255, 255, 255), font=f_sec, anchor="lm")
    draw.text((735, ty0 + 25), "CANTIDAD", fill=(255, 255, 255), font=f_sec, anchor="rm")
    draw.text((945, ty0 + 25), "PRECIO UNIT.", fill=(255, 255, 255), font=f_sec, anchor="rm")
    draw.text((1145, ty0 + 25), "SUBTOTAL", fill=(255, 255, 255), font=f_sec, anchor="rm")

    y_fila = ty0 + 52
    for idx, item in enumerate(doc["items"]):
        if idx % 2 == 1:
            draw.rectangle([70, y_fila, 1170, y_fila + 66], fill=(244, 247, 252))
        precio_unit = round(item["monto"] / item["cantidad"])
        desc = _recortar_texto(draw, item["descripcion"], f_celda, 540)
        ym = y_fila + 33
        draw.text((95, ym), desc, fill=texto, font=f_celda, anchor="lm")
        draw.text((735, ym), _fmt_cantidad(item["cantidad"]), fill=texto, font=f_celda, anchor="rm")
        draw.text((945, ym), _fmt_clp(precio_unit), fill=texto, font=f_celda, anchor="rm")
        draw.text((1145, ym), _fmt_clp(item["monto"]), fill=texto, font=f_celda_b, anchor="rm")
        draw.line([(70, y_fila + 66), (1170, y_fila + 66)], fill=linea, width=1)
        y_fila += 66

    y_resumen = max(y_fila + 70, 1160)
    draw.line([(70, y_resumen - 25), (1170, y_resumen - 25)], fill=azul, width=2)

    _dibujar_timbre_pdf417(draw, 80, y_resumen, 410, 170, rng, color=(30, 38, 52))
    draw.text((285, y_resumen + 190), "Timbre Electronico SII - Documento Tributario", fill=gris, font=f_peq, anchor="mm")

    tx0, tx1 = 740, 1170
    draw.rectangle([tx0, y_resumen, tx1, y_resumen + 195], fill=(255, 255, 255), outline=linea, width=2)
    draw.text((tx0 + 24, y_resumen + 34), "Neto", fill=gris, font=f_celda, anchor="lm")
    draw.text((tx1 - 24, y_resumen + 34), _fmt_clp(doc["neto"]), fill=texto, font=f_celda_b, anchor="rm")

    draw.text((tx0 + 24, y_resumen + 84), "IVA (19%)", fill=gris, font=f_celda, anchor="lm")
    draw.text((tx1 - 24, y_resumen + 84), _fmt_clp(doc["iva"]), fill=texto, font=f_celda_b, anchor="rm")

    draw.rectangle([tx0, y_resumen + 124, tx1, y_resumen + 195], fill=azul)
    draw.text((tx0 + 24, y_resumen + 160), "TOTAL A PAGAR", fill=(255, 255, 255), font=f_sii, anchor="lm")
    draw.text((tx1 - 24, y_resumen + 160), _fmt_clp(doc["total"]), fill=(255, 255, 255), font=f_sii, anchor="rm")

    draw.text(
        (620, 1685),
        f"{prov.razon_social}  |  {prov.direccion}, {prov.comuna}",
        fill=gris,
        font=f_peq,
        anchor="mm",
    )

    return img


def _render_plantilla_compacta_bodega(doc: dict, rng: random.Random) -> Image.Image:
    """Plantilla C: estilo monocromo compacto de impresion laser/matricial de bodega."""
    img = Image.new("RGB", (ANCHO_DOC, ALTO_DOC), (250, 249, 245))
    draw = ImageDraw.Draw(img)

    f_emp = _cargar_fuente(["consolab.ttf", "courbd.ttf", "arialbd.ttf"], 28)
    f_mono = _cargar_fuente(["consola.ttf", "cour.ttf", "arial.ttf"], 20)
    f_mono_b = _cargar_fuente(["consolab.ttf", "courbd.ttf", "arialbd.ttf"], 22)
    f_folio = _cargar_fuente(["consolab.ttf", "courbd.ttf", "arialbd.ttf"], 26)
    f_peq = _cargar_fuente(["consola.ttf", "cour.ttf", "arial.ttf"], 16)

    tinta = (25, 25, 25)
    gris = (75, 75, 75)

    prov: ProveedorFicticio = doc["proveedor"]
    tipo_txt = (
        "GUIA DE DESPACHO ELECTRONICA"
        if doc["tipo_documento"] == "guia_despacho"
        else "FACTURA ELECTRONICA"
    )

    draw.rectangle([55, 55, 1185, 1695], outline=tinta, width=2)

    draw.text((85, 85), prov.razon_social.upper(), fill=tinta, font=f_emp)
    draw.text((85, 130), prov.giro, fill=gris, font=f_mono)
    draw.text((85, 160), f"{prov.direccion}, {prov.comuna}", fill=gris, font=f_mono)
    draw.text((85, 190), f"Fono: {prov.telefono}", fill=gris, font=f_mono)

    rx0, ry0, rx1, ry1 = 760, 75, 1155, 245
    draw.rectangle([rx0, ry0, rx1, ry1], outline=tinta, width=4)
    cx = (rx0 + rx1) // 2
    rut_emisor_imp = doc.get("rut_emisor_impreso", prov.rut_con_puntos)
    draw.text((cx, ry0 + 34), f"RUT: {rut_emisor_imp}", fill=tinta, font=f_mono_b, anchor="mm")
    if doc["tipo_documento"] == "guia_despacho":
        draw.text((cx, ry0 + 78), "GUIA DE DESPACHO", fill=tinta, font=f_mono_b, anchor="mm")
        draw.text((cx, ry0 + 106), "ELECTRONICA", fill=tinta, font=f_mono_b, anchor="mm")
    else:
        draw.text((cx, ry0 + 92), tipo_txt, fill=tinta, font=f_mono_b, anchor="mm")
    draw.text((cx, ry0 + 144), f"FOLIO N° {doc['folio']}", fill=tinta, font=f_folio, anchor="mm")
    draw.text((cx, ry1 + 22), f"S.I.I. - {prov.oficina_sii}", fill=tinta, font=f_mono_b, anchor="mm")

    draw.line([(80, 290), (1160, 290)], fill=tinta, width=2)
    draw.line([(80, 296), (1160, 296)], fill=tinta, width=1)

    fecha_imp = _formatear_fecha_impresa(doc["fecha_emision"], "guion")
    draw.text((85, 318), f"FECHA EMISION : {fecha_imp}", fill=tinta, font=f_mono_b)
    draw.text((85, 354), f"SEÑORES       : {RECEPTOR_INFO['razon_social']}", fill=tinta, font=f_mono_b)
    draw.text((85, 390), f"RUT RECEPTOR  : {RECEPTOR_INFO['rut_con_puntos']}", fill=tinta, font=f_mono_b)
    draw.text((85, 426), f"DIRECCION     : {RECEPTOR_INFO['direccion']}, {RECEPTOR_INFO['comuna']}", fill=tinta, font=f_mono)
    draw.text((85, 462), f"GIRO          : {RECEPTOR_INFO['giro']}", fill=gris, font=f_mono)

    ty0 = 520
    draw.line([(80, ty0), (1160, ty0)], fill=tinta, width=2)
    draw.text((90, ty0 + 22), "CANT", fill=tinta, font=f_mono_b, anchor="lm")
    draw.text((205, ty0 + 22), "DETALLE", fill=tinta, font=f_mono_b, anchor="lm")
    draw.text((930, ty0 + 22), "P.UNIT", fill=tinta, font=f_mono_b, anchor="rm")
    draw.text((1145, ty0 + 22), "MONTO", fill=tinta, font=f_mono_b, anchor="rm")
    draw.line([(80, ty0 + 44), (1160, ty0 + 44)], fill=tinta, width=2)

    y_fila = ty0 + 78
    for item in doc["items"]:
        precio_unit = round(item["monto"] / item["cantidad"])
        desc = _recortar_texto(draw, item["descripcion"], f_mono, 570)
        draw.text((165, y_fila), _fmt_cantidad(item["cantidad"]), fill=tinta, font=f_mono, anchor="rm")
        draw.text((205, y_fila), desc, fill=tinta, font=f_mono, anchor="lm")
        draw.text((930, y_fila), _fmt_num(precio_unit), fill=tinta, font=f_mono, anchor="rm")
        draw.text((1145, y_fila), _fmt_num(item["monto"]), fill=tinta, font=f_mono_b, anchor="rm")
        y_fila += 64

    y_sep = max(y_fila + 60, 1130)
    draw.line([(80, y_sep), (1160, y_sep)], fill=tinta, width=2)

    ty_tot = y_sep + 35
    draw.text((740, ty_tot), "NETO     :", fill=tinta, font=f_mono_b)
    draw.text((1145, ty_tot), _fmt_clp(doc["neto"]), fill=tinta, font=f_mono_b, anchor="ra")

    draw.text((740, ty_tot + 46), "IVA 19%  :", fill=tinta, font=f_mono_b)
    draw.text((1145, ty_tot + 46), _fmt_clp(doc["iva"]), fill=tinta, font=f_mono_b, anchor="ra")

    draw.line([(735, ty_tot + 88), (1150, ty_tot + 88)], fill=tinta, width=2)
    draw.text((740, ty_tot + 102), "TOTAL    :", fill=tinta, font=f_folio)
    draw.text((1145, ty_tot + 102), _fmt_clp(doc["total"]), fill=tinta, font=f_folio, anchor="ra")
    draw.line([(735, ty_tot + 144), (1150, ty_tot + 144)], fill=tinta, width=3)

    _dibujar_timbre_pdf417(draw, 95, ty_tot - 5, 420, 165, rng, color=tinta)
    draw.text((305, ty_tot + 180), "Timbre Electronico SII - www.sii.cl", fill=gris, font=f_peq, anchor="mm")

    draw.text((85, 1615), "RECIBIDO CONFORME: ___________________________   FECHA: ____________", fill=gris, font=f_mono)

    return img


def _aplicar_sombra(img: Image.Image, rng: random.Random) -> Image.Image:
    """Aplica una sombra suave diagonal simulando iluminacion irregular de foto."""
    w, h = img.size
    intensidad = rng.uniform(0.18, 0.34)
    esquina = rng.choice(["tl", "tr", "bl", "br"])

    mw, mh = 120, 170
    mascara = Image.new("L", (mw, mh), 0)
    pixeles = mascara.load()

    for y in range(mh):
        ny = y / (mh - 1)
        for x in range(mw):
            nx = x / (mw - 1)
            if esquina == "tl":
                dist = math.hypot(nx, ny)
            elif esquina == "tr":
                dist = math.hypot(1.0 - nx, ny)
            elif esquina == "bl":
                dist = math.hypot(nx, 1.0 - ny)
            else:
                dist = math.hypot(1.0 - nx, 1.0 - ny)

            factor = max(0.0, 1.0 - dist / 1.05)
            alpha = int(255 * intensidad * (factor ** 1.6))
            pixeles[x, y] = min(255, max(0, alpha))

    mascara_full = mascara.resize((w, h), Image.Resampling.BILINEAR)
    sombra = Image.new("RGB", (w, h), (35, 32, 28))
    return Image.composite(sombra, img, mascara_full)


def _aplicar_rotacion(img: Image.Image, rng: random.Random) -> Image.Image:
    """Aplica rotacion leve con margen de superficie de mesa/escaner."""
    angulo = rng.choice([-1, 1]) * rng.uniform(1.0, 3.2)
    fondo = (rng.randint(218, 232), rng.randint(215, 228), rng.randint(210, 222))
    margen = 36
    lienzo = Image.new("RGB", (img.width + 2 * margen, img.height + 2 * margen), fondo)
    lienzo.paste(img, (margen, margen))
    return lienzo.rotate(
        angulo,
        resample=Image.Resampling.BICUBIC,
        expand=False,
        fillcolor=fondo,
    )


def _resolver_sistema_lineal(matriz: list[list[float]], vector: list[float]) -> list[float]:
    """Resuelve un sistema lineal Ax = b por eliminacion gaussiana con pivoteo parcial."""
    n = len(vector)
    a = [fila[:] + [vector[i]] for i, fila in enumerate(matriz)]

    for col in range(n):
        pivote = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivote] = a[pivote], a[col]
        diag = a[col][col]
        for j in range(col, n + 1):
            a[col][j] /= diag
        for r in range(n):
            if r != col:
                factor = a[r][col]
                for j in range(col, n + 1):
                    a[r][j] -= factor * a[col][j]

    return [a[i][n] for i in range(n)]


def _coeficientes_perspectiva(
    origen: list[tuple[float, float]],
    destino: list[tuple[float, float]],
) -> tuple[float, ...]:
    """Calcula coeficientes de Image.Transform.PERSPECTIVE (mapeo destino -> origen)."""
    matriz: list[list[float]] = []
    vector: list[float] = []
    for (x_src, y_src), (x_dst, y_dst) in zip(origen, destino):
        matriz.append([x_dst, y_dst, 1.0, 0.0, 0.0, 0.0, -x_src * x_dst, -x_src * y_dst])
        vector.append(x_src)
        matriz.append([0.0, 0.0, 0.0, x_dst, y_dst, 1.0, -y_src * x_dst, -y_src * y_dst])
        vector.append(y_src)
    return tuple(_resolver_sistema_lineal(matriz, vector))


def _crear_fondo_mesa(ancho: int, alto: int, rng: random.Random) -> Image.Image:
    """Genera un fondo de mesa de madera/melamina sintetico para fotos de celular."""
    base_r = rng.randint(135, 165)
    base_g = rng.randint(110, 138)
    base_b = rng.randint(86, 112)
    mesa = Image.new("RGB", (ancho, alto), (base_r, base_g, base_b))
    draw = ImageDraw.Draw(mesa)
    for y in range(0, alto, 6):
        delta = rng.randint(-10, 10)
        color = (
            max(0, min(255, base_r + delta)),
            max(0, min(255, base_g + delta)),
            max(0, min(255, base_b + delta)),
        )
        draw.line([(0, y), (ancho, y)], fill=color, width=rng.randint(2, 5))
    return mesa.filter(ImageFilter.GaussianBlur(radius=1.8))


def _aplicar_perspectiva_celular(img: Image.Image, rng: random.Random) -> Image.Image:
    """Simula una foto de celular tomada en angulo (trapecio sobre fondo de mesa)."""
    w, h = img.size
    out_w, out_h = 1380, 1880
    mesa = _crear_fondo_mesa(out_w, out_h, rng)

    inclinacion_izq = rng.choice([True, False])
    despl_sup = rng.randint(130, 175)
    despl_lat = rng.randint(20, 45) * (1 if inclinacion_izq else -1)

    dst_quad = [
        (float(despl_sup + despl_lat), 95.0),
        (float(out_w - despl_sup + despl_lat), 120.0),
        (float(out_w - 65), float(out_h - 85)),
        (float(65), float(out_h - 110)),
    ]
    src_quad = [
        (0.0, 0.0),
        (float(w), 0.0),
        (float(w), float(h)),
        (0.0, float(h)),
    ]

    # Sombra proyectada de la hoja sobre la mesa
    sombra_mask = Image.new("L", (out_w, out_h), 0)
    draw_s = ImageDraw.Draw(sombra_mask)
    quad_sombra = [(x + 14, y + 18) for x, y in dst_quad]
    draw_s.polygon(quad_sombra, fill=140)
    sombra_mask = sombra_mask.filter(ImageFilter.GaussianBlur(radius=14))
    mesa = Image.composite(Image.new("RGB", (out_w, out_h), (30, 24, 18)), mesa, sombra_mask)

    coefs = _coeficientes_perspectiva(src_quad, dst_quad)
    hoja_rgba = img.convert("RGBA")
    hoja_warped = hoja_rgba.transform(
        (out_w, out_h),
        Image.Transform.PERSPECTIVE,
        coefs,
        resample=Image.Resampling.BICUBIC,
    )

    mesa_rgba = mesa.convert("RGBA")
    mesa_rgba.alpha_composite(hoja_warped)
    return mesa_rgba.convert("RGB")


def _aplicar_mancha_sobre_monto(img: Image.Image, rng: random.Random) -> Image.Image:
    """Superpone una mancha traslucida (cafe/grasa) sobre la zona de montos totales."""
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    cx = rng.randint(920, 1060)
    cy = rng.randint(1245, 1345)
    rx = rng.randint(110, 145)
    ry = rng.randint(65, 90)

    # Cuerpo traslucido de la mancha (deja legibles los digitos debajo)
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(132, 92, 52, 72))
    draw.ellipse(
        [cx - rx + 18, cy - ry + 12, cx + rx - 24, cy + ry - 14],
        fill=(148, 108, 66, 52),
    )
    # Borde anular caracteristico de mancha seca
    draw.ellipse(
        [cx - rx, cy - ry, cx + rx, cy + ry],
        outline=(110, 72, 36, 115),
        width=7,
    )
    # Pequeñas salpicaduras cercanas
    for _ in range(4):
        sx = cx + rng.randint(-rx - 40, rx + 35)
        sy = cy + rng.randint(-ry - 35, ry + 35)
        sr = rng.randint(8, 20)
        draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(125, 86, 48, 82))

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=3.5))
    base.alpha_composite(overlay)
    return base.convert("RGB")


def _aplicar_pliegue_sobre_monto(img: Image.Image, rng: random.Random) -> Image.Image:
    """Dibuja un pliegue de papel doblado cruzando la zona de totales."""
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    y_izq = rng.randint(1210, 1290)
    y_der = y_izq + rng.randint(35, 95)

    # Banda de sombra bajo el doblez y brillo sutil sobre el lomo
    for offset, alpha in [
        (-16, 20),
        (-10, 38),
        (-5, 62),
        (0, 88),
        (5, 58),
        (12, 32),
        (20, 16),
    ]:
        draw.line(
            [(0, y_izq + offset), (base.width, y_der + offset)],
            fill=(45, 42, 38, alpha),
            width=6,
        )
    draw.line(
        [(0, y_izq - 3), (base.width, y_der - 3)],
        fill=(255, 255, 255, 95),
        width=3,
    )

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=2.5))
    base.alpha_composite(overlay)
    return base.convert("RGB")


def _aplicar_total_cortado_en_borde(img: Image.Image, plantilla: str) -> Image.Image:
    """Recorta el encuadre cerca del borde inferior para cortar parcialmente el total."""
    w, h = img.size
    # Coordenada y aproximada de la linea del TOTAL segun plantilla (deja visible ~75-80 % de los digitos)
    if plantilla == "clasica_sii":
        y_corte = 1372
    elif plantilla == "moderna_corporativa":
        y_corte = 1323
    else:
        y_corte = 1285

    y_corte = min(h, y_corte)
    recortada = img.crop((20, 15, w - 18, y_corte))
    return recortada


def _aplicar_degradaciones(
    img: Image.Image,
    degradaciones: list[str],
    rng: random.Random,
    plantilla: str = "clasica_sii",
) -> tuple[Image.Image, int]:
    """Aplica el conjunto de degradaciones indicado y devuelve (imagen, calidad_jpeg)."""
    resultado = img.copy()
    calidad_jpeg = 88

    if "mancha_monto" in degradaciones:
        resultado = _aplicar_mancha_sobre_monto(resultado, rng)

    if "pliegue_monto" in degradaciones:
        resultado = _aplicar_pliegue_sobre_monto(resultado, rng)

    if "total_cortado_borde" in degradaciones:
        resultado = _aplicar_total_cortado_en_borde(resultado, plantilla)

    if "sombra" in degradaciones:
        resultado = _aplicar_sombra(resultado, rng)

    if "perspectiva_celular" in degradaciones:
        resultado = _aplicar_perspectiva_celular(resultado, rng)
    elif "rotacion" in degradaciones:
        resultado = _aplicar_rotacion(resultado, rng)

    if "ancho_600px" in degradaciones:
        nuevo_ancho = 600
        nuevo_alto = round(resultado.height * (nuevo_ancho / resultado.width))
        resultado = resultado.resize((nuevo_ancho, nuevo_alto), Image.Resampling.BILINEAR)
    elif "baja_resolucion" in degradaciones:
        escala = rng.uniform(0.62, 0.74)
        w_bajo = int(resultado.width * escala)
        h_bajo = int(resultado.height * escala)
        resultado = resultado.resize((w_bajo, h_bajo), Image.Resampling.BILINEAR)
        resultado = resultado.resize(img.size, Image.Resampling.BILINEAR)

    if "desenfoque_fuerte" in degradaciones:
        radio = rng.uniform(1.55, 1.85)
        resultado = resultado.filter(ImageFilter.GaussianBlur(radius=radio))
    elif "desenfoque" in degradaciones:
        radio = rng.uniform(0.55, 0.95)
        resultado = resultado.filter(ImageFilter.GaussianBlur(radius=radio))

    if "jpeg" in degradaciones:
        calidad_jpeg = rng.randint(52, 74)
        buf = io.BytesIO()
        resultado.save(buf, format="JPEG", quality=calidad_jpeg)
        buf.seek(0)
        resultado = Image.open(buf).convert("RGB")

    return resultado, calidad_jpeg


def _seleccionar_degradaciones(indice: int, es_pdf: bool, rng: random.Random) -> list[str]:
    """Asigna perfiles realistas de degradacion sin destruir la legibilidad."""
    if es_pdf:
        perfiles_pdf = [
            ["rotacion", "jpeg"],
            ["rotacion", "desenfoque"],
            ["sombra", "rotacion"],
            ["baja_resolucion", "jpeg"],
        ]
        return perfiles_pdf[indice % len(perfiles_pdf)]

    perfiles_foto = [
        ["rotacion", "sombra", "jpeg"],
        ["rotacion", "jpeg"],
        ["sombra", "desenfoque", "jpeg"],
        ["baja_resolucion", "jpeg"],
        ["rotacion", "baja_resolucion"],
        ["sombra", "jpeg"],
        ["desenfoque", "jpeg"],
        ["rotacion", "sombra"],
    ]
    perfil = list(perfiles_foto[indice % len(perfiles_foto)])
    if rng.random() < 0.15 and "sombra" not in perfil:
        perfil.append("sombra")
    return perfil


def _generar_datos_documento(
    indice_global: int,
    es_pdf: bool,
    rng: random.Random,
    folios_usados: set[str],
    degradaciones_fijas: list[str] | None = None,
    categoria_dificil: str | None = None,
    proveedor_override: ProveedorFicticio | None = None,
) -> dict:
    proveedor = proveedor_override or PROVEEDORES[(indice_global - 1) % len(PROVEEDORES)]
    tipo_documento = "guia_despacho" if indice_global % 2 == 1 else "factura"

    while True:
        folio = str(rng.randint(1200, 98500))
        if folio not in folios_usados:
            folios_usados.add(folio)
            break

    fecha_base = date(2026, 1, 5)
    fecha_emision = (fecha_base + timedelta(days=rng.randint(0, 330))).isoformat()

    n_items = rng.randint(1, 6)
    seleccion = rng.sample(CATALOGO_ITEMS, k=n_items)
    items: list[dict] = []
    for desc, pmin, pmax, cmax, permite_decimal in seleccion:
        precio_unit = rng.randrange(pmin, pmax + 1, 50) if (pmax - pmin) >= 100 else rng.randint(pmin, pmax)
        if permite_decimal and rng.random() < 0.45:
            cantidad = round(rng.choice([1.5, 2.5, 3.5, 4.5, 6.5, 8.5]), 1)
        else:
            cantidad = float(rng.randint(1, min(cmax, 40)))
        monto = round(cantidad * precio_unit)
        items.append(
            {
                "descripcion": desc,
                "cantidad": cantidad,
                "monto": monto,
            }
        )

    neto = sum(i["monto"] for i in items)
    iva = round(neto * 0.19)
    total = neto + iva

    degradaciones = (
        list(degradaciones_fijas)
        if degradaciones_fijas is not None
        else _seleccionar_degradaciones(indice_global, es_pdf, rng)
    )
    extension = "pdf" if es_pdf else "jpg"
    nombre_archivo = f"doc_{indice_global:03d}.{extension}"

    datos = {
        "indice": indice_global,
        "archivo": nombre_archivo,
        "formato": extension,
        "plantilla": proveedor.plantilla,
        "degradaciones": degradaciones,
        "proveedor": proveedor,
        "tipo_documento": tipo_documento,
        "rut_emisor": proveedor.rut_normalizado,
        "razon_social_emisor": proveedor.razon_social,
        "folio": folio,
        "fecha_emision": fecha_emision,
        "rut_receptor": RECEPTOR_INFO["rut_normalizado"],
        "items": items,
        "neto": neto,
        "iva": iva,
        "total": total,
    }
    if categoria_dificil:
        datos["categoria_dificil"] = categoria_dificil
    return datos


def _renderizar_documento(doc: dict, rng: random.Random) -> Image.Image:
    plantilla = doc["plantilla"]
    if plantilla == "clasica_sii":
        return _render_plantilla_clasica_sii(doc, rng)
    if plantilla == "moderna_corporativa":
        return _render_plantilla_moderna_corporativa(doc, rng)
    return _render_plantilla_compacta_bodega(doc, rng)


def _registro_clave(doc: dict) -> dict:
    registro = {
        "archivo": doc["archivo"],
        "formato": doc["formato"],
        "plantilla": doc["plantilla"],
        "degradaciones": doc["degradaciones"],
        "tipo_documento": doc["tipo_documento"],
        "rut_emisor": doc["rut_emisor"],
        "razon_social_emisor": doc["razon_social_emisor"],
        "folio": doc["folio"],
        "fecha_emision": doc["fecha_emision"],
        "rut_receptor": doc["rut_receptor"],
        "items": doc["items"],
        "neto": doc["neto"],
        "iva": doc["iva"],
        "total": doc["total"],
    }
    if "categoria_dificil" in doc:
        registro["categoria_dificil"] = doc["categoria_dificil"]
    return registro


def _guardar_clave(carpeta: Path, conjunto: str, semilla: int, registros: list[dict]) -> None:
    (carpeta / "clave.json").write_text(
        json.dumps(
            {
                "semilla": semilla,
                "conjunto": conjunto,
                "total_documentos": len(registros),
                "documentos": registros,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _construir_xml_dte(doc: dict) -> str:
    """Construye un XML de DTE estilo SII coherente con un documento sintetico."""
    prov: ProveedorFicticio = doc["proveedor"]
    tipo_dte = "52" if doc["tipo_documento"] == "guia_despacho" else "33"

    dte = ET.Element("DTE", version="1.0", xmlns="http://www.sii.cl/SiiDte")
    nodo_doc = ET.SubElement(dte, "Documento", ID=f"DTE_{tipo_dte}_{doc['folio']}")

    encabezado = ET.SubElement(nodo_doc, "Encabezado")

    id_doc = ET.SubElement(encabezado, "IdDoc")
    ET.SubElement(id_doc, "TipoDTE").text = tipo_dte
    ET.SubElement(id_doc, "Folio").text = str(doc["folio"])
    ET.SubElement(id_doc, "FchEmis").text = str(doc["fecha_emision"])
    if tipo_dte == "52":
        ET.SubElement(id_doc, "IndTraslado").text = "1"

    emisor = ET.SubElement(encabezado, "Emisor")
    ET.SubElement(emisor, "RUTEmisor").text = doc["rut_emisor"]
    ET.SubElement(emisor, "RznSoc").text = prov.razon_social
    ET.SubElement(emisor, "GiroEmis").text = prov.giro
    ET.SubElement(emisor, "DirOrigen").text = prov.direccion
    ET.SubElement(emisor, "CmnaOrigen").text = prov.comuna

    receptor = ET.SubElement(encabezado, "Receptor")
    ET.SubElement(receptor, "RUTRecep").text = doc["rut_receptor"]
    ET.SubElement(receptor, "RznSocRecep").text = RECEPTOR_INFO["razon_social"]
    ET.SubElement(receptor, "GiroRecep").text = RECEPTOR_INFO["giro"]
    ET.SubElement(receptor, "DirRecep").text = RECEPTOR_INFO["direccion"]
    ET.SubElement(receptor, "CmnaRecep").text = RECEPTOR_INFO["comuna"]

    totales = ET.SubElement(encabezado, "Totales")
    ET.SubElement(totales, "MntNeto").text = str(doc["neto"])
    ET.SubElement(totales, "TasaIVA").text = "19"
    ET.SubElement(totales, "IVA").text = str(doc["iva"])
    ET.SubElement(totales, "MntTotal").text = str(doc["total"])

    for nro, item in enumerate(doc["items"], start=1):
        det = ET.SubElement(nodo_doc, "Detalle")
        ET.SubElement(det, "NroLinDet").text = str(nro)
        ET.SubElement(det, "NmbItem").text = item["descripcion"]
        cant_val = item["cantidad"]
        ET.SubElement(det, "QtyItem").text = (
            str(int(cant_val)) if float(cant_val).is_integer() else f"{cant_val:.1f}"
        )
        ET.SubElement(det, "PrcItem").text = str(round(item["monto"] / cant_val))
        ET.SubElement(det, "MontoItem").text = str(item["monto"])

    ET.indent(dte, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        dte, encoding="unicode"
    )


def _generar_documentos_demo(dir_demo: Path, rng: random.Random) -> list[dict]:
    """Genera 3 documentos de demostracion con errores impresos del proveedor para activar P3b."""
    dir_demo.mkdir(parents=True, exist_ok=True)
    for viejo in dir_demo.glob("demo_*.jpg"):
        viejo.unlink()

    casos_demo: list[dict] = [
        {
            "archivo": "demo_01_total_erroneo.jpg",
            "formato": "jpg",
            "proveedor": PROVEEDORES[0],  # Aridos y Maderas Quilleco Ltda. (clasica_sii)
            "plantilla": PROVEEDORES[0].plantilla,
            "degradaciones": ["rotacion", "sombra", "jpeg"],
            "tipo_documento": "guia_despacho",
            "rut_emisor": PROVEEDORES[0].rut_normalizado,
            "rut_emisor_impreso": PROVEEDORES[0].rut_con_puntos,
            "razon_social_emisor": PROVEEDORES[0].razon_social,
            "folio": "18452",
            "fecha_emision": "2026-11-24",
            "rut_receptor": RECEPTOR_INFO["rut_normalizado"],
            "items": [
                {"descripcion": "Pino dimensionado 2x4x3,2 m", "cantidad": 120.0, "monto": 372000},
                {"descripcion": "Arena gruesa lavada m3", "cantidad": 6.0, "monto": 168000},
                {"descripcion": "Plancha OSB estructural 11,1 mm", "cantidad": 40.0, "monto": 708000},
            ],
            "neto": 1248000,
            "iva": 237120,
            "total": 1465120,  # Error del proveedor: deberia ser 1485120
            "error_intencional": {
                "regla_esperada": "neto_mas_iva_igual_total",
                "campo_afectado": "total",
                "valor_impreso": 1465120,
                "valor_sugerido_esperado": 1485120,
            },
        },
        {
            "archivo": "demo_02_iva_erroneo.jpg",
            "formato": "jpg",
            "proveedor": PROVEEDORES[1],  # Ferreteria Industrial Biobio SpA (moderna_corporativa)
            "plantilla": PROVEEDORES[1].plantilla,
            "degradaciones": ["rotacion", "jpeg"],
            "tipo_documento": "factura",
            "rut_emisor": PROVEEDORES[1].rut_normalizado,
            "rut_emisor_impreso": PROVEEDORES[1].rut_con_puntos,
            "razon_social_emisor": PROVEEDORES[1].razon_social,
            "folio": "30914",
            "fecha_emision": "2026-11-25",
            "rut_receptor": RECEPTOR_INFO["rut_normalizado"],
            "items": [
                {"descripcion": "Cemento Portland especial saco 25 kg", "cantidad": 50.0, "monto": 225000},
                {"descripcion": "Fierro estriado A630 10 mm x 6 m", "cantidad": 45.0, "monto": 275000},
            ],
            "neto": 500000,
            "iva": 85000,  # Error del proveedor: 19 % de 500000 es 95000
            "total": 585000,
            "error_intencional": {
                "regla_esperada": "iva_19_porciento",
                "campo_afectado": "iva",
                "valor_impreso": 85000,
                "valor_sugerido_esperado": 95000,
            },
        },
        {
            "archivo": "demo_03_rut_invalido.jpg",
            "formato": "jpg",
            "proveedor": PROVEEDORES[2],  # Distribuidora Constructora Laja S.A. (compacta_bodega)
            "plantilla": PROVEEDORES[2].plantilla,
            "degradaciones": ["sombra", "jpeg"],
            "tipo_documento": "guia_despacho",
            "rut_emisor": "77234560-9",  # Error del proveedor: DV correcto es 7 (77234560-7)
            "rut_emisor_impreso": "77.234.560-9",
            "razon_social_emisor": PROVEEDORES[2].razon_social,
            "folio": "41208",
            "fecha_emision": "2026-11-26",
            "rut_receptor": RECEPTOR_INFO["rut_normalizado"],
            "items": [
                {"descripcion": "Pintura latex blanco tineta 5 galones", "cantidad": 8.0, "monto": 320000},
                {"descripcion": "Clavos corrientes 3 pulgadas bolsa 5 kg", "cantidad": 10.0, "monto": 100000},
            ],
            "neto": 420000,
            "iva": 79800,
            "total": 499800,
            "error_intencional": {
                "regla_esperada": "rut_modulo_11",
                "campo_afectado": "rut_emisor",
                "valor_impreso": "77234560-9",
                "valor_sugerido_esperado": "77234560-7",
            },
        },
    ]

    registros: list[dict] = []
    for doc in casos_demo:
        img_limpia = _renderizar_documento(doc, rng)
        img_final, calidad = _aplicar_degradaciones(
            img_limpia,
            doc["degradaciones"],
            rng,
            plantilla=doc["plantilla"],
        )
        img_final.save(dir_demo / doc["archivo"], format="JPEG", quality=calidad)
        reg = _registro_clave(doc)
        reg["error_intencional"] = doc["error_intencional"]
        registros.append(reg)

    return registros


def generar_dataset(
    dir_salida: Path,
    semilla: int = SEMILLA_DEFECTO,
    cantidad_base: int = 20,
    cantidad_prueba: int = 30,
) -> dict[str, int]:
    """Genera los conjuntos base/, prueba/, dificil/ y 5 XML de ejemplo en xml/."""
    rng = random.Random(semilla)
    folios_usados: set[str] = set()

    # 8 documentos exportados como PDF: 3 en base y 5 en prueba
    indices_pdf = {5, 11, 18, 24, 30, 36, 42, 48}

    dir_base = dir_salida / "base"
    dir_prueba = dir_salida / "prueba"
    dir_dificil = dir_salida / "dificil"
    dir_xml = dir_salida / "xml"
    for carpeta in (dir_base, dir_prueba, dir_dificil, dir_xml):
        carpeta.mkdir(parents=True, exist_ok=True)
        for viejo in carpeta.glob("doc_*.*"):
            viejo.unlink()
        for viejo in carpeta.glob("dte_*.xml"):
            viejo.unlink()

    claves_base: list[dict] = []
    claves_prueba: list[dict] = []
    claves_dificil: list[dict] = []
    claves_xml: list[dict] = []
    docs_para_xml: list[dict] = []

    total_estandar = cantidad_base + cantidad_prueba
    pdfs_generados = 0

    for indice in range(1, total_estandar + 1):
        es_base = indice <= cantidad_base
        carpeta = dir_base if es_base else dir_prueba
        es_pdf = indice in indices_pdf

        doc = _generar_datos_documento(indice, es_pdf, rng, folios_usados)
        img_limpia = _renderizar_documento(doc, rng)
        img_final, calidad_jpeg = _aplicar_degradaciones(
            img_limpia,
            doc["degradaciones"],
            rng,
            plantilla=doc["plantilla"],
        )

        ruta_archivo = carpeta / doc["archivo"]
        if es_pdf:
            img_final.save(ruta_archivo, format="PDF", resolution=150.0)
            pdfs_generados += 1
        else:
            img_final.save(ruta_archivo, format="JPEG", quality=calidad_jpeg)

        registro = _registro_clave(doc)
        if es_base:
            claves_base.append(registro)
        else:
            claves_prueba.append(registro)
            if len(docs_para_xml) < 5:
                docs_para_xml.append(doc)

    # 5 XML de ejemplo en data/xml/ coherentes con los 5 primeros documentos de prueba/
    for idx_xml, doc_orig in enumerate(docs_para_xml, start=1):
        nombre_xml = f"dte_{idx_xml:03d}.xml"
        (dir_xml / nombre_xml).write_text(_construir_xml_dte(doc_orig), encoding="utf-8")
        reg_xml = _registro_clave(doc_orig)
        reg_xml["archivo"] = nombre_xml
        reg_xml["formato"] = "xml"
        reg_xml["documento_origen"] = doc_orig["archivo"]
        claves_xml.append(reg_xml)

    # Subconjunto dificil: 10 documentos nuevos con degradaciones exigentes pero legibles
    for offset, (categoria, degrads) in enumerate(PERFILES_DIFICIL, start=1):
        indice = total_estandar + offset
        # Para el caso total_cortado_borde usamos plantilla clasica_sii para un corte preciso y limpio
        prov_override = PROVEEDORES[0] if categoria == "total_cortado_borde" else None
        doc = _generar_datos_documento(
            indice_global=indice,
            es_pdf=False,
            rng=rng,
            folios_usados=folios_usados,
            degradaciones_fijas=degrads,
            categoria_dificil=categoria,
            proveedor_override=prov_override,
        )
        img_limpia = _renderizar_documento(doc, rng)
        img_final, calidad_jpeg = _aplicar_degradaciones(
            img_limpia,
            doc["degradaciones"],
            rng,
            plantilla=doc["plantilla"],
        )
        ruta_archivo = dir_dificil / doc["archivo"]
        img_final.save(ruta_archivo, format="JPEG", quality=calidad_jpeg)
        claves_dificil.append(_registro_clave(doc))

    claves_demo = _generar_documentos_demo(dir_salida / "demo", rng)

    _guardar_clave(dir_base, "base", semilla, claves_base)
    _guardar_clave(dir_prueba, "prueba", semilla, claves_prueba)
    _guardar_clave(dir_dificil, "dificil", semilla, claves_dificil)
    _guardar_clave(dir_xml, "xml", semilla, claves_xml)
    _guardar_clave(dir_salida / "demo", "demo", semilla, claves_demo)

    return {
        "base": len(claves_base),
        "prueba": len(claves_prueba),
        "dificil": len(claves_dificil),
        "xml": len(claves_xml),
        "demo": len(claves_demo),
        "total": len(claves_base) + len(claves_prueba) + len(claves_dificil),
        "pdfs": pdfs_generados,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera el dataset sintetico (base, prueba y dificil) para LeeGuia."
    )
    parser.add_argument(
        "--semilla",
        type=int,
        default=SEMILLA_DEFECTO,
        help=f"Semilla aleatoria para reproducibilidad (por defecto: {SEMILLA_DEFECTO}).",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=ROOT_DIR / "data",
        help="Directorio raiz de salida donde se crean base/, prueba/ y dificil/.",
    )
    args = parser.parse_args()

    resumen = generar_dataset(dir_salida=args.salida, semilla=args.semilla)
    print(
        f"Dataset sintetico generado en {args.salida} (semilla={args.semilla}): "
        f"{resumen['base']} en base/, {resumen['prueba']} en prueba/, "
        f"{resumen['dificil']} en dificil/, {resumen['xml']} XML en xml/, "
        f"{resumen['demo']} en demo/ "
        f"(total imagenes/PDF={resumen['total']}, PDFs={resumen['pdfs']}, "
        f"RUT receptor={RECEPTOR_INFO['rut_normalizado']})."
    )


if __name__ == "__main__":
    main()
