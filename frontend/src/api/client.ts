export const API_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8001"
).replace(/\/+$/, "");

const TOKEN_STORAGE_KEY = "leeguia_access_token";

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function registrarHandlerNoAutorizado(handler: UnauthorizedHandler | null): void {
  onUnauthorized = handler;
}

export function obtenerToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function guardarToken(token: string, recordar: boolean): void {
  limpiarToken();
  if (recordar) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  }
}

export function limpiarToken(): void {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  sessionStorage.removeItem(TOKEN_STORAGE_KEY);
}

export class ApiError extends Error {
  status: number;
  esServicioOcupado: boolean;
  detalle?: unknown;

  constructor(mensaje: string, status: number, esServicioOcupado = false, detalle?: unknown) {
    super(mensaje);
    this.name = "ApiError";
    this.status = status;
    this.esServicioOcupado = esServicioOcupado;
    this.detalle = detalle;
  }
}

function esErrorServicioOcupado(status: number, texto: string): boolean {
  if (status === 503 || status === 504 || status === 502) {
    return true;
  }
  const upper = texto.toUpperCase();
  return (
    upper.includes("503") ||
    upper.includes("TIMEOUT") ||
    upper.includes("TIEMPO DE ESPERA AGOTADO") ||
    upper.includes("SERVICE UNAVAILABLE")
  );
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  requiereAuth = true
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (requiereAuth) {
    const token = obtenerToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      "No se pudo conectar con el servidor de LeeGuía.",
      0,
      true
    );
  }

  if (response.status === 401 && requiereAuth) {
    limpiarToken();
    if (onUnauthorized) {
      onUnauthorized();
    }
    throw new ApiError("Tu sesión venció. Vuelve a ingresar.", 401, false);
  }

  if (!response.ok) {
    let mensaje = `Error ${response.status}`;
    let detalle: unknown = undefined;
    try {
      const data = await response.json();
      detalle = data;
      if (typeof data?.detail === "string") {
        mensaje = data.detail;
      } else if (typeof data?.detail?.mensaje === "string") {
        mensaje = data.detail.mensaje;
      } else if (typeof data?.motivo === "string") {
        mensaje = data.motivo;
      }
    } catch {
      const txt = await response.text().catch(() => "");
      if (txt) {
        mensaje = txt;
      }
    }

    const ocupado = esErrorServicioOcupado(response.status, mensaje);
    throw new ApiError(
      ocupado ? "El servicio de lectura está ocupado." : mensaje,
      response.status,
      ocupado,
      detalle
    );
  }

  return (await response.json()) as T;
}

export async function apiFetchBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  const token = obtenerToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_URL}${path}`, { headers });

  if (response.status === 401) {
    limpiarToken();
    if (onUnauthorized) {
      onUnauthorized();
    }
    throw new ApiError("Tu sesión venció. Vuelve a ingresar.", 401, false);
  }

  if (!response.ok) {
    throw new ApiError(`No se pudo descargar el recurso (${response.status}).`, response.status);
  }

  return await response.blob();
}
