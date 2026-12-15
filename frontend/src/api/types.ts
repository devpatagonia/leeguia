export interface Usuario {
  id: number;
  nombre: string;
  email: string;
  rol: string;
  acepto_privacidad_en: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  usuario: Usuario;
}

export interface ResultadoRegla {
  regla: string;
  campo: string;
  aprobada: boolean;
  severidad: "error" | "advertencia";
  mensaje: string;
  valor_actual: string | number | null;
  valor_sugerido: string | number | null;
}

export interface ResumenValidacion {
  valida: boolean;
  errores: ResultadoRegla[];
  advertencias: ResultadoRegla[];
  resultados: ResultadoRegla[];
  campos_baja_confianza: string[];
  estado_sugerido: "listo" | "por_revisar";
}

export interface CampoDocumento {
  id: number;
  nombre: string;
  valor_ia: string | null;
  confianza: number | null;
  bbox: [number, number, number, number] | null;
  valor_final: string | null;
  valor_efectivo: string | null;
  corregido: boolean;
}

export interface ItemDocumento {
  id: number;
  descripcion: string;
  cantidad: number;
  monto: number;
}

export type MotivoCorreccion = "lectura_ia" | "error_documento";

export interface CorreccionHistorial {
  id: number;
  campo_id: number;
  campo_nombre: string;
  usuario_id: number;
  usuario_nombre: string | null;
  valor_anterior: string | null;
  valor_nuevo: string | null;
  motivo: MotivoCorreccion;
  creado_en: string;
}

export type EstadoDocumento =
  | "procesando"
  | "por_revisar"
  | "listo"
  | "validado"
  | "error"
  | "descartado"
  | "requiere_nueva_foto"
  | "rechazado";

export interface DuplicadoInfo {
  id: number;
  tipo_documento: string | null;
  folio: string | null;
  subido_en: string;
  estado: string;
}

export interface DocumentoResumen {
  id: number;
  usuario_nombre: string | null;
  origen: "foto" | "pdf" | "xml";
  fuente: "ia" | "xml";
  estado: EstadoDocumento;
  mensaje_error: string | null;
  duplicado_de: number | null;
  duplicado_permitido: boolean;
  duplicado_info: DuplicadoInfo | null;
  tipo_documento: string | null;
  rut_emisor: string | null;
  razon_social_emisor: string | null;
  folio: string | null;
  fecha_emision: string | null;
  neto: number | null;
  iva: number | null;
  total: number | null;
  campos_corregidos: number;
  campos_dudosos: number;
  proveedor_ia: string | null;
  modelo_ia: string | null;
  costo_usd: number | null;
  subido_en: string;
  abierto_en: string | null;
  validado_en: string | null;
  tiempo_validacion_seg: number | null;
  tiempo_validacion_min: number | null;
  tiempo_atencion_seg: number | null;
  tiempo_atencion_min: number | null;
}

export interface ListaDocumentosResponse {
  total: number;
  pagina: number;
  por_pagina: number;
  total_paginas: number;
  items: DocumentoResumen[];
}

export interface DocumentoDetalle {
  id: number;
  usuario_id: number;
  usuario_nombre: string | null;
  origen: "foto" | "pdf" | "xml";
  fuente: "ia" | "xml";
  estado: EstadoDocumento;
  mensaje_error: string | null;
  duplicado_de: number | null;
  duplicado_permitido: boolean;
  duplicado_info: DuplicadoInfo | null;
  proveedor_ia: string | null;
  modelo_ia: string | null;
  version_prompt: string | null;
  tokens_entrada: number | null;
  tokens_salida: number | null;
  latencia_ms: number | null;
  costo_usd: number | null;
  subido_en: string;
  abierto_en: string | null;
  validado_en: string | null;
  tiempo_validacion_seg: number | null;
  tiempo_validacion_min: number | null;
  tiempo_atencion_seg: number | null;
  tiempo_atencion_min: number | null;
  campos: CampoDocumento[];
  items: ItemDocumento[];
  validacion: ResumenValidacion | null;
  correcciones: CorreccionHistorial[];
}

export interface TiempoSemana {
  semana: string;
  documentos_validados: number;
  tiempo_medio_min: number;
}

export interface CorreccionCampoCritico {
  campo: string;
  total: number;
  corregidos: number;
  errores_documento: number;
  porcentaje_corregidos: number | null;
  exactitud_ia_porcentaje: number | null;
}

export interface ErroresProveedorMetricas {
  total_detectados: number;
  por_regla: {
    total: number;
    iva: number;
    rut: number;
  };
  documentos_rechazados: number;
  documentos_corregidos: number;
}

export interface MetricasResponse {
  total_documentos: number;
  documentos_validados: number;
  linea_base_min: number;
  meta_min: number;
  tiempo_medio_min: number | null;
  tiempo_medio_seg: number | null;
  reduccion_porcentaje: number | null;
  cumple_meta: boolean | null;
  tiempo_atencion_medio_min: number | null;
  tiempo_atencion_medio_seg: number | null;
  reduccion_atencion_porcentaje: number | null;
  cumple_meta_atencion: boolean | null;
  horas_ahorradas_estimadas: number;
  tiempo_por_semana: TiempoSemana[];
  tiempo_atencion_por_semana: TiempoSemana[];
  correcciones_por_campo_critico: CorreccionCampoCritico[];
  otros_campos_ia: CorreccionCampoCritico;
  errores_proveedor: ErroresProveedorMetricas;
  costos: {
    usd_clp: number;
    documentos_con_costo: number;
    costo_total_usd: number | null;
    costo_total_clp: number | null;
    costo_medio_usd: number | null;
    costo_medio_clp: number | null;
  };
  por_estado: Record<string, number>;
  por_origen: Record<string, number>;
  por_fuente: { ia: number; xml: number };
}
