export function formatCLP(valor: number | string | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") {
    return "-";
  }
  const num = typeof valor === "number" ? valor : Number(String(valor).replace(/\./g, ""));
  if (Number.isNaN(num)) {
    return String(valor);
  }
  return Math.round(num).toLocaleString("es-CL");
}

export function formatDecimalCL(valor: number | null | undefined, decimales = 1): string {
  if (valor === null || valor === undefined || Number.isNaN(valor)) {
    return "-";
  }
  return valor.toLocaleString("es-CL", {
    minimumFractionDigits: decimales,
    maximumFractionDigits: decimales,
  });
}

export function formatRutVisual(rut: string | null | undefined): string {
  if (!rut) return "-";
  const limpio = rut.replace(/\./g, "").trim().toUpperCase();
  const partes = limpio.split("-");
  if (partes.length !== 2 || !/^\d+$/.test(partes[0])) {
    return rut;
  }
  const cuerpo = Number(partes[0]).toLocaleString("es-CL");
  return `${cuerpo}-${partes[1]}`;
}

export function formatFechaVisual(fechaIso: string | null | undefined): string {
  if (!fechaIso) return "-";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(fechaIso);
  if (!match) return fechaIso;
  return `${match[3]}-${match[2]}-${match[1]}`;
}

export function formatHora(isoString: string | null | undefined): string {
  if (!isoString) return "-";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return "-";
  return d.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
}

export function etiquetaGrupoDia(isoString: string): string {
  const fecha = new Date(isoString);
  const hoy = new Date();
  const inicioHoy = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate());
  const inicioFecha = new Date(fecha.getFullYear(), fecha.getMonth(), fecha.getDate());
  const diffDias = Math.round((inicioHoy.getTime() - inicioFecha.getTime()) / 86400000);

  const textoFecha = fecha.toLocaleDateString("es-CL", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

  if (diffDias === 0) return `Hoy, ${textoFecha}`;
  if (diffDias === 1) return `Ayer, ${textoFecha}`;
  return textoFecha.charAt(0).toUpperCase() + textoFecha.slice(1);
}

export function esMismoDiaLocal(isoString: string, referencia = new Date()): boolean {
  const d = new Date(isoString);
  return (
    d.getFullYear() === referencia.getFullYear() &&
    d.getMonth() === referencia.getMonth() &&
    d.getDate() === referencia.getDate()
  );
}

const ETIQUETAS_CAMPO: Record<string, string> = {
  tipo_documento: "Tipo",
  rut_emisor: "RUT emisor",
  razon_social_emisor: "Emisor",
  folio: "Folio",
  fecha_emision: "Fecha",
  rut_receptor: "RUT receptor",
  neto: "Neto",
  iva: "IVA 19 %",
  total: "Total",
};

export function nombreCampoLegible(nombre: string): string {
  return ETIQUETAS_CAMPO[nombre] || nombre;
}

export function formatearValorCampo(nombre: string, valor: string | number | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") {
    return "Sin dato";
  }
  if (nombre === "neto" || nombre === "iva" || nombre === "total") {
    return formatCLP(valor);
  }
  if (nombre === "rut_emisor" || nombre === "rut_receptor") {
    return formatRutVisual(String(valor));
  }
  if (nombre === "fecha_emision") {
    return formatFechaVisual(String(valor));
  }
  if (nombre === "tipo_documento") {
    return valor === "guia_despacho" ? "Guía de despacho" : valor === "factura" ? "Factura" : String(valor);
  }
  return String(valor);
}

export function tituloDocumentoCorto(
  tipo: string | null | undefined,
  folio: string | null | undefined,
  id: number
): string {
  const prefijo = tipo === "factura" ? "Factura" : "Guía";
  if (folio) return `${prefijo} ${folio}`;
  return `Documento #${id}`;
}

export function formatFechaDesdeIso(isoString: string | null | undefined): string {
  if (!isoString) return "-";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoString);
  if (match) return `${match[3]}-${match[2]}-${match[1]}`;
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return "-";
  return d.toLocaleDateString("es-CL");
}

export function mensajeDuplicado(info: {
  id: number;
  tipo_documento: string | null;
  folio: string | null;
  subido_en: string;
}): string {
  const titulo = tituloDocumentoCorto(info.tipo_documento, info.folio, info.id);
  const fecha = formatFechaDesdeIso(info.subido_en);
  return `Posible duplicado de ${titulo} subida el ${fecha}`;
}

export function inicialesUsuario(nombre: string | null | undefined): string {
  if (!nombre) return "US";
  const partes = nombre.trim().split(/\s+/).filter(Boolean);
  if (partes.length === 1) return partes[0].slice(0, 2).toUpperCase();
  return (partes[0][0] + partes[partes.length - 1][0]).toUpperCase();
}

export function esMensajeServicioOcupado(mensaje: string | null | undefined): boolean {
  if (!mensaje) return false;
  const upper = mensaje.toUpperCase();
  return (
    upper.includes("503") ||
    upper.includes("504") ||
    upper.includes("TIMEOUT") ||
    upper.includes("TIEMPO DE ESPERA AGOTADO") ||
    upper.includes("SERVICE UNAVAILABLE")
  );
}
