import { useMemo, useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import {
  importarXmlApi,
  listarDocumentosApi,
  subirDocumentoApi,
} from "../api/endpoints";
import type { DocumentoDetalle, DocumentoResumen } from "../api/types";
import {
  IconoCheckVerde,
  IconoDocumentoSubir,
  IconoEncuadre,
  IconoLuz,
  IconoParalelo,
} from "../components/Icons";
import {
  esMensajeServicioOcupado,
  esMismoDiaLocal,
  mensajeDuplicado,
  tituloDocumentoCorto,
} from "../utils/formato";

interface SubidaEnCurso {
  tempId: string;
  nombreArchivo: string;
  archivo: File;
  esXml: boolean;
  estado: "leyendo" | "error";
  mensajeError?: string;
}

type TabCola = "pendientes" | "confirmados" | "rechazados";

export function SubirPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const inputArchivoRef = useRef<HTMLInputElement>(null);
  const inputPdfRef = useRef<HTMLInputElement>(null);
  const inputCamaraRef = useRef<HTMLInputElement>(null);
  const inputXmlRef = useRef<HTMLInputElement>(null);

  const [arrastrando, setArrastrando] = useState(false);
  const [tipoMovil, setTipoMovil] = useState<"guia" | "factura">("guia");
  const [tabCola, setTabCola] = useState<TabCola>("pendientes");
  const [subidasActivas, setSubidasActivas] = useState<SubidaEnCurso[]>([]);
  const [ultimoDocumento, setUltimoDocumento] = useState<DocumentoDetalle | null>(null);
  const [avisoError, setAvisoError] = useState<string | null>(null);

  const { data: listaDocs, isLoading: cargandoCola } = useQuery({
    queryKey: ["documentos", "cola_subir"],
    queryFn: () => listarDocumentosApi({ por_pagina: 100 }),
    refetchInterval: 15000,
  });

  const docsTodos = listaDocs?.items ?? [];
  const docsHoy = useMemo(
    () => docsTodos.filter((d) => esMismoDiaLocal(d.subido_en)),
    [docsTodos]
  );
  const hayDocsHoy = docsHoy.length > 0;
  const colaMostrada = hayDocsHoy ? docsHoy : docsTodos.slice(0, 12);
  const tituloCola = hayDocsHoy ? "Subidos hoy" : "Documentos recientes";

  const docsPendientes = useMemo(
    () =>
      colaMostrada.filter(
        (d) =>
          d.estado === "procesando" ||
          d.estado === "por_revisar" ||
          d.estado === "listo" ||
          d.estado === "error" ||
          d.estado === "requiere_nueva_foto"
      ),
    [colaMostrada]
  );

  const docsConfirmados = useMemo(
    () => colaMostrada.filter((d) => d.estado === "validado"),
    [colaMostrada]
  );

  const docsRechazados = useMemo(
    () =>
      colaMostrada.filter(
        (d) => d.estado === "rechazado" || d.estado === "descartado"
      ),
    [colaMostrada]
  );

  const totalCola = colaMostrada.length + subidasActivas.length;
  const resueltosCount = docsConfirmados.length + docsRechazados.length;
  const progresoPct = totalCola > 0 ? Math.round((resueltosCount / totalCola) * 100) : 0;
  const countPendientesTab = subidasActivas.length + docsPendientes.length;

  const docsTabActivo =
    tabCola === "pendientes"
      ? docsPendientes
      : tabCola === "confirmados"
        ? docsConfirmados
        : docsRechazados;

  function invalidarListas() {
    queryClient.invalidateQueries({ queryKey: ["documentos"] });
    queryClient.invalidateQueries({ queryKey: ["metricas"] });
  }

  async function procesarArchivo(archivo: File, esXml: boolean) {
    setAvisoError(null);
    setTabCola("pendientes");
    const tempId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

    setSubidasActivas((prev) => [
      {
        tempId,
        nombreArchivo: archivo.name,
        archivo,
        esXml,
        estado: "leyendo",
      },
      ...prev,
    ]);

    try {
      const creado = esXml
        ? await importarXmlApi(archivo)
        : await subirDocumentoApi(archivo);

      setSubidasActivas((prev) => prev.filter((item) => item.tempId !== tempId));
      setUltimoDocumento(creado);
      invalidarListas();

      if (creado.estado === "error") {
        const ocupado = esMensajeServicioOcupado(creado.mensaje_error);
        setAvisoError(
          ocupado
            ? "El servicio de lectura está ocupado. Puedes reintentar con el mismo archivo."
            : creado.mensaje_error || "No se pudo leer el documento."
        );
      }
    } catch (err) {
      const msg =
        err instanceof ApiError && err.esServicioOcupado
          ? "El servicio de lectura está ocupado."
          : err instanceof Error
            ? err.message
            : "Error al subir el documento.";

      setSubidasActivas((prev) =>
        prev.map((item) =>
          item.tempId === tempId
            ? { ...item, estado: "error", mensajeError: msg }
            : item
        )
      );
      setAvisoError(msg);
    }
  }

  function manejarSeleccionArchivos(files: FileList | null, esXml = false) {
    if (!files || files.length === 0) return;
    Array.from(files).forEach((file) => {
      const detectadoXml = esXml || file.name.toLowerCase().endsWith(".xml");
      void procesarArchivo(file, detectadoXml);
    });
  }

  function manejarDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setArrastrando(false);
    manejarSeleccionArchivos(e.dataTransfer.files, false);
  }

  function reintentarSubida(item: SubidaEnCurso) {
    setSubidasActivas((prev) => prev.filter((x) => x.tempId !== item.tempId));
    void procesarArchivo(item.archivo, item.esXml);
  }

  function renderEstadoCola(doc: DocumentoResumen) {
    if (doc.estado === "procesando") {
      return (
        <span className="cola-estado">
          <span className="estado-dot" style={{ backgroundColor: "var(--ambar)" }} />
          <span>Leyendo</span>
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
          <span>Requiere foto</span>
        </span>
      );
    }
    if (doc.estado === "error") {
      return (
        <span className="cola-estado" style={{ color: "var(--coral)" }}>
          <span className="estado-rombo" style={{ backgroundColor: "var(--coral)" }} />
          <span>Error de lectura</span>
        </span>
      );
    }
    if (doc.estado === "por_revisar") {
      const n = doc.campos_dudosos || 1;
      return (
        <span className="cola-estado">
          <span className="estado-rombo" style={{ backgroundColor: "var(--coral)" }} />
          <span>{n === 1 ? "Revisar 1 dato" : `Revisar ${n} datos`}</span>
        </span>
      );
    }
    if (doc.estado === "validado") {
      return (
        <span className="cola-estado">
          <span className="estado-dot" style={{ backgroundColor: "var(--verde)" }} />
          <span>Confirmada</span>
        </span>
      );
    }
    if (doc.fuente === "xml") {
      return (
        <span className="cola-estado">
          <span className="estado-cuadro" style={{ backgroundColor: "var(--azul-xml)" }} />
          <span>XML, sin IA</span>
        </span>
      );
    }
    return (
      <span className="cola-estado">
        <span className="estado-dot" style={{ backgroundColor: "var(--verde)" }} />
        <span>Lista para confirmar</span>
      </span>
    );
  }

  const haySubidaEnCurso = subidasActivas.some((s) => s.estado === "leyendo");

  return (
    <div className="subir-layout">
      {/* Vista movil fiel a docs/mockups/07-movil.png (intacta <= 768 px) */}
      <section className="movil-solo movil-captura">
        <div className="movil-selector" role="tablist" aria-label="Tipo de documento">
          <button
            type="button"
            role="tab"
            aria-selected={tipoMovil === "guia"}
            className={`movil-selector-btn${tipoMovil === "guia" ? " activo" : ""}`}
            onClick={() => setTipoMovil("guia")}
          >
            Guía
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tipoMovil === "factura"}
            className={`movil-selector-btn${tipoMovil === "factura" ? " activo" : ""}`}
            onClick={() => setTipoMovil("factura")}
          >
            Factura
          </button>
        </div>

        {avisoError && (
          <div className="alerta alerta-coral" style={{ width: "100%" }} role="alert">
            <span>{avisoError}</span>
            <button
              type="button"
              className="btn btn-contorno btn-sm"
              onClick={() => setAvisoError(null)}
            >
              Cerrar
            </button>
          </div>
        )}

        {ultimoDocumento && ultimoDocumento.estado !== "error" && (
          <div className="alerta alerta-verde" style={{ width: "100%", flexWrap: "wrap" }}>
            <span>
              Leído:{" "}
              <strong>
                {tituloDocumentoCorto(
                  ultimoDocumento.campos.find((c) => c.nombre === "tipo_documento")?.valor_efectivo,
                  ultimoDocumento.campos.find((c) => c.nombre === "folio")?.valor_efectivo,
                  ultimoDocumento.id
                )}
              </strong>
            </span>
            <button
              type="button"
              className="btn btn-primario btn-sm"
              onClick={() => navigate(`/documentos/${ultimoDocumento.id}`)}
            >
              Abrir lectura
            </button>
          </div>
        )}

        <div
          className="movil-visor-camara"
          role="button"
          tabIndex={0}
          aria-label="Abrir cámara para fotografiar documento"
          onClick={() => inputCamaraRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              inputCamaraRef.current?.click();
            }
          }}
        >
          <span className="esquina esquina-tl" />
          <span className="esquina esquina-tr" />
          <span className="esquina esquina-bl" />
          <span className="esquina esquina-br" />

          <div className="movil-visor-centro">
            {haySubidaEnCurso ? (
              <div style={{ display: "flex", alignItems: "center", gap: 10, color: "var(--texto-principal)" }}>
                <span className="spinner" />
                <span>Leyendo el documento...</span>
              </div>
            ) : (
              <>
                <IconoDocumentoSubir size={40} />
                <div className="movil-visor-texto">
                  {tipoMovil === "factura"
                    ? "Fotografía la factura completa"
                    : "Fotografía la guía al recibir la carga"}
                </div>
              </>
            )}
          </div>

          <div className="movil-tip-pill">
            <IconoCheckVerde size={16} />
            <span>
              {tipoMovil === "factura"
                ? "Factura completa, buena luz y celular paralelo."
                : "Guía completa, buena luz y celular paralelo."}
            </span>
          </div>
        </div>

        <div className="movil-controles-captura">
          <button
            type="button"
            className="movil-btn-shutter"
            aria-label="Tomar foto con la cámara"
            onClick={() => inputCamaraRef.current?.click()}
          >
            <span className="movil-btn-shutter-interno" />
          </button>

          <div className="movil-links-inf">
            <button
              type="button"
              className="movil-link-btn"
              onClick={() => inputPdfRef.current?.click()}
            >
              Subir PDF
            </button>
            <button
              type="button"
              className="movil-link-btn"
              onClick={() => inputXmlRef.current?.click()}
            >
              Tengo el XML
            </button>
          </div>
        </div>
      </section>

      {/* Vista escritorio (>= 769 px): altura fija, zona de carga siempre centrada */}
      <section className="desktop-solo subir-mesa">
        {avisoError && (
          <div className="alerta alerta-coral subir-alerta-compacta" role="alert">
            <span>{avisoError}</span>
            <button
              type="button"
              className="btn btn-contorno btn-sm"
              onClick={() => setAvisoError(null)}
            >
              Cerrar
            </button>
          </div>
        )}

        {ultimoDocumento && ultimoDocumento.estado !== "error" && (
          <div className="alerta alerta-verde subir-alerta-compacta">
            <span>
              Documento leído:{" "}
              <strong>
                {tituloDocumentoCorto(
                  ultimoDocumento.campos.find((c) => c.nombre === "tipo_documento")?.valor_efectivo,
                  ultimoDocumento.campos.find((c) => c.nombre === "folio")?.valor_efectivo,
                  ultimoDocumento.id
                )}
              </strong>{" "}
              ({ultimoDocumento.duplicado_info
                ? mensajeDuplicado(ultimoDocumento.duplicado_info)
                : ultimoDocumento.estado === "listo"
                  ? "listo para confirmar"
                  : "requiere revisión"}
              ).
            </span>
            <button
              type="button"
              className="btn btn-primario btn-sm"
              onClick={() => navigate(`/documentos/${ultimoDocumento.id}`)}
            >
              Abrir lectura
            </button>
          </div>
        )}

        <div
          className={`dropzone-hoja${arrastrando ? " arrastrando" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setArrastrando(true);
          }}
          onDragLeave={() => setArrastrando(false)}
          onDrop={manejarDrop}
        >
          <span className="esquina esquina-tl" />
          <span className="esquina esquina-tr" />
          <span className="esquina esquina-bl" />
          <span className="esquina esquina-br" />

          <IconoDocumentoSubir size={44} />

          <h1 className="dropzone-titulo">Suelta aquí la foto o el PDF de la guía</h1>
          <p className="dropzone-desc">
            La IA lee los datos en unos segundos y te avisa si algo no cuadra.
          </p>

          <div className="dropzone-acciones">
            <button
              type="button"
              className="btn btn-primario"
              onClick={() => inputArchivoRef.current?.click()}
            >
              Elegir archivo
            </button>
            <button
              type="button"
              className="btn btn-secundario"
              onClick={() => inputCamaraRef.current?.click()}
            >
              Usar la cámara
            </button>
          </div>

          <div className="dropzone-nota">JPG, PNG, WEBP o PDF de una página, hasta 15 MB</div>
        </div>

        <div className="consejos-grid">
          <div className="consejo-item">
            <IconoEncuadre />
            <span>La guía completa, con sus cuatro esquinas</span>
          </div>
          <div className="consejo-item">
            <IconoLuz />
            <span>Buena luz, sin sombra sobre los montos</span>
          </div>
          <div className="consejo-item">
            <IconoParalelo />
            <span>El celular paralelo a la hoja</span>
          </div>
        </div>
      </section>

      {/* Panel derecho flotante con 3 zonas: cabecera fija, lista scrollable, pie fijo */}
      <aside className="subir-sidebar">
        <div className="subir-panel-header">
          <div className="subir-panel-titulo-row">
            <h2 className="sidebar-titulo">{tituloCola}</h2>
            <span className="cola-progreso-texto mono">
              {resueltosCount} de {totalCola} {hayDocsHoy ? "resueltos hoy" : "resueltos"}
            </span>
          </div>

          <div
            className="cola-progreso-track"
            role="progressbar"
            aria-valuenow={progresoPct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Documentos resueltos"
          >
            <div className="cola-progreso-fill" style={{ width: `${progresoPct}%` }} />
          </div>

          <div className="cola-tabs" role="tablist" aria-label="Filtro de cola">
            <button
              type="button"
              role="tab"
              aria-selected={tabCola === "pendientes"}
              className={`cola-tab-btn${tabCola === "pendientes" ? " activo" : ""}`}
              onClick={() => setTabCola("pendientes")}
            >
              <span>Pendientes</span>
              <span
                className={`cola-tab-count${
                  countPendientesTab > 0 ? " con-pendientes" : ""
                }`}
              >
                {countPendientesTab}
              </span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tabCola === "confirmados"}
              className={`cola-tab-btn${tabCola === "confirmados" ? " activo" : ""}`}
              onClick={() => setTabCola("confirmados")}
            >
              <span>Confirmados</span>
              <span className="cola-tab-count">{docsConfirmados.length}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tabCola === "rechazados"}
              className={`cola-tab-btn${tabCola === "rechazados" ? " activo" : ""}`}
              onClick={() => setTabCola("rechazados")}
            >
              <span>Rechazados</span>
              <span className="cola-tab-count">{docsRechazados.length}</span>
            </button>
          </div>
        </div>

        <div className="subir-panel-lista">
          <div className="cola-lista">
            {tabCola === "pendientes" &&
              subidasActivas.map((item) => (
                <div key={item.tempId} className="cola-item" style={{ cursor: "default" }}>
                  <div className="cola-thumb">{item.esXml ? "XML" : "IMG"}</div>
                  <div className="cola-cuerpo">
                    <div className="cola-info">
                      <div className="cola-titulo">{item.nombreArchivo}</div>
                      <div className="cola-sub">
                        {item.estado === "leyendo"
                          ? "Leyendo el documento..."
                          : item.mensajeError || "Error al subir"}
                      </div>
                    </div>
                    {item.estado === "leyendo" ? (
                      <span className="cola-estado">
                        <span className="spinner" />
                        <span>Leyendo</span>
                      </span>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-contorno btn-sm"
                        onClick={() => reintentarSubida(item)}
                      >
                        Reintentar
                      </button>
                    )}
                  </div>
                </div>
              ))}

            {cargandoCola && colaMostrada.length === 0 && (
              <div className="cola-vacio">Cargando cola de documentos...</div>
            )}

            {!cargandoCola &&
              tabCola === "pendientes" &&
              subidasActivas.length === 0 &&
              docsPendientes.length === 0 && (
                <div className="cola-vacio">
                  {colaMostrada.length > 0 ? (
                    <>
                      <div className="cola-vacio-titulo">Todo al día</div>
                      <div>
                        No quedan documentos pendientes. Puedes revisar los confirmados o
                        rechazados en sus pestañas.
                      </div>
                    </>
                  ) : (
                    <div>
                      Todavía no hay documentos subidos. Sube una foto, un PDF o importa un XML.
                    </div>
                  )}
                </div>
              )}

            {!cargandoCola &&
              tabCola === "confirmados" &&
              docsConfirmados.length === 0 && (
                <div className="cola-vacio">
                  Todavía no hay documentos confirmados en esta lista.
                </div>
              )}

            {!cargandoCola &&
              tabCola === "rechazados" &&
              docsRechazados.length === 0 && (
                <div className="cola-vacio">
                  No hay documentos rechazados ni descartados en esta lista.
                </div>
              )}

            {docsTabActivo.map((doc) => (
              <div
                key={doc.id}
                className="cola-item"
                onClick={() => navigate(`/documentos/${doc.id}`)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    navigate(`/documentos/${doc.id}`);
                  }
                }}
              >
                <div className="cola-thumb">
                  {doc.origen === "xml" ? "XML" : doc.origen === "pdf" ? "PDF" : "JPG"}
                </div>
                <div className="cola-cuerpo">
                  <div className="cola-info">
                    <div className="cola-titulo">
                      {tituloDocumentoCorto(doc.tipo_documento, doc.folio, doc.id)}
                    </div>
                    <div className="cola-sub">
                      {doc.razon_social_emisor ||
                        (doc.estado === "error" ? "Fallo al leer el documento" : "Sin emisor")}
                    </div>
                    {doc.duplicado_info && doc.estado !== "descartado" && (
                      <div className="cola-sub" style={{ color: "var(--ambar)", marginTop: 2 }}>
                        {mensajeDuplicado(doc.duplicado_info)}
                      </div>
                    )}
                  </div>
                  {renderEstadoCola(doc)}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="subir-panel-footer desktop-solo">
          <div className="xml-card">
            <div className="xml-card-fila">
              <div>
                <h3>¿El documento trae XML?</h3>
                <p>Se lee sin IA y no necesita revisión.</p>
              </div>
              <button
                type="button"
                className="btn btn-secundario btn-sm"
                onClick={() => inputXmlRef.current?.click()}
              >
                Importar XML
              </button>
            </div>
          </div>
        </div>
      </aside>

      {/* Inputs compartidos para escritorio y movil */}
      <input
        ref={inputArchivoRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,application/pdf"
        multiple
        hidden
        onChange={(e) => {
          manejarSeleccionArchivos(e.target.files, false);
          e.target.value = "";
        }}
      />

      <input
        ref={inputPdfRef}
        type="file"
        accept="application/pdf,image/jpeg,image/png,image/webp"
        hidden
        onChange={(e) => {
          manejarSeleccionArchivos(e.target.files, false);
          e.target.value = "";
        }}
      />

      <input
        ref={inputCamaraRef}
        type="file"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => {
          manejarSeleccionArchivos(e.target.files, false);
          e.target.value = "";
        }}
      />

      <input
        ref={inputXmlRef}
        type="file"
        accept=".xml,application/xml,text/xml"
        hidden
        onChange={(e) => {
          manejarSeleccionArchivos(e.target.files, true);
          e.target.value = "";
        }}
      />
    </div>
  );
}
