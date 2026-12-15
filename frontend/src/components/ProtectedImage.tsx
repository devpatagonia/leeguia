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

export function useProtectedImageUrl(documentoId: number | null) {
  const [url, setUrl] = useState<string | null>(null);
  const [cargando, setCargando] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!documentoId) {
      setUrl(null);
      return;
    }

    let activo = true;
    let objectUrl: string | null = null;
    setCargando(true);
    setError(null);

    descargarImagenDocumentoApi(documentoId)
      .then((blob) => {
        if (!activo) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch((err) => {
        if (!activo) return;
        setError(err instanceof Error ? err.message : "No se pudo cargar la imagen.");
      })
      .finally(() => {
        if (activo) {
          setCargando(false);
        }
      });

    return () => {
      activo = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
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
