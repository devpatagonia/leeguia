from collections.abc import Sequence

from app.schemas import (
    ExtraccionDocumento,
    ItemExtraido,
    ResultadoRegla,
    ResumenValidacion,
    SeveridadRegla,
)

CAMPOS_CRITICOS: tuple[str, ...] = (
    "rut_emisor",
    "folio",
    "fecha_emision",
    "neto",
    "iva",
    "total",
)

TASA_IVA = 0.19
TOLERANCIA_IVA_PESOS = 1


def _fmt_monto(valor: int) -> str:
    """Formatea un entero con separador de miles chileno (ej. 1.248.000)."""
    return f"{valor:,}".replace(",", ".")


def _fmt_rut_legible(rut_normalizado: str) -> str:
    """Formatea un RUT normalizado con puntos para lectura humana (ej. 76.412.583-5)."""
    partes = rut_normalizado.split("-")
    if len(partes) != 2 or not partes[0].isdigit():
        return rut_normalizado
    return f"{_fmt_monto(int(partes[0]))}-{partes[1]}"


def _etiqueta_campo_rut(campo: str) -> str:
    if campo == "rut_emisor":
        return "RUT emisor"
    if campo == "rut_receptor":
        return "RUT receptor"
    return "RUT"


def calcular_dv_rut(cuerpo: str) -> str:
    """Calcula el digito verificador de un RUT chileno mediante modulo 11."""
    if not cuerpo or not cuerpo.isdigit():
        raise ValueError("El cuerpo del RUT debe contener solo digitos.")
    if int(cuerpo) <= 0:
        raise ValueError("El cuerpo del RUT debe ser mayor a cero.")

    factores = (2, 3, 4, 5, 6, 7)
    suma = 0
    for indice, digito in enumerate(reversed(cuerpo)):
        suma += int(digito) * factores[indice % len(factores)]

    resto = suma % 11
    resultado = 11 - resto
    if resultado == 11:
        return "0"
    if resultado == 10:
        return "K"
    return str(resultado)


def descomponer_rut(rut: str) -> tuple[str, str] | None:
    """Normaliza y separa un RUT chileno en (cuerpo, dv), o devuelve None si el formato es invalido."""
    limpio = rut.strip().replace(".", "").replace(" ", "").upper()
    if not limpio:
        return None

    if "-" in limpio:
        partes = limpio.split("-")
        if len(partes) != 2:
            return None
        cuerpo, dv = partes
    else:
        if len(limpio) < 2:
            return None
        cuerpo, dv = limpio[:-1], limpio[-1]

    if not cuerpo.isdigit() or len(dv) != 1 or not (dv.isdigit() or dv == "K"):
        return None

    cuerpo_sin_ceros = cuerpo.lstrip("0")
    if not cuerpo_sin_ceros:
        return None

    return cuerpo_sin_ceros, dv


def normalizar_rut(rut: str) -> str | None:
    """Normaliza un RUT al formato 12345678-9 (con K en mayuscula), o None si el formato es invalido."""
    descompuesto = descomponer_rut(rut)
    if descompuesto is None:
        return None
    cuerpo, dv = descompuesto
    return f"{cuerpo}-{dv}"


def validar_rut(rut: str | None, campo: str = "rut_emisor") -> ResultadoRegla:
    """Valida el dígito verificador de un RUT chileno por módulo 11."""
    etiqueta = _etiqueta_campo_rut(campo)

    if rut is None or not rut.strip():
        return ResultadoRegla(
            regla="rut_modulo_11",
            campo=campo,
            aprobada=False,
            severidad=SeveridadRegla.ERROR,
            mensaje=f"{etiqueta} faltante o vacío.",
            valor_actual=rut,
            valor_sugerido=None,
        )

    descompuesto = descomponer_rut(rut)
    if descompuesto is None:
        return ResultadoRegla(
            regla="rut_modulo_11",
            campo=campo,
            aprobada=False,
            severidad=SeveridadRegla.ERROR,
            mensaje=f"Formato de {etiqueta} inválido: {rut}.",
            valor_actual=rut,
            valor_sugerido=None,
        )

    cuerpo, dv_actual = descompuesto
    dv_esperado = calcular_dv_rut(cuerpo)
    rut_actual = f"{cuerpo}-{dv_actual}"
    rut_sugerido = f"{cuerpo}-{dv_esperado}"

    if dv_actual == dv_esperado:
        return ResultadoRegla(
            regla="rut_modulo_11",
            campo=campo,
            aprobada=True,
            severidad=SeveridadRegla.ERROR,
            mensaje=f"{etiqueta} válido según módulo 11.",
            valor_actual=rut_actual,
            valor_sugerido=rut_sugerido,
        )

    return ResultadoRegla(
        regla="rut_modulo_11",
        campo=campo,
        aprobada=False,
        severidad=SeveridadRegla.ERROR,
        mensaje=(
            f"Dígito verificador inválido para el {etiqueta} {_fmt_rut_legible(rut_actual)}. "
            f"Valor sugerido: {_fmt_rut_legible(rut_sugerido)}."
        ),
        valor_actual=rut_actual,
        valor_sugerido=rut_sugerido,
    )


def validar_iva(
    neto: int | None,
    iva: int | None,
    tolerancia: int = TOLERANCIA_IVA_PESOS,
) -> ResultadoRegla:
    """Verifica que IVA = round(neto * 0.19) con tolerancia de 1 peso."""
    if neto is None or iva is None:
        sugerido = round(neto * TASA_IVA) if neto is not None and neto >= 0 else None
        return ResultadoRegla(
            regla="iva_19_porciento",
            campo="iva",
            aprobada=False,
            severidad=SeveridadRegla.ERROR,
            mensaje="Falta el monto neto o el IVA para validar el 19 %.",
            valor_actual=iva,
            valor_sugerido=sugerido,
        )

    if neto < 0 or iva < 0:
        sugerido = round(neto * TASA_IVA) if neto >= 0 else None
        return ResultadoRegla(
            regla="iva_19_porciento",
            campo="iva",
            aprobada=False,
            severidad=SeveridadRegla.ERROR,
            mensaje="Los montos de neto e IVA no pueden ser negativos.",
            valor_actual=iva,
            valor_sugerido=sugerido,
        )

    iva_esperado = round(neto * TASA_IVA)
    if abs(iva - iva_esperado) <= tolerancia:
        return ResultadoRegla(
            regla="iva_19_porciento",
            campo="iva",
            aprobada=True,
            severidad=SeveridadRegla.ERROR,
            mensaje="El IVA coincide con el 19 % del neto.",
            valor_actual=iva,
            valor_sugerido=iva_esperado,
        )

    return ResultadoRegla(
        regla="iva_19_porciento",
        campo="iva",
        aprobada=False,
        severidad=SeveridadRegla.ERROR,
        mensaje=(
            f"El IVA ({_fmt_monto(iva)}) no coincide con el 19 % del neto ({_fmt_monto(neto)}). "
            f"Valor sugerido: {_fmt_monto(iva_esperado)}."
        ),
        valor_actual=iva,
        valor_sugerido=iva_esperado,
    )


def validar_total(
    neto: int | None,
    iva: int | None,
    total: int | None,
) -> ResultadoRegla:
    """Verifica que neto + IVA sea exactamente igual al total."""
    if neto is None or iva is None or total is None:
        sugerido = (neto + iva) if (neto is not None and iva is not None) else None
        return ResultadoRegla(
            regla="neto_mas_iva_igual_total",
            campo="total",
            aprobada=False,
            severidad=SeveridadRegla.ERROR,
            mensaje="Falta neto, IVA o total para validar la suma.",
            valor_actual=total,
            valor_sugerido=sugerido,
        )

    if neto < 0 or iva < 0 or total < 0:
        sugerido = (neto + iva) if (neto >= 0 and iva >= 0) else None
        return ResultadoRegla(
            regla="neto_mas_iva_igual_total",
            campo="total",
            aprobada=False,
            severidad=SeveridadRegla.ERROR,
            mensaje="Los montos de neto, IVA y total no pueden ser negativos.",
            valor_actual=total,
            valor_sugerido=sugerido,
        )

    total_esperado = neto + iva
    if total == total_esperado:
        return ResultadoRegla(
            regla="neto_mas_iva_igual_total",
            campo="total",
            aprobada=True,
            severidad=SeveridadRegla.ERROR,
            mensaje="Neto más IVA coincide con el total.",
            valor_actual=total,
            valor_sugerido=total_esperado,
        )

    return ResultadoRegla(
        regla="neto_mas_iva_igual_total",
        campo="total",
        aprobada=False,
        severidad=SeveridadRegla.ERROR,
        mensaje=(
            f"Neto ({_fmt_monto(neto)}) + IVA ({_fmt_monto(iva)}) = {_fmt_monto(total_esperado)}, "
            f"pero el total leído es {_fmt_monto(total)}."
        ),
        valor_actual=total,
        valor_sugerido=total_esperado,
    )


def validar_suma_items(
    items: Sequence[ItemExtraido] | Sequence[dict],
    neto: int | None,
) -> ResultadoRegla:
    """Compara la suma de montos de los items contra el neto (solo advertencia)."""
    if not items:
        return ResultadoRegla(
            regla="suma_items_igual_neto",
            campo="neto",
            aprobada=True,
            severidad=SeveridadRegla.ADVERTENCIA,
            mensaje="Sin ítems para contrastar contra el neto.",
            valor_actual=neto,
            valor_sugerido=neto,
        )

    suma_items = sum(
        item.monto if isinstance(item, ItemExtraido) else int(item["monto"])
        for item in items
    )

    if neto is None:
        return ResultadoRegla(
            regla="suma_items_igual_neto",
            campo="neto",
            aprobada=False,
            severidad=SeveridadRegla.ADVERTENCIA,
            mensaje=(
                f"Falta el monto neto; la suma de los ítems es {_fmt_monto(suma_items)}."
            ),
            valor_actual=None,
            valor_sugerido=suma_items,
        )

    if suma_items == neto:
        return ResultadoRegla(
            regla="suma_items_igual_neto",
            campo="neto",
            aprobada=True,
            severidad=SeveridadRegla.ADVERTENCIA,
            mensaje="La suma de los ítems coincide con el neto.",
            valor_actual=neto,
            valor_sugerido=suma_items,
        )

    return ResultadoRegla(
        regla="suma_items_igual_neto",
        campo="neto",
        aprobada=False,
        severidad=SeveridadRegla.ADVERTENCIA,
        mensaje=(
            f"La suma de los ítems ({_fmt_monto(suma_items)}) no coincide con el neto ({_fmt_monto(neto)}). "
            f"Valor sugerido para neto según ítems: {_fmt_monto(suma_items)}."
        ),
        valor_actual=neto,
        valor_sugerido=suma_items,
    )


def evaluar_documento(
    extraccion: ExtraccionDocumento,
    umbral_confianza: int = 80,
) -> ResumenValidacion:
    """Aplica todas las reglas deterministas y evalua la confianza de los campos criticos."""
    resultados: list[ResultadoRegla] = [
        validar_rut(extraccion.rut_emisor.valor, campo="rut_emisor"),
    ]

    if extraccion.rut_receptor.valor is not None and extraccion.rut_receptor.valor.strip():
        resultados.append(
            validar_rut(extraccion.rut_receptor.valor, campo="rut_receptor")
        )

    resultados.extend(
        [
            validar_iva(extraccion.neto.valor, extraccion.iva.valor),
            validar_total(
                extraccion.neto.valor,
                extraccion.iva.valor,
                extraccion.total.valor,
            ),
            validar_suma_items(extraccion.items, extraccion.neto.valor),
        ]
    )

    errores = [
        r
        for r in resultados
        if not r.aprobada and r.severidad == SeveridadRegla.ERROR
    ]
    advertencias = [
        r
        for r in resultados
        if not r.aprobada and r.severidad == SeveridadRegla.ADVERTENCIA
    ]

    campos_baja_confianza: list[str] = []
    for nombre_campo in CAMPOS_CRITICOS:
        campo = getattr(extraccion, nombre_campo)
        valor_faltante = campo.valor is None or (
            isinstance(campo.valor, str) and not campo.valor.strip()
        )
        if campo.confianza < umbral_confianza or valor_faltante:
            campos_baja_confianza.append(nombre_campo)

    valida = len(errores) == 0
    estado_sugerido = (
        "listo" if (valida and len(campos_baja_confianza) == 0) else "por_revisar"
    )

    return ResumenValidacion(
        valida=valida,
        errores=errores,
        advertencias=advertencias,
        resultados=resultados,
        campos_baja_confianza=campos_baja_confianza,
        estado_sugerido=estado_sugerido,
    )
