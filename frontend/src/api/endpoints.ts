import { apiFetch, apiFetchBlob } from "./client";
import type {
  DocumentoDetalle,
  ListaDocumentosResponse,
  LoginResponse,
  MetricasResponse,
  MotivoCorreccion,
  Usuario,
} from "./types";

export function loginApi(email: string, password: string): Promise<LoginResponse> {
  return apiFetch<LoginResponse>(
    "/auth/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    },
    false
  );
}

export function obtenerPerfilApi(): Promise<Usuario> {
  return apiFetch<Usuario>("/auth/me");
}

export function subirDocumentoApi(archivo: File): Promise<DocumentoDetalle> {
  const form = new FormData();
  form.append("archivo", archivo);
  return apiFetch<DocumentoDetalle>("/documentos", {
    method: "POST",
    body: form,
  });
}

export function importarXmlApi(archivo: File): Promise<DocumentoDetalle> {
  const form = new FormData();
  form.append("archivo", archivo);
  return apiFetch<DocumentoDetalle>("/documentos/xml", {
    method: "POST",
    body: form,
  });
}

export const ESTADOS_PENDIENTES_REVISION = "por_revisar,listo";

export interface FiltrosDocumentos {
  q?: string;
  estado?: string;
  fecha_desde?: string;
  fecha_hasta?: string;
  pagina?: number;
  por_pagina?: number;
}

export function listarDocumentosApi(
  filtros: FiltrosDocumentos = {}
): Promise<ListaDocumentosResponse> {
  const params = new URLSearchParams();
  if (filtros.q) params.set("q", filtros.q);
  if (filtros.estado) params.set("estado", filtros.estado);
  if (filtros.fecha_desde) params.set("fecha_desde", filtros.fecha_desde);
  if (filtros.fecha_hasta) params.set("fecha_hasta", filtros.fecha_hasta);
  if (filtros.pagina) params.set("pagina", String(filtros.pagina));
  if (filtros.por_pagina) params.set("por_pagina", String(filtros.por_pagina));
  const qs = params.toString();
  return apiFetch<ListaDocumentosResponse>(`/documentos${qs ? `?${qs}` : ""}`);
}

export function obtenerDocumentoApi(id: number): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${id}`);
}

export function registrarAperturaDocumentoApi(id: number): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${id}/abrir`, {
    method: "POST",
  });
}

export function corregirCampoApi(
  documentoId: number,
  nombreCampo: string,
  valor: string | number | null,
  motivo?: MotivoCorreccion
): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/campos/${nombreCampo}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(motivo ? { valor, motivo } : { valor }),
  });
}

export function validarDocumentoApi(
  documentoId: number,
  confirmarDuplicado = false
): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/validar`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirmar_duplicado: confirmarDuplicado }),
  });
}

export function descartarDocumentoApi(documentoId: number): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/descartar`, {
    method: "PUT",
  });
}

export function mantenerDocumentoApi(documentoId: number): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/mantener`, {
    method: "PUT",
  });
}

export function reemplazarOriginalApi(documentoId: number): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/reemplazar-original`, {
    method: "PUT",
  });
}

export function pedirNuevaFotoApi(
  documentoId: number,
  motivo?: string
): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/pedir-nueva-foto`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(motivo ? { motivo } : {}),
  });
}

export function rechazarDocumentoApi(
  documentoId: number,
  motivo?: string
): Promise<DocumentoDetalle> {
  return apiFetch<DocumentoDetalle>(`/documentos/${documentoId}/rechazar`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(motivo ? { motivo } : {}),
  });
}

export function descargarImagenDocumentoApi(documentoId: number): Promise<Blob> {
  return apiFetchBlob(`/documentos/${documentoId}/imagen`);
}

export async function exportarCsvApi(filtros: {
  q?: string;
  fecha_desde?: string;
  fecha_hasta?: string;
}): Promise<Blob> {
  const params = new URLSearchParams();
  if (filtros.q) params.set("q", filtros.q);
  if (filtros.fecha_desde) params.set("fecha_desde", filtros.fecha_desde);
  if (filtros.fecha_hasta) params.set("fecha_hasta", filtros.fecha_hasta);
  const qs = params.toString();
  return apiFetchBlob(`/documentos/exportar.csv${qs ? `?${qs}` : ""}`);
}

export function obtenerMetricasApi(): Promise<MetricasResponse> {
  return apiFetch<MetricasResponse>("/metricas");
}
