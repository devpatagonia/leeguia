import { useEffect, useRef, useState } from "react";
import { useProtectedImageUrl } from "./ProtectedImage";
import { nombreCampoLegible } from "../utils/formato";

interface RecorteCampoProps {
  documentoId: number;
  origen: "foto" | "pdf" | "xml";
  nombreCampo: string;
  bbox: [number, number, number, number] | null;
  compacto?: boolean;
}

export function RecorteCampo({
  documentoId,
  origen,
  nombreCampo,
  bbox,
  compacto = false,
}: RecorteCampoProps) {
  const { url, cargando, error } = useProtectedImageUrl(origen === "xml" ? null : documentoId);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [zoomPct, setZoomPct] = useState(250);

  useEffect(() => {
    if (!url || !canvasRef.current) return;

    const img = new Image();
    img.onload = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const natW = img.naturalWidth;
      const natH = img.naturalHeight;

      // Area de recorte con contexto alrededor del bbox [ymin, xmin, ymax, xmax] (0..1000)
      let sx = 0;
      let sy = 0;
      let sw = natW;
      let sh = natH;
      let boxRel: [number, number, number, number] | null = null;

      if (bbox && bbox.length === 4 && bbox[2] > bbox[0] && bbox[3] > bbox[1]) {
        const [ymin, xmin, ymax, xmax] = bbox;
        const cy = ((ymin + ymax) / 2 / 1000) * natH;
        const bh = ((ymax - ymin) / 1000) * natH;

        // Mostrar contexto horizontal amplio (como en P3b: NETO / IVA / TOTAL completo)
        sw = Math.min(natW, Math.max(natW * 0.88, ((xmax - xmin) / 1000) * natW * 2.4));
        sh = Math.min(natH, Math.max(bh * 4.8, sw * (compacto ? 0.36 : 0.42)));

        const cx = ((xmin + xmax) / 2 / 1000) * natW;
        sx = Math.max(0, Math.min(natW - sw, cx - sw * 0.65));
        sy = Math.max(0, Math.min(natH - sh, cy - sh * 0.52));

        const bx = (xmin / 1000) * natW - sx;
        const by = (ymin / 1000) * natH - sy;
        const bw = ((xmax - xmin) / 1000) * natW;
        boxRel = [bx, by, bw, bh];

        setZoomPct(Math.round((natW / sw) * 200));
      } else {
        setZoomPct(100);
      }

      const outW = compacto ? 640 : 920;
      const outH = Math.max(160, Math.round(outW * (sh / sw)));
      canvas.width = outW;
      canvas.height = outH;

      ctx.fillStyle = "#f5f1e6";
      ctx.fillRect(0, 0, outW, outH);
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, outW, outH);

      if (boxRel) {
        const scaleX = outW / sw;
        const scaleY = outH / sh;
        ctx.strokeStyle = "#e86b5a";
        ctx.lineWidth = 3;
        ctx.fillStyle = "rgba(232, 107, 90, 0.12)";
        const rx = boxRel[0] * scaleX - 4;
        const ry = boxRel[1] * scaleY - 3;
        const rw = boxRel[2] * scaleX + 8;
        const rh = boxRel[3] * scaleY + 6;
        ctx.fillRect(rx, ry, rw, rh);
        ctx.strokeRect(rx, ry, rw, rh);
      }
    };
    img.src = url;
  }, [url, bbox, compacto]);

  if (origen === "xml") {
    return null;
  }

  if (cargando) {
    return (
      <div style={{ padding: 24, display: "flex", alignItems: "center", gap: 10, color: "var(--texto-secundario)" }}>
        <span className="spinner" />
        <span>Preparando recorte...</span>
      </div>
    );
  }

  if (error || !url) {
    return (
      <div className="alerta alerta-coral">
        <span>{error || "No se pudo cargar la imagen."}</span>
      </div>
    );
  }

  if (compacto) {
    return (
      <div
        style={{
          borderRadius: 6,
          overflow: "hidden",
          border: "1.5px solid var(--coral)",
          backgroundColor: "var(--papel)",
        }}
      >
        <canvas ref={canvasRef} style={{ width: "100%", height: "auto", display: "block" }} />
      </div>
    );
  }

  return (
    <div className="recorte-marco-fondo">
      <div className="recorte-fondo-oscuro">
        <img
          src={url}
          alt=""
          style={{ maxHeight: "82vh", maxWidth: "100%", objectFit: "contain" }}
        />
      </div>

      <div className="recorte-escena" style={{ position: "relative", zIndex: 2 }}>
        <div
          style={{
            borderRadius: 4,
            overflow: "hidden",
            border: "2px solid var(--coral)",
            boxShadow: "0 28px 70px rgba(0, 0, 0, 0.78)",
            backgroundColor: "var(--papel)",
          }}
        >
          <canvas ref={canvasRef} style={{ width: "100%", height: "auto", display: "block" }} />
        </div>
        <div className="recorte-pie">
          <span>Recorte de {nombreCampoLegible(nombreCampo).toLowerCase()} en la foto original</span>
          <span className="mono">Zoom {zoomPct} %</span>
        </div>
      </div>
    </div>
  );
}
