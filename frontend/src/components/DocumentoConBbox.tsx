import { useEffect, useRef, useState } from "react";
import type { CampoDocumento } from "../api/types";
import { useProtectedImageUrl } from "./ProtectedImage";
import { nombreCampoLegible } from "../utils/formato";

interface DocumentoConBboxProps {
  documentoId: number;
  origen: "foto" | "pdf" | "xml";
  campos: CampoDocumento[];
  camposConError: Set<string>;
  camposBajaConfianza: Set<string>;
  campoActivo: string | null;
  onSeleccionarCampo: (nombreCampo: string) => void;
}

export function DocumentoConBbox({
  documentoId,
  origen,
  campos,
  camposConError,
  camposBajaConfianza,
  campoActivo,
  onSeleccionarCampo,
}: DocumentoConBboxProps) {
  const { url, cargando, error } = useProtectedImageUrl(origen === "xml" ? null : documentoId);
  const [zoom, setZoom] = useState(1);
  const visorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const elemento = visorRef.current;
    if (!elemento || origen === "xml") return;

    const manejarRueda = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.shiftKey && Math.abs(e.deltaY) < 4) return;
      e.preventDefault();
      const paso = e.deltaY < 0 ? 0.15 : -0.15;
      setZoom((z) => Math.min(2.6, Math.max(0.8, Number((z + paso).toFixed(2)))));
    };

    elemento.addEventListener("wheel", manejarRueda, { passive: false });
    return () => {
      elemento.removeEventListener("wheel", manejarRueda);
    };
  }, [origen]);

  if (origen === "xml") {
    return (
      <div className="mesa-visor">
        <div
          style={{
            backgroundColor: "var(--bg-panel)",
            border: "1px solid var(--border-sutil)",
            borderRadius: 10,
            padding: "36px 32px",
            maxWidth: 460,
            textAlign: "center",
          }}
        >
          <div className="badge-origen badge-origen-xml" style={{ marginBottom: 12 }}>
            XML · DTE DEL SII
          </div>
          <h3 style={{ margin: "0 0 8px", fontSize: 18 }}>
            Documento importado directamente desde XML
          </h3>
          <p style={{ margin: 0, color: "var(--texto-secundario)", fontSize: 13.5 }}>
            Los campos fueron leídos sin IA con confianza 100 % y costo 0. No requiere imagen ni
            corrección visual.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div ref={visorRef} className="mesa-visor">
      {cargando && (
        <div style={{ display: "flex", alignItems: "center", gap: 10, color: "var(--texto-secundario)" }}>
          <span className="spinner" />
          <span>Cargando documento...</span>
        </div>
      )}

      {error && !cargando && (
        <div className="alerta alerta-coral" style={{ maxWidth: 420 }}>
          <span>{error}</span>
        </div>
      )}

      {url && !cargando && (
        <div
          className="hoja-contenedor"
          style={{ transform: `scale(${zoom})` }}
        >
          <img
            src={url}
            alt="Documento tributario cargado"
            className="hoja-imagen"
            draggable={false}
          />

          {campos.map((campo) => {
            if (!campo.bbox || campo.bbox.length !== 4) return null;
            const ymin = Math.max(0, Math.min(1000, campo.bbox[0]));
            const xmin = Math.max(0, Math.min(1000, campo.bbox[1]));
            const ymax = Math.max(0, Math.min(1000, campo.bbox[2]));
            const xmax = Math.max(0, Math.min(1000, campo.bbox[3]));
            if (ymax <= ymin || xmax <= xmin) return null;

            const tieneError =
              camposConError.has(campo.nombre) ||
              (!campo.corregido && camposBajaConfianza.has(campo.nombre));
            const esActivo = campoActivo === campo.nombre;

            let clase = "bbox-overlay";
            if (tieneError) {
              clase += " bbox-error";
            } else if (campo.corregido) {
              clase += " bbox-verde";
            }

            const mostrarPill =
              tieneError ||
              esActivo ||
              campo.nombre === "rut_emisor" ||
              campo.nombre === "fecha_emision" ||
              campo.nombre === "total";

            // Ubicar etiqueta fuera del recuadro sin tapar el valor ni montos vecinos
            let posPill = "bbox-pill-arriba";
            if (campo.nombre === "rut_emisor") {
              posPill = ymin < 60 ? "bbox-pill-izquierda" : "bbox-pill-arriba";
            } else if (campo.nombre === "fecha_emision") {
              posPill = xmax > 820 ? "bbox-pill-izquierda" : "bbox-pill-derecha";
            } else if (campo.nombre === "neto" || campo.nombre === "iva") {
              posPill = xmin > 260 ? "bbox-pill-izquierda" : "bbox-pill-derecha";
            } else if (campo.nombre === "total") {
              posPill = ymax > 940 ? "bbox-pill-izquierda" : "bbox-pill-abajo";
            } else if (tieneError) {
              posPill = xmin > 520 ? "bbox-pill-izquierda" : "bbox-pill-arriba";
            }

            const conf = campo.corregido ? 100 : (campo.confianza ?? 0);

            return (
              <button
                key={campo.id}
                type="button"
                className={clase}
                title={`${nombreCampoLegible(campo.nombre)}: confianza ${conf} %`}
                onClick={() => onSeleccionarCampo(campo.nombre)}
                style={{
                  top: `${ymin / 10}%`,
                  left: `${xmin / 10}%`,
                  height: `${(ymax - ymin) / 10}%`,
                  width: `${(xmax - xmin) / 10}%`,
                  padding: 0,
                  outline: esActivo ? "2px solid #ffffff" : undefined,
                }}
              >
                {mostrarPill && (
                  <span
                    className={`bbox-pill ${posPill}${tieneError ? " bbox-pill-error" : ""}`}
                  >
                    {conf} %
                    {tieneError ? " · revisar" : ""}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

      <div className="visor-leyenda">
        <span className="leyenda-item">
          <span className="leyenda-cuadro" />
          <span>Leído por la IA</span>
        </span>
        <span className="leyenda-item">
          <span className="leyenda-cuadro coral" />
          <span>Necesita tu revisión</span>
        </span>
        <span className="leyenda-item">
          <span>Ampliar:</span>
          <button
            type="button"
            className="btn btn-contorno btn-sm"
            style={{ padding: "2px 8px", fontSize: 12 }}
            onClick={() => setZoom((z) => Math.max(0.8, Number((z - 0.2).toFixed(2))))}
          >
            -
          </button>
          <span className="mono">{Math.round(zoom * 100)} %</span>
          <button
            type="button"
            className="btn btn-contorno btn-sm"
            style={{ padding: "2px 8px", fontSize: 12 }}
            onClick={() => setZoom((z) => Math.min(2.6, Number((z + 0.2).toFixed(2))))}
          >
            +
          </button>
          {zoom !== 1 && (
            <button
              type="button"
              className="btn btn-contorno btn-sm"
              style={{ padding: "2px 8px", fontSize: 12 }}
              onClick={() => setZoom(1)}
            >
              100 %
            </button>
          )}
        </span>
      </div>
    </div>
  );
}
