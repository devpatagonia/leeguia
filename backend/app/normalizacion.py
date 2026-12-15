from datetime import date
import re
import unicodedata

from app.schemas import ExtraccionDocumento, ItemExtraido

MESES_ES: dict[str, int] = {
    "enero": 1,
    "ene": 1,
    "febrero": 2,
    "feb": 2,
    "marzo": 3,
    "mar": 3,
    "abril": 4,
    "abr": 4,
    "mayo": 5,
    "may": 5,
    "junio": 6,
    "jun": 6,
    "julio": 7,
    "jul": 7,
    "agosto": 8,
    "ago": 8,
    "septiembre": 9,
    "setiembre": 9,
    "sep": 9,
    "sept": 9,
    "octubre": 10,
    "oct": 10,
    "noviembre": 11,
    "nov": 11,
    "diciembre": 12,
    "dic": 12,
}

_RE_PREFIJO_RUT = re.compile(r"^(?:R\.?\s*U\.?\s*T\.?\s*:?\s*)", re.IGNORECASE)
_RE_PREFIJO_FOLIO = re.compile(r"^(?:N[°ºo.]*\s*|FOLIO\s*:?\s*|#\s*)", re.IGNORECASE)
_RE_FECHA_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T\s].*)?$")
_RE_FECHA_DMY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})(?:\s+.*)?$")
_RE_FECHA_TEXTO = re.compile(
    r"^(?:[^,]+,\s*)?(\d{1,2})\s+(?:de\s+)?([a-z]+)\.?\s+(?:de(?:l)?\s+)?(\d{4})$",
    re.IGNORECASE,
)


def _sin_tildes(texto: str) -> str:
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(c for c in normalizado if unicodedata.category(c) != "Mn")


def normalizar_rut(valor: str | None) -> str | None:
    """Normaliza un RUT chileno al formato 12345678-9 (sin puntos, DV en mayuscula).

    Si el texto no corresponde a una estructura de RUT reconocible, devuelve el texto
    limpio de espacios extremos para que la capa de reglas reporte el formato invalido.
    """
    if valor is None:
        return None

    original = valor.strip()
    if not original:
        return None

    sin_prefijo = _RE_PREFIJO_RUT.sub("", original)
    limpio = sin_prefijo.replace(".", "").replace(" ", "").upper()
    if not limpio:
        return None

    if "-" in limpio:
        partes = limpio.split("-")
        if len(partes) != 2:
            return original
        cuerpo, dv = partes
    else:
        if len(limpio) < 2:
            return original
        cuerpo, dv = limpio[:-1], limpio[-1]

    if not cuerpo.isdigit() or len(dv) != 1 or not (dv.isdigit() or dv == "K"):
        return original

    cuerpo_sin_ceros = cuerpo.lstrip("0")
    if not cuerpo_sin_ceros:
        return original

    return f"{cuerpo_sin_ceros}-{dv}"


def normalizar_monto(valor: int | float | str | None) -> int | None:
    """Normaliza un monto en pesos chilenos a entero.

    Soporta enteros, flotantes y textos con simbolo $, CLP, espacios, puntos de miles
    (ej. '$ 1.248.000' o '237.120') y separadores decimales (ej. '1.248.000,00').
    """
    if valor is None or isinstance(valor, bool):
        return None

    if isinstance(valor, int):
        return valor

    if isinstance(valor, float):
        return round(valor)

    if not isinstance(valor, str):
        return None

    texto = valor.strip()
    if not texto:
        return None

    texto = re.sub(r"(?i)\b(?:CLP|PESOS|USD)\b", "", texto)
    texto = texto.replace("$", "").replace(" ", "").strip()
    if not texto:
        return None

    signo = 1
    if texto[0] == "-":
        signo = -1
        texto = texto[1:]
    elif texto[0] == "+":
        texto = texto[1:]

    if not texto or not re.fullmatch(r"[\d.,]+", texto):
        return None

    tiene_punto = "." in texto
    tiene_coma = "," in texto

    try:
        if tiene_punto and tiene_coma:
            if texto.rfind(",") > texto.rfind("."):
                # Formato chileno/europeo: 1.248.000,00
                numero = float(texto.replace(".", "").replace(",", "."))
            else:
                # Formato anglosajon: 1,248,000.00
                numero = float(texto.replace(",", ""))
            return signo * round(numero)

        if tiene_punto:
            partes = texto.split(".")
            if len(partes) > 2:
                # Multiples puntos: separadores de miles (ej. 1.248.000)
                if all(len(p) == 3 for p in partes[1:]):
                    return signo * int("".join(partes))
                return None
            # Un solo punto: 3 digitos a la derecha se interpreta como miles en CLP
            if len(partes[1]) == 3 and partes[0].isdigit() and partes[1].isdigit():
                return signo * int("".join(partes))
            return signo * round(float(texto))

        if tiene_coma:
            partes = texto.split(",")
            if len(partes) > 2:
                if all(len(p) == 3 for p in partes[1:]):
                    return signo * int("".join(partes))
                return None
            if len(partes[1]) == 3 and partes[0].isdigit() and partes[1].isdigit():
                return signo * int("".join(partes))
            return signo * round(float(texto.replace(",", ".")))

        return signo * int(texto)
    except ValueError:
        return None


def normalizar_fecha(valor: str | None) -> str | None:
    """Normaliza fechas comunes chilenas o ISO al formato YYYY-MM-DD.

    Soporta YYYY-MM-DD, YYYY/MM/DD, DD-MM-YYYY, DD/MM/YYYY, DD.MM.YYYY, DD/MM/YY
    y fechas textuales en espanol como '10 de diciembre de 2026' o
    'Los Angeles, 10 de dic. de 2026'.
    """
    if valor is None:
        return None

    texto = valor.strip()
    if not texto:
        return None

    match_iso = _RE_FECHA_ISO.match(texto)
    if match_iso:
        anio, mes, dia = (int(match_iso.group(1)), int(match_iso.group(2)), int(match_iso.group(3)))
        return _formatear_fecha_valida(anio, mes, dia, texto)

    match_dmy = _RE_FECHA_DMY.match(texto)
    if match_dmy:
        dia, mes, anio = (int(match_dmy.group(1)), int(match_dmy.group(2)), int(match_dmy.group(3)))
        if anio < 100:
            anio += 2000
        return _formatear_fecha_valida(anio, mes, dia, texto)

    texto_sin_tildes = _sin_tildes(texto)
    match_texto = _RE_FECHA_TEXTO.match(texto_sin_tildes)
    if match_texto:
        dia = int(match_texto.group(1))
        mes_nombre = match_texto.group(2).lower()
        anio = int(match_texto.group(3))
        mes = MESES_ES.get(mes_nombre)
        if mes is not None:
            return _formatear_fecha_valida(anio, mes, dia, texto)

    return texto


def _formatear_fecha_valida(anio: int, mes: int, dia: int, fallback: str) -> str:
    try:
        return date(anio, mes, dia).isoformat()
    except ValueError:
        return fallback


def normalizar_folio(valor: str | None) -> str | None:
    """Limpia prefijos comunes (N°, #) y separadores de miles en un folio numerico."""
    if valor is None:
        return None

    texto = valor.strip()
    if not texto:
        return None

    sin_prefijo = _RE_PREFIJO_FOLIO.sub("", texto).strip()
    compacto = sin_prefijo.replace(".", "").replace(" ", "")
    if compacto.isdigit():
        return compacto.lstrip("0") or "0"
    return sin_prefijo


def normalizar_extraccion(extraccion: ExtraccionDocumento) -> ExtraccionDocumento:
    """Devuelve una copia normalizada de la extraccion antes de aplicar reglas o responder."""
    items_normalizados = [
        ItemExtraido(
            descripcion=item.descripcion.strip(),
            cantidad=item.cantidad,
            monto=normalizar_monto(item.monto) if normalizar_monto(item.monto) is not None else item.monto,
        )
        for item in extraccion.items
    ]

    return extraccion.model_copy(
        deep=True,
        update={
            "rut_emisor": extraccion.rut_emisor.model_copy(
                update={"valor": normalizar_rut(extraccion.rut_emisor.valor)}
            ),
            "rut_receptor": extraccion.rut_receptor.model_copy(
                update={"valor": normalizar_rut(extraccion.rut_receptor.valor)}
            ),
            "folio": extraccion.folio.model_copy(
                update={"valor": normalizar_folio(extraccion.folio.valor)}
            ),
            "fecha_emision": extraccion.fecha_emision.model_copy(
                update={"valor": normalizar_fecha(extraccion.fecha_emision.valor)}
            ),
            "neto": extraccion.neto.model_copy(
                update={"valor": normalizar_monto(extraccion.neto.valor)}
            ),
            "iva": extraccion.iva.model_copy(
                update={"valor": normalizar_monto(extraccion.iva.valor)}
            ),
            "total": extraccion.total.model_copy(
                update={"valor": normalizar_monto(extraccion.total.valor)}
            ),
            "items": items_normalizados,
        },
    )
