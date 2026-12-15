import { useEffect, useState } from "react";
import { descargarImagenDocumentoApi } from "../api/endpoints";

interface ProtectedImageProps {
  documentoId: number;
  alt: string;
  className?: string;
  compacto?: boolean;
  onLoadSize?: (width: number, height: number) => void;
  onLoadedUrl?: (url: string) => void;
}

interface EntradaCacheImagen {
  url: string | null;
  promesa: Promise<string> | null;
  refs: number;
  timerRevocar: ReturnType<typeof setTimeout> | null;
}

// Cache compartida con conteo de referencias y revocacion diferida.
// Evita revocar object URLs durante doble montaje de React StrictMode
// o mientras otra vista (miniatura, visor, recorte) sigue usando la imagen.
const cacheImagenes = new Map<number, EntradaCacheImagen>();
const RETRASO_REVOCACION_MS = 1500;

function adquirirEntrada(documentoId: number): EntradaCacheImagen {
  let entrada = cacheImagenes.get(documentoId);
  if (!entrada) {
    entrada = {
      url: null,
      promesa: null,
      refs: 0,
      timerRevocar: null,
    };
    cacheImagenes.set(documentoId, entrada);
  }
  if (entrada.timerRevocar !== null) {
    clearTimeout(entrada.timerRevocar);
    entrada.timerRevocar = null;
  }
  entrada.refs += 1;
  return entrada;
}

function liberarEntrada(documentoId: number): void {
  const entrada = cacheImagenes.get(documentoId);
  if (!entrada) return;

  entrada.refs = Math.max(0, entrada.refs - 1);
  if (entrada.refs === 0 && entrada.timerRevocar === null) {
    entrada.timerRevocar = setTimeout(() => {
      const actual = cacheImagenes.get(documentoId);
      if (actual && actual.refs === 0) {
        if (actual.url) {
          URL.revokeObjectURL(actual.url);
        }
        cacheImagenes.delete(documentoId);
      }
    }, RETRASO_REVOCACION_MS);
  }
}

export function useProtectedImageUrl(documentoId: number | null) {
  const [url, setUrl] = useState<string | null>(() => {
    if (!documentoId) return null;
    return cacheImagenes.get(documentoId)?.url ?? null;
  });
  const [cargando, setCargando] = useState<boolean>(() => {
    if (!documentoId) return false;
    return !cacheImagenes.get(documentoId)?.url;
  });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!documentoId) {
      setUrl(null);
      setCargando(false);
      setError(null);
      return;
    }

    let montado = true;
    const entrada = adquirirEntrada(documentoId);
    setError(null);

    if (entrada.url) {
      setUrl(entrada.url);
      setCargando(false);
    } else {
      setUrl(null);
      setCargando(true);

      if (!entrada.promesa) {
        entrada.promesa = descargarImagenDocumentoApi(documentoId)
          .then((blob) => {
            const nuevaUrl = URL.createObjectURL(blob);
            entrada.url = nuevaUrl;
            entrada.promesa = null;
            return nuevaUrl;
          })
          .catch((err) => {
            entrada.promesa = null;
            throw err;
          });
      }

      entrada.promesa
        .then((resuelta) => {
          if (!montado) return;
          setUrl(resuelta);
          setCargando(false);
        })
        .catch((err) => {
          if (!montado) return;
          setError(err instanceof Error ? err.message : "No se pudo cargar la imagen.");
          setCargando(false);
        });
    }

    return () => {
      montado = false;
      liberarEntrada(documentoId);
    };
  }, [documentoId]);

  return { url, cargando, error };
}

export function ProtectedImage({
  documentoId,
  alt,
  className,
  compacto = false,
  onLoadSize,
  onLoadedUrl,
}: ProtectedImageProps) {
  const { url, cargando, error } = useProtectedImageUrl(documentoId);

  useEffect(() => {
    if (url && onLoadedUrl) {
      onLoadedUrl(url);
    }
  }, [url, onLoadedUrl]);

  if (cargando) {
    if (compacto) {
      return <span className="miniatura-placeholder" aria-hidden="true" />;
    }
    return (
      <div
        style={{
          padding: "48px 32px",
          display: "flex",
          alignItems: "center",
          gap: "10px",
          color: "var(--texto-secundario)",
        }}
      >
        <span className="spinner" />
        <span>Cargando imagen del documento...</span>
      </div>
    );
  }

  if (error || !url) {
    if (compacto) {
      return <span className="miniatura-placeholder" aria-hidden="true" />;
    }
    return (
      <div
        style={{
          padding: "36px 24px",
          color: "var(--texto-secundario)",
          textAlign: "center",
          fontSize: "13px",
        }}
      >
        {error || "Imagen no disponible."}
      </div>
    );
  }

  return (
    <img
      src={url}
      alt={alt}
      className={className}
      draggable={false}
      onLoad={(e) => {
        if (onLoadSize) {
          onLoadSize(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight);
        }
      }}
    />
  );
}
