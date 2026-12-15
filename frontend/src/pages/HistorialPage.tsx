import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  exportarCsvApi,
  listarDocumentosApi,
  obtenerDocumentoApi,
} from "../api/endpoints";
import type { DocumentoResumen } from "../api/types";
import { ProtectedImage } from "../components/ProtectedImage";
import {
  etiquetaGrupoDia,
  formatCLP,
  formatDecimalCL,
  formatHora,
  formatearValorCampo,
  mensajeDuplicado,
  nombreCampoLegible,
  tituloDocumentoCorto,
} from "../utils/formato";

export function HistorialPage() {
  const navigate = useNavigate();

  const [busqueda, setBusqueda] = useState("");
  const [estadoFiltro, setEstadoFiltro] = useState("");
  const [fuenteFiltro, setFuenteFiltro] = useState<"" | "ia" | "xml">("");
  const [fechaDesde, setFechaDesde] = useState("");
  const [fechaHasta, setFechaHasta] = useState("");
  const [pagina, setPagina] = useState(1);
  const [seleccionadoId, setSeleccionadoId] = useState<number | null>(null);
  const [exportando, setExportando] = useState(false);
  const [errorExport, setErrorExport] = useState<string | null>(null);

  const { data: listaData, isLoading } = useQuery({
    queryKey: [
      "documentos",
      "historial",
      { busqueda, estadoFiltro, fechaDesde, fechaHasta, pagina },
    ],
    queryFn: () =>
      listarDocumentosApi({
        q: busqueda.trim() || undefined,
        estado: estadoFiltro || undefined,
        fecha_desde: fechaDesde || undefined,
        fecha_hasta: fechaHasta || undefined,
        pagina,
        por_pagina: 30,
      }),
  });

  const documentosFiltrados = useMemo(() => {
    const base = listaData?.items ?? [];
    if (!fuenteFiltro) return base;
    return base.filter((d) => d.fuente === fuenteFiltro);
  }, [listaData, fuenteFiltro]);

  useEffect(() => {
    if (documentosFiltrados.length === 0) {
      setSeleccionadoId(null);
      return;
    }
    if (!seleccionadoId || !documentosFiltrados.some((d) => d.id === seleccionadoId)) {
      setSeleccionadoId(documentosFiltrados[0].id);
    }
  }, [documentosFiltrados, seleccionadoId]);

  const { data: detalle, isLoading: cargandoDetalle } = useQuery({
    queryKey: ["documento", seleccionadoId],
    queryFn: () => obtenerDocumentoApi(seleccionadoId as number),
    enabled: Boolean(seleccionadoId),
  });

  const gruposPorDia = useMemo(() => {
    const mapa = new Map<string, DocumentoResumen[]>();
    for (const doc of documentosFiltrados) {
      const clave = etiquetaGrupoDia(doc.subido_en);
      const lista = mapa.get(clave) ?? [];
      lista.push(doc);
      mapa.set(clave, lista);
    }
    return Array.from(mapa.entries());
  }, [documentosFiltrados]);

  async function manejarExportarCsv() {
    setErrorExport(null);
    setExportando(true);
    try {
      const blob = await exportarCsvApi({
        q: busqueda.trim() || undefined,
        fecha_desde: fechaDesde || undefined,
        fecha_hasta: fechaHasta || undefined,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "documentos_validados.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorExport(
        err instanceof Error ? err.message : "No se pudo exportar el CSV."
      );
    } finally {
      setExportando(false);
    }
  }

  function renderEstadoFila(doc: DocumentoResumen) {
    if (doc.estado === "validado") {
      if (doc.campos_corregidos > 0) {
        return (
          <span className="cola-estado">
            <span className="estado-rombo" style={{ backgroundColor: "var(--coral)" }} />
            <span>
              Corregida, {doc.campos_corregidos}{" "}
              {doc.campos_corregidos === 1 ? "dato" : "datos"}
            </span>
          </span>
        );
      }
      return (
        <span className="cola-estado">
          <span className="estado-dot" style={{ backgroundColor: "var(--verde)" }} />
          <span>Confirmada</span>
        </span>
      );
    }
    if (doc.estado === "por_revisar") {
      return (
        <span className="cola-estado">
          <span className="estado-dot" style={{ backgroundColor: "var(--ambar)" }} />
          <span>Pendiente</span>
        </span>
      );
    }
    if (doc.estado === "listo") {
      return (
        <span className="cola-estado">
          <span className="estado-dot" style={{ backgroundColor: "var(--verde)" }} />
          <span>Lista</span>
        </span>
      );
    }
    if (doc.estado === "descartado") {
      return (
        <span className="cola-estado" style={{ color: "var(--texto-apagado)" }}>
          <span className="estado-dot" style={{ backgroundColor: "var(--texto-apagado)" }} />
          <span>Descartada</span>
        </span>
      );
    }
    if (doc.estado === "rechazado") {
      return (
        <span className="cola-estado" style={{ color: "var(--coral)" }}>
          <span className="estado-rombo" style={{ backgroundColor: "var(--coral)" }} />
          <span>Rechazada</span>
        </span>
      );
    }
    if (doc.estado === "requiere_nueva_foto") {
      return (
        <span className="cola-estado" style={{ color: "var(--coral)" }}>
          <span className="estado-rombo" style={{ backgroundColor: "var(--coral)" }} />
          <span>Requiere nueva foto</span>
        </span>
      );
    }
    if (doc.estado === "error") {
      return (
        <span className="cola-estado" style={{ color: "var(--coral)" }}>
          <span className="estado-rombo" style={{ backgroundColor: "var(--coral)" }} />
          <span>Error</span>
        </span>
      );
    }
    return (
      <span className="cola-estado">
        <span className="estado-dot" style={{ backgroundColor: "var(--ambar)" }} />
        <span>Procesando</span>
      </span>
    );
  }

  return (
    <div className="historial-layout">
      <section className="historial-lista-col">
        <div className="historial-header">
          <div>
            <h1>Historial</h1>
            <p style={{ margin: "4px 0 0", color: "var(--texto-secundario)", fontSize: 13.5 }}>
              {listaData ? `${listaData.total} documentos registrados` : "Cargando registro..."}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-contorno btn-sm"
            disabled={exportando}
            onClick={manejarExportarCsv}
          >
            {exportando ? "Exportando..." : "Exportar CSV"}
          </button>
        </div>

        {errorExport && (
          <div className="alerta alerta-coral" role="alert">
            <span>{errorExport}</span>
          </div>
        )}

        <div className="filtros-bar">
          <input
            type="search"
            className="input-texto input-busqueda"
            placeholder="Buscar por proveedor, RUT o folio"
            value={busqueda}
            onChange={(e) => {
              setBusqueda(e.target.value);
              setPagina(1);
            }}
          />

          <input
            type="date"
            className="input-texto input-fecha"
            aria-label="Fecha desde"
            value={fechaDesde}
            onChange={(e) => {
              setFechaDesde(e.target.value);
              setPagina(1);
            }}
          />

          <input
            type="date"
            className="input-texto input-fecha"
            aria-label="Fecha hasta"
            value={fechaHasta}
            onChange={(e) => {
              setFechaHasta(e.target.value);
              setPagina(1);
            }}
          />

          <select
            className="select-texto select-filtro"
            aria-label="Filtrar por estado"
            value={estadoFiltro}
            onChange={(e) => {
              setEstadoFiltro(e.target.value);
              setPagina(1);
            }}
          >
            <option value="">Todos los estados</option>
            <option value="validado">Confirmados</option>
            <option value="por_revisar">Por revisar</option>
            <option value="listo">Listos</option>
            <option value="rechazado">Rechazados</option>
            <option value="requiere_nueva_foto">Requiere nueva foto</option>
            <option value="descartado">Descartados</option>
            <option value="error">Con error</option>
          </select>

          <select
            className="select-texto select-filtro"
            aria-label="Filtrar por origen"
            value={fuenteFiltro}
            onChange={(e) => setFuenteFiltro(e.target.value as "" | "ia" | "xml")}
          >
            <option value="">IA y XML</option>
            <option value="ia">Solo IA</option>
            <option value="xml">Solo XML</option>
          </select>
        </div>

        <div>
          <div className="tabla-cabecera">
            <span>Proveedor</span>
            <span>Folio</span>
            <span style={{ textAlign: "right" }}>Total</span>
            <span style={{ textAlign: "center" }}>Origen</span>
            <span>Estado</span>
            <span style={{ textAlign: "right" }}>Tiempo</span>
          </div>

          {isLoading && (
            <div style={{ padding: "28px 12px", display: "flex", gap: 10, color: "var(--texto-secundario)" }}>
              <span className="spinner" />
              <span>Cargando historial...</span>
            </div>
          )}

          {!isLoading && documentosFiltrados.length === 0 && (
            <div style={{ padding: "36px 12px", color: "var(--texto-apagado)", textAlign: "center" }}>
              No se encontraron documentos con los filtros seleccionados.
            </div>
          )}

          {gruposPorDia.map(([etiquetaDia, docs]) => (
            <div key={etiquetaDia}>
              <div className="grupo-dia-titulo">{etiquetaDia}</div>
              {docs.map((doc) => {
                const activo = doc.id === seleccionadoId;
                return (
                  <div
                    key={doc.id}
                    className={`historial-fila${activo ? " seleccionada" : ""}`}
                    onClick={() => setSeleccionadoId(doc.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") setSeleccionadoId(doc.id);
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, color: "var(--texto-principal)" }}>
                        {doc.razon_social_emisor || `Documento #${doc.id}`}
                      </div>
                      <div style={{ fontSize: 12, color: "var(--texto-apagado)" }}>
                        {doc.tipo_documento === "factura"
                          ? "Factura"
                          : doc.tipo_documento === "guia_despacho"
                            ? "Guía de despacho"
                            : doc.origen.toUpperCase()}
                      </div>
                    </div>

                    <div className="mono">{doc.folio || "-"}</div>

                    <div className="mono" style={{ textAlign: "right" }}>
                      {doc.total !== null ? formatCLP(doc.total) : "-"}
                    </div>

                    <div style={{ textAlign: "center" }}>
                      <span
                        className={`badge-origen ${
                          doc.fuente === "xml" ? "badge-origen-xml" : "badge-origen-ia"
                        }`}
                      >
                        {doc.fuente.toUpperCase()}
                      </span>
                    </div>

                    <div>{renderEstadoFila(doc)}</div>

                    <div className="mono" style={{ textAlign: "right", color: "var(--texto-secundario)" }}>
                      {doc.tiempo_validacion_min !== null
                        ? `${formatDecimalCL(doc.tiempo_validacion_min, 1)} min`
                        : "-"}
                    </div>
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        {listaData && listaData.total_paginas > 1 && (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 12 }}>
            <span style={{ fontSize: 13, color: "var(--texto-secundario)" }}>
              Página {listaData.pagina} de {listaData.total_paginas}
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className="btn btn-contorno btn-sm"
                disabled={pagina <= 1}
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
              >
                Anterior
              </button>
              <button
                type="button"
                className="btn btn-contorno btn-sm"
                disabled={pagina >= listaData.total_paginas}
                onClick={() => setPagina((p) => p + 1)}
              >
                Siguiente
              </button>
            </div>
          </div>
        )}
      </section>

      <aside className="historial-inspector">
        {!seleccionadoId && (
          <div style={{ color: "var(--texto-apagado)", fontSize: 13, paddingTop: 24 }}>
            Selecciona una fila para ver la vista previa, la trazabilidad y los cambios.
          </div>
        )}

        {seleccionadoId && cargandoDetalle && (
          <div style={{ display: "flex", gap: 10, color: "var(--texto-secundario)", paddingTop: 24 }}>
            <span className="spinner" />
            <span>Cargando detalle...</span>
          </div>
        )}

        {detalle && !cargandoDetalle && (
          <>
            <div className="inspector-preview">
              {detalle.origen === "xml" ? (
                <div style={{ padding: "28px 16px", textAlign: "center" }}>
                  <div className="badge-origen badge-origen-xml" style={{ marginBottom: 8 }}>
                    XML DEL SII
                  </div>
                  <div style={{ fontSize: 12.5, color: "var(--texto-secundario)" }}>
                    Importado directamente sin imagen ni IA.
                  </div>
                </div>
              ) : (
                <ProtectedImage
                  documentoId={detalle.id}
                  alt={`Vista previa documento ${detalle.id}`}
                />
              )}
            </div>

            <div>
              <h2 style={{ margin: 0, fontSize: 21, fontWeight: 700 }}>
                {tituloDocumentoCorto(
                  detalle.campos.find((c) => c.nombre === "tipo_documento")?.valor_efectivo,
                  detalle.campos.find((c) => c.nombre === "folio")?.valor_efectivo,
                  detalle.id
                )}
              </h2>
              <div style={{ color: "var(--texto-secundario)", fontSize: 13.5, marginTop: 2 }}>
                {detalle.campos.find((c) => c.nombre === "razon_social_emisor")?.valor_efectivo ||
                  "Sin emisor"}
              </div>
            </div>

            {detalle.duplicado_info && detalle.estado !== "descartado" && (
              <div className="alerta alerta-ambar" style={{ fontSize: 12.5 }}>
                <span>{mensajeDuplicado(detalle.duplicado_info)}</span>
              </div>
            )}

            {detalle.estado === "requiere_nueva_foto" && (
              <div className="alerta alerta-coral" style={{ fontSize: 12.5 }}>
                <span>
                  {detalle.mensaje_error || "Se solicitó otra foto a bodega."}
                </span>
              </div>
            )}

            {detalle.estado === "rechazado" && (
              <div className="alerta alerta-coral" style={{ fontSize: 12.5 }}>
                <span>
                  <strong>Documento rechazado:</strong>{" "}
                  {detalle.mensaje_error || "Error del proveedor."}
                </span>
              </div>
            )}

            {detalle.estado === "descartado" && (
              <div className="alerta alerta-ambar" style={{ fontSize: 12.5 }}>
                <span>Documento descartado.</span>
              </div>
            )}

            <div style={{ borderTop: "1px solid var(--border-sutil)", paddingTop: 12 }}>
              <div className="inspector-kv">
                <span style={{ color: "var(--texto-secundario)" }}>Subida</span>
                <span>
                  {detalle.usuario_nombre || "Usuaria"}, {formatHora(detalle.subido_en)}
                </span>
              </div>
              <div className="inspector-kv">
                <span style={{ color: "var(--texto-secundario)" }}>Confirmada</span>
                <span>
                  {detalle.validado_en
                    ? `${detalle.usuario_nombre || "Usuaria"}, ${formatHora(detalle.validado_en)}`
                    : "Pendiente"}
                </span>
              </div>
              <div className="inspector-kv">
                <span style={{ color: "var(--texto-secundario)" }}>Tiempo</span>
                <span className="mono">
                  {detalle.tiempo_validacion_min !== null
                    ? `${formatDecimalCL(detalle.tiempo_validacion_min, 1)} min`
                    : "-"}
                </span>
              </div>
              <div className="inspector-kv">
                <span style={{ color: "var(--texto-secundario)" }}>Origen</span>
                <span className="mono">
                  {detalle.fuente === "xml"
                    ? "XML (sin IA)"
                    : `${detalle.proveedor_ia || "IA"} · ${detalle.modelo_ia || "-"}`}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: 13, color: "var(--texto-secundario)", marginBottom: 6 }}>
                Cambios
              </div>
              {detalle.correcciones.length === 0 ? (
                <div style={{ fontSize: 12.5, color: "var(--texto-apagado)" }}>
                  Sin correcciones manuales registradas.
                </div>
              ) : (
                detalle.correcciones.map((corr) => (
                  <div key={corr.id} className="cambio-bloque">
                    <div style={{ fontSize: 13.5 }}>
                      <strong>{nombreCampoLegible(corr.campo_nombre)}</strong>{" "}
                      <span
                        className="mono"
                        style={{ color: "var(--coral)", textDecoration: "line-through" }}
                      >
                        {formatearValorCampo(corr.campo_nombre, corr.valor_anterior)}
                      </span>{" "}
                      a{" "}
                      <span className="mono" style={{ color: "var(--verde)", fontWeight: 600 }}>
                        {formatearValorCampo(corr.campo_nombre, corr.valor_nuevo)}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--texto-apagado)", marginTop: 2 }}>
                      {corr.usuario_nombre || "Usuaria"}, {formatHora(corr.creado_en)} ·{" "}
                      {corr.motivo === "error_documento"
                        ? "Error del documento"
                        : "Lectura de IA"}
                    </div>
                  </div>
                ))
              )}
            </div>

            <button
              type="button"
              className="btn btn-contorno btn-sm"
              style={{ alignSelf: "flex-start" }}
              onClick={() => navigate(`/documentos/${detalle.id}`)}
            >
              Abrir documento
            </button>
          </>
        )}
      </aside>
    </div>
  );
}
