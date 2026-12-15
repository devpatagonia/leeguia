import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import {
  corregirCampoApi,
  listarDocumentosApi,
  obtenerDocumentoApi,
  subirDocumentoApi,
  validarDocumentoApi,
} from "../api/endpoints";
import type { DocumentoDetalle, ResultadoRegla } from "../api/types";
import { DocumentoConBbox } from "../components/DocumentoConBbox";
import {
  IconoAdvertenciaAmbar,
  IconoCheckVerde,
  IconoErrorCoral,
} from "../components/Icons";
import { RecorteCampo } from "../components/RecorteCampo";
import {
  esMensajeServicioOcupado,
  formatCLP,
  formatDecimalCL,
  formatearValorCampo,
  nombreCampoLegible,
  tituloDocumentoCorto,
} from "../utils/formato";

const CAMPOS_PANEL = [
  "rut_emisor",
  "razon_social_emisor",
  "folio",
  "fecha_emision",
  "neto",
  "iva",
  "total",
];

export function ResultadoPage() {
  const params = useParams<{ id?: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const inputOtraFotoRef = useRef<HTMLInputElement>(null);

  const [campoEnCorreccion, setCampoEnCorreccion] = useState<string | null>(null);
  const [valorInput, setValorInput] = useState("");
  const [errorAccion, setErrorAccion] = useState<string | null>(null);
  const [exitoAccion, setExitoAccion] = useState<string | null>(null);

  const { data: colaData, isLoading: cargandoCola } = useQuery({
    queryKey: ["documentos", "cola_revision"],
    queryFn: () => listarDocumentosApi({ por_pagina: 50 }),
  });

  const cola = colaData?.items ?? [];

  const docIdParam = params.id ? Number(params.id) : null;
  const docIdSeleccionado = useMemo(() => {
    if (docIdParam && !Number.isNaN(docIdParam)) return docIdParam;
    const primeroRevisar = cola.find((d) => d.estado === "por_revisar");
    if (primeroRevisar) return primeroRevisar.id;
    const primeroListo = cola.find((d) => d.estado === "listo");
    if (primeroListo) return primeroListo.id;
    return cola[0]?.id ?? null;
  }, [docIdParam, cola]);

  useEffect(() => {
    if (!docIdParam && docIdSeleccionado) {
      navigate(`/documentos/${docIdSeleccionado}`, { replace: true });
    }
  }, [docIdParam, docIdSeleccionado, navigate]);

  const {
    data: documento,
    isLoading: cargandoDoc,
    error: errorDoc,
    refetch: recargarDoc,
  } = useQuery({
    queryKey: ["documento", docIdSeleccionado],
    queryFn: () => obtenerDocumentoApi(docIdSeleccionado as number),
    enabled: Boolean(docIdSeleccionado),
  });

  // Limpiar modo correccion al cambiar de documento
  useEffect(() => {
    setCampoEnCorreccion(null);
    setErrorAccion(null);
    setExitoAccion(null);
  }, [docIdSeleccionado]);

  const mutCorregir = useMutation({
    mutationFn: ({ campo, valor }: { campo: string; valor: string }) =>
      corregirCampoApi(docIdSeleccionado as number, campo, valor),
    onSuccess: (actualizado) => {
      queryClient.setQueryData(["documento", actualizado.id], actualizado);
      queryClient.invalidateQueries({ queryKey: ["documentos"] });
      queryClient.invalidateQueries({ queryKey: ["metricas"] });
      setCampoEnCorreccion(null);
      setErrorAccion(null);
      setExitoAccion("Valor actualizado y reglas verificadas.");
    },
    onError: (err) => {
      setErrorAccion(err instanceof Error ? err.message : "No se pudo guardar la corrección.");
    },
  });

  const mutValidar = useMutation({
    mutationFn: () => validarDocumentoApi(docIdSeleccionado as number),
    onSuccess: (actualizado) => {
      queryClient.setQueryData(["documento", actualizado.id], actualizado);
      queryClient.invalidateQueries({ queryKey: ["documentos"] });
      queryClient.invalidateQueries({ queryKey: ["metricas"] });
      setErrorAccion(null);
      setExitoAccion("Documento confirmado y guardado en el historial.");
    },
    onError: (err) => {
      setErrorAccion(err instanceof Error ? err.message : "No se pudo confirmar el documento.");
    },
  });

  const mutOtraFoto = useMutation({
    mutationFn: (archivo: File) => subirDocumentoApi(archivo),
    onSuccess: (nuevoDoc) => {
      queryClient.invalidateQueries({ queryKey: ["documentos"] });
      queryClient.invalidateQueries({ queryKey: ["metricas"] });
      navigate(`/documentos/${nuevoDoc.id}`);
    },
    onError: (err) => {
      setErrorAccion(
        err instanceof ApiError && err.esServicioOcupado
          ? "El servicio de lectura está ocupado."
          : err instanceof Error
            ? err.message
            : "No se pudo subir la nueva foto."
      );
    },
  });

  if (cargandoCola || (docIdSeleccionado && cargandoDoc)) {
    return (
      <div className="mesa-visor" style={{ minHeight: "calc(100vh - 60px)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, color: "var(--texto-secundario)" }}>
          <span className="spinner" />
          <span>Cargando lectura del documento...</span>
        </div>
      </div>
    );
  }

  if (!docIdSeleccionado) {
    return (
      <div className="mesa-visor" style={{ minHeight: "calc(100vh - 60px)" }}>
        <div style={{ textAlign: "center", maxWidth: 420 }}>
          <h2 style={{ margin: "0 0 8px" }}>No hay documentos en la cola</h2>
          <p style={{ color: "var(--texto-secundario)", margin: "0 0 20px" }}>
            Sube una foto, un PDF o importa un XML para empezar a validar documentos.
          </p>
          <button type="button" className="btn btn-primario" onClick={() => navigate("/")}>
            Subir documento
          </button>
        </div>
      </div>
    );
  }

  if (errorDoc || !documento) {
    const esOcupado = errorDoc instanceof ApiError && errorDoc.esServicioOcupado;
    return (
      <div className="mesa-visor" style={{ minHeight: "calc(100vh - 60px)" }}>
        <div className="alerta alerta-coral" style={{ maxWidth: 480 }}>
          <span>
            {esOcupado
              ? "El servicio de lectura está ocupado."
              : errorDoc instanceof Error
                ? errorDoc.message
                : "No se encontró el documento."}
          </span>
          <button type="button" className="btn btn-secundario btn-sm" onClick={() => recargarDoc()}>
            Reintentar
          </button>
        </div>
      </div>
    );
  }

  return (
    <VistaResultadoContenido
      documento={documento}
      cola={cola}
      campoEnCorreccion={campoEnCorreccion}
      valorInput={valorInput}
      errorAccion={errorAccion}
      exitoAccion={exitoAccion}
      guardandoCampo={mutCorregir.isPending}
      validando={mutValidar.isPending}
      subiendoOtraFoto={mutOtraFoto.isPending}
      inputOtraFotoRef={inputOtraFotoRef}
      onAbrirCorreccion={(nombre, valorSugeridoOActual) => {
        setErrorAccion(null);
        setExitoAccion(null);
        setCampoEnCorreccion(nombre);
        setValorInput(valorSugeridoOActual);
      }}
      onCerrarCorreccion={() => setCampoEnCorreccion(null)}
      onCambiarValorInput={setValorInput}
      onGuardarCorreccion={(campo, valor) => mutCorregir.mutate({ campo, valor })}
      onValidar={() => mutValidar.mutate()}
      onSubirOtraFoto={(file) => mutOtraFoto.mutate(file)}
      onNavegarDoc={(id) => navigate(`/documentos/${id}`)}
      onIrSubir={() => navigate("/")}
    />
  );
}

interface VistaResultadoContenidoProps {
  documento: DocumentoDetalle;
  cola: Array<{
    id: number;
    estado: string;
    tipo_documento: string | null;
    folio: string | null;
  }>;
  campoEnCorreccion: string | null;
  valorInput: string;
  errorAccion: string | null;
  exitoAccion: string | null;
  guardandoCampo: boolean;
  validando: boolean;
  subiendoOtraFoto: boolean;
  inputOtraFotoRef: React.RefObject<HTMLInputElement | null>;
  onAbrirCorreccion: (nombre: string, valorInicial: string) => void;
  onCerrarCorreccion: () => void;
  onCambiarValorInput: (v: string) => void;
  onGuardarCorreccion: (campo: string, valor: string) => void;
  onValidar: () => void;
  onSubirOtraFoto: (file: File) => void;
  onNavegarDoc: (id: number) => void;
  onIrSubir: () => void;
}

function VistaResultadoContenido({
  documento,
  cola,
  campoEnCorreccion,
  valorInput,
  errorAccion,
  exitoAccion,
  guardandoCampo,
  validando,
  subiendoOtraFoto,
  inputOtraFotoRef,
  onAbrirCorreccion,
  onCerrarCorreccion,
  onCambiarValorInput,
  onGuardarCorreccion,
  onValidar,
  onSubirOtraFoto,
  onNavegarDoc,
  onIrSubir,
}: VistaResultadoContenidoProps) {
  const mapaCampos = useMemo(() => {
    const m = new Map<string, (typeof documento.campos)[number]>();
    documento.campos.forEach((c) => m.set(c.nombre, c));
    return m;
  }, [documento.campos]);

  const erroresPorCampo = useMemo(() => {
    const m = new Map<string, ResultadoRegla>();
    documento.validacion?.errores.forEach((e) => m.set(e.campo, e));
    return m;
  }, [documento.validacion]);

  const camposConError = useMemo(
    () => new Set(documento.validacion?.errores.map((e) => e.campo) ?? []),
    [documento.validacion]
  );

  const camposBajaConf = useMemo(
    () => new Set(documento.validacion?.campos_baja_confianza ?? []),
    [documento.validacion]
  );

  // Primer campo marcado para el boton principal ("Revisar el total", etc.)
  const primerCampoMarcado = useMemo(() => {
    const primeroError = documento.validacion?.errores[0]?.campo;
    if (primeroError) return primeroError;
    const primeroBaja = documento.validacion?.campos_baja_confianza[0];
    if (primeroBaja) return primeroBaja;
    return null;
  }, [documento.validacion]);

  const tipoDoc = mapaCampos.get("tipo_documento")?.valor_efectivo;
  const folio = mapaCampos.get("folio")?.valor_efectivo;
  const emisor = mapaCampos.get("razon_social_emisor")?.valor_efectivo;
  const tituloDoc = tituloDocumentoCorto(tipoDoc, folio, documento.id);
  const textoConfirmar = tipoDoc === "factura" ? "Confirmar factura" : "Confirmar guía";

  const idxActual = cola.findIndex((c) => c.id === documento.id);
  const docAnterior = idxActual > 0 ? cola[idxActual - 1] : null;
  const docSiguiente = idxActual >= 0 && idxActual < cola.length - 1 ? cola[idxActual + 1] : null;

  const totalCampos = documento.campos.length;
  const camposVerificados = documento.campos.filter((c) => {
    if (camposConError.has(c.nombre)) return false;
    if (!c.corregido && camposBajaConf.has(c.nombre)) return false;
    return true;
  }).length;

  const reglasConError = documento.validacion ? !documento.validacion.valida : true;
  const yaValidado = documento.estado === "validado";

  function prepararYAbrirCorreccion(nombre: string) {
    const campo = mapaCampos.get(nombre);
    const reglaFallida = erroresPorCampo.get(nombre);
    const inicial =
      reglaFallida?.valor_sugerido !== null && reglaFallida?.valor_sugerido !== undefined
        ? String(reglaFallida.valor_sugerido)
        : campo?.valor_efectivo ?? "";
    onAbrirCorreccion(nombre, inicial);
  }

  function manejarSubmitCorreccion(e: FormEvent) {
    e.preventDefault();
    if (!campoEnCorreccion) return;
    onGuardarCorreccion(campoEnCorreccion, valorInput.trim());
  }

  // Documento en estado error (ej. 503 o timeout)
  if (documento.estado === "error") {
    const ocupado = esMensajeServicioOcupado(documento.mensaje_error);
    return (
      <div className="resultado-shell">
        <BarraColaStrip
          cola={cola}
          documentoActualId={documento.id}
          tituloDoc={tituloDoc}
          idxActual={idxActual}
          docAnterior={docAnterior}
          docSiguiente={docSiguiente}
          onNavegarDoc={onNavegarDoc}
        />
        <div className="mesa-visor" style={{ flex: 1 }}>
          <div
            style={{
              backgroundColor: "var(--bg-panel)",
              border: "1px solid var(--coral-borde)",
              borderRadius: 10,
              padding: "28px 30px",
              maxWidth: 500,
              width: "100%",
            }}
          >
            <h2 style={{ margin: "0 0 8px", color: "var(--coral)", fontSize: 20 }}>
              {ocupado ? "El servicio de lectura está ocupado" : "Error al leer el documento"}
            </h2>
            <p style={{ margin: "0 0 18px", color: "var(--texto-secundario)", fontSize: 13.5 }}>
              {documento.mensaje_error || "No fue posible extraer los datos de este archivo."}
            </p>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-primario"
                disabled={subiendoOtraFoto}
                onClick={() => inputOtraFotoRef.current?.click()}
              >
                {subiendoOtraFoto ? "Reintentando..." : "Reintentar con otra foto o archivo"}
              </button>
              <button type="button" className="btn btn-secundario" onClick={onIrSubir}>
                Volver a subir
              </button>
            </div>
          </div>
        </div>
        <input
          ref={inputOtraFotoRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,application/pdf"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onSubirOtraFoto(f);
            e.target.value = "";
          }}
        />
      </div>
    );
  }

  // MODO P3b: Correccion enfocada de un campo
  if (campoEnCorreccion) {
    const campoObj = mapaCampos.get(campoEnCorreccion);
    const reglaFallida = erroresPorCampo.get(campoEnCorreccion);
    const valorSugerido = reglaFallida?.valor_sugerido ?? null;
    const etiquetaCampo = nombreCampoLegible(campoEnCorreccion);

    return (
      <div className="resultado-shell">
        <div className="resultado-grid" style={{ flex: 1 }}>
          <div className="mesa-visor" style={{ padding: 24 }}>
            <RecorteCampo
              documentoId={documento.id}
              origen={documento.origen}
              nombreCampo={campoEnCorreccion}
              bbox={campoObj?.bbox ?? null}
            />
          </div>

          <aside className="panel-lectura">
            <div>
              <button
                type="button"
                className="btn btn-contorno btn-sm"
                onClick={onCerrarCorreccion}
                style={{ marginBottom: 14 }}
              >
                Volver a la vista completa
              </button>
              <h2>Revisa {etiquetaCampo.toLowerCase()}</h2>
              <p style={{ margin: "6px 0 0", color: "var(--texto-secundario)", fontSize: 13.5 }}>
                {reglaFallida
                  ? reglaFallida.mensaje
                  : "Compara el valor leído con el recorte de la foto original."}
              </p>
            </div>

            <div>
              <div className="comparacion-fila">
                <span style={{ color: "var(--texto-secundario)", fontSize: 13 }}>
                  Leído por la IA, confianza {campoObj?.confianza ?? 0}
                </span>
                <span className="valor-tachado">
                  {formatearValorCampo(campoEnCorreccion, campoObj?.valor_ia)}
                </span>
              </div>

              {valorSugerido !== null && (
                <div className="comparacion-fila">
                  <span style={{ color: "var(--texto-secundario)", fontSize: 13 }}>
                    Calculado por la regla
                  </span>
                  <span className="valor-sugerido">
                    {formatearValorCampo(campoEnCorreccion, valorSugerido)}
                  </span>
                </div>
              )}
            </div>

            {documento.validacion && (
              <div className="reglas-lista">
                {documento.validacion.resultados
                  .filter((r) => r.severidad === "error")
                  .map((r, i) => (
                    <div key={`${r.regla}-${r.campo}-${i}`} className="regla-linea">
                      {r.aprobada ? <IconoCheckVerde /> : <IconoErrorCoral />}
                      <span
                        style={{
                          color: r.aprobada ? "var(--texto-principal)" : "var(--coral)",
                        }}
                      >
                        {r.mensaje}
                      </span>
                    </div>
                  ))}
              </div>
            )}

            <form
              onSubmit={manejarSubmitCorreccion}
              style={{ display: "flex", flexDirection: "column", gap: 12 }}
            >
              <div>
                <label htmlFor="valor-corregido" className="campo-label">
                  {etiquetaCampo} correcto
                </label>
                <input
                  id="valor-corregido"
                  type="text"
                  className="input-texto mono"
                  value={valorInput}
                  onChange={(e) => onCambiarValorInput(e.target.value)}
                  autoFocus
                  style={{ fontSize: 17, fontWeight: 600 }}
                />
                <div style={{ marginTop: 6, fontSize: 12, color: "var(--texto-apagado)" }}>
                  Puedes usar el valor calculado o escribir el que ves en el documento.
                </div>
              </div>

              {valorSugerido !== null && String(valorSugerido) !== valorInput.trim() && (
                <button
                  type="button"
                  className="btn btn-contorno btn-sm"
                  onClick={() => onCambiarValorInput(String(valorSugerido))}
                >
                  Usar valor sugerido: {formatearValorCampo(campoEnCorreccion, valorSugerido)}
                </button>
              )}

              {errorAccion && (
                <div className="alerta alerta-coral" role="alert">
                  <span>{errorAccion}</span>
                </div>
              )}

              <button
                type="submit"
                className="btn btn-primario btn-ancho"
                disabled={guardandoCampo || !valorInput.trim()}
              >
                {guardandoCampo
                  ? "Guardando y validando..."
                  : `Guardar ${etiquetaCampo.toLowerCase()} y seguir`}
              </button>

              <button
                type="button"
                className="btn btn-secundario btn-ancho"
                disabled={subiendoOtraFoto}
                onClick={() => inputOtraFotoRef.current?.click()}
              >
                {subiendoOtraFoto ? "Subiendo nueva foto..." : "Pedir otra foto a bodega"}
              </button>
            </form>
          </aside>
        </div>

        <input
          ref={inputOtraFotoRef}
          type="file"
          accept="image/*"
          capture="environment"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onSubirOtraFoto(f);
            e.target.value = "";
          }}
        />
      </div>
    );
  }

  // MODO P3: Resultado completo (Desktop) + Vista movil compacta (07-movil)
  const campoDudosoMovil = primerCampoMarcado ? mapaCampos.get(primerCampoMarcado) : null;
  const reglaMovil = primerCampoMarcado ? erroresPorCampo.get(primerCampoMarcado) : null;

  return (
    <div className="resultado-shell">
      <BarraColaStrip
        cola={cola}
        documentoActualId={documento.id}
        tituloDoc={tituloDoc}
        idxActual={idxActual}
        docAnterior={docAnterior}
        docSiguiente={docSiguiente}
        onNavegarDoc={onNavegarDoc}
      />

      {/* Vista movil fiel a 07-movil: recorte del dato dudoso como accion principal */}
      <div className="movil-solo" style={{ padding: "18px 16px 32px" }}>
        <div style={{ fontSize: 13, color: "var(--texto-secundario)" }}>
          {emisor || "Proveedor"}
        </div>
        <h1 style={{ margin: "2px 0 14px", fontSize: 26, fontWeight: 700 }}>{tituloDoc}</h1>

        {documento.origen !== "xml" && (
          <div style={{ marginBottom: 16 }}>
            <RecorteCampo
              documentoId={documento.id}
              origen={documento.origen}
              nombreCampo={primerCampoMarcado || "total"}
              bbox={
                campoDudosoMovil?.bbox ??
                mapaCampos.get("total")?.bbox ??
                null
              }
              compacto
            />
          </div>
        )}

        <div className="lista-campos" style={{ marginBottom: 16 }}>
          {["rut_emisor", "fecha_emision", "neto", "iva", "total"]
            .filter((n) => n !== primerCampoMarcado)
            .map((nombre) => {
              const c = mapaCampos.get(nombre);
              if (!c) return null;
              return (
                <div
                  key={nombre}
                  className="fila-campo"
                  style={{ gridTemplateColumns: "100px 1fr", padding: "10px 4px" }}
                  onClick={() => prepararYAbrirCorreccion(nombre)}
                >
                  <span className="fila-campo-nombre">{nombreCampoLegible(nombre)}</span>
                  <span className="fila-campo-valor mono" style={{ textAlign: "right" }}>
                    {formatearValorCampo(nombre, c.valor_efectivo)}
                  </span>
                </div>
              );
            })}
        </div>

        {primerCampoMarcado && campoDudosoMovil && (
          <div
            style={{
              border: "1.5px solid var(--coral)",
              backgroundColor: "var(--coral-suave)",
              borderRadius: 10,
              padding: 16,
              marginBottom: 16,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
              <strong>{nombreCampoLegible(primerCampoMarcado)} por revisar</strong>
              <span className="valor-tachado" style={{ fontSize: 16 }}>
                {formatearValorCampo(primerCampoMarcado, campoDudosoMovil.valor_efectivo)}
              </span>
            </div>
            <p style={{ margin: "0 0 14px", fontSize: 13, color: "var(--texto-secundario)" }}>
              {reglaMovil?.mensaje || "Confianza baja. Revisa este dato en la guía de papel."}
            </p>
            {reglaMovil?.valor_sugerido !== null && reglaMovil?.valor_sugerido !== undefined ? (
              <button
                type="button"
                className="btn btn-primario btn-ancho"
                disabled={guardandoCampo}
                onClick={() =>
                  onGuardarCorreccion(primerCampoMarcado, String(reglaMovil.valor_sugerido))
                }
              >
                {guardandoCampo
                  ? "Guardando..."
                  : `Es ${formatearValorCampo(primerCampoMarcado, reglaMovil.valor_sugerido)}`}
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primario btn-ancho"
                onClick={() => prepararYAbrirCorreccion(primerCampoMarcado)}
              >
                Corregir {nombreCampoLegible(primerCampoMarcado).toLowerCase()}
              </button>
            )}
          </div>
        )}

        {errorAccion && (
          <div className="alerta alerta-coral" style={{ marginBottom: 12 }}>
            <span>{errorAccion}</span>
          </div>
        )}
        {exitoAccion && (
          <div className="alerta alerta-verde" style={{ marginBottom: 12 }}>
            <span>{exitoAccion}</span>
          </div>
        )}

        <button
          type="button"
          className={reglasConError || yaValidado ? "btn btn-contorno btn-ancho" : "btn btn-primario btn-ancho"}
          disabled={reglasConError || yaValidado || validando}
          onClick={onValidar}
        >
          {yaValidado ? "Documento confirmado" : validando ? "Confirmando..." : textoConfirmar}
        </button>
      </div>

      {/* Vista escritorio fiel a P3 (03-resultado.png) */}
      <div className="desktop-solo" style={{ flex: 1 }}>
        <div className="resultado-grid" style={{ minHeight: "calc(100vh - 125px)" }}>
          <DocumentoConBbox
            documentoId={documento.id}
            origen={documento.origen}
            campos={documento.campos}
            camposConError={camposConError}
            camposBajaConfianza={camposBajaConf}
            campoActivo={campoEnCorreccion}
            onSeleccionarCampo={(nombre) => prepararYAbrirCorreccion(nombre)}
          />

          <aside className="panel-lectura">
            <div>
              <h2>Lectura completa</h2>
              <div className="meta-lectura" style={{ marginTop: 6 }}>
                <span>
                  <strong style={{ color: "var(--texto-principal)" }}>
                    {camposVerificados} de {totalCampos}
                  </strong>{" "}
                  datos verificados
                </span>
                {documento.latencia_ms !== null && (
                  <span>
                    Leída en{" "}
                    <strong className="mono" style={{ color: "var(--texto-principal)" }}>
                      {formatDecimalCL(documento.latencia_ms / 1000, 1)} s
                    </strong>
                  </span>
                )}
              </div>
            </div>

            {exitoAccion && (
              <div className="alerta alerta-verde">
                <span>{exitoAccion}</span>
              </div>
            )}
            {errorAccion && (
              <div className="alerta alerta-coral" role="alert">
                <span>{errorAccion}</span>
              </div>
            )}

            <div className="lista-campos">
              {CAMPOS_PANEL.slice(0, 4).map((nombre) => {
                const c = mapaCampos.get(nombre);
                if (!c) return null;
                const marcado =
                  camposConError.has(nombre) || (!c.corregido && camposBajaConf.has(nombre));
                const conf = c.corregido ? 100 : (c.confianza ?? 0);
                return (
                  <div
                    key={nombre}
                    className={`fila-campo${marcado ? " fila-error" : ""}`}
                    onClick={() => prepararYAbrirCorreccion(nombre)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") prepararYAbrirCorreccion(nombre);
                    }}
                  >
                    <span className="fila-campo-nombre">{nombreCampoLegible(nombre)}</span>
                    <span
                      className={`fila-campo-valor${
                        nombre !== "razon_social_emisor" ? " mono" : ""
                      }`}
                    >
                      {formatearValorCampo(nombre, c.valor_efectivo)}
                    </span>
                    <span className="conf-bloque">
                      <span>{conf}</span>
                      <span className="conf-barra">
                        <span
                          className={`conf-barra-relleno${marcado ? " baja" : ""}`}
                          style={{ width: `${Math.min(100, Math.max(0, conf))}%` }}
                        />
                      </span>
                    </span>
                  </div>
                );
              })}

              {documento.items.length > 0 && (
                <div className="items-bloque">
                  {documento.items.map((it) => (
                    <div key={it.id} className="item-fila">
                      <span>
                        {formatDecimalCL(it.cantidad, Number.isInteger(it.cantidad) ? 0 : 1)}{" "}
                        {it.descripcion}
                      </span>
                      <span className="mono">{formatCLP(it.monto)}</span>
                    </div>
                  ))}
                </div>
              )}

              {CAMPOS_PANEL.slice(4).map((nombre) => {
                const c = mapaCampos.get(nombre);
                if (!c) return null;
                const marcado =
                  camposConError.has(nombre) || (!c.corregido && camposBajaConf.has(nombre));
                const conf = c.corregido ? 100 : (c.confianza ?? 0);
                return (
                  <div
                    key={nombre}
                    className={`fila-campo${marcado ? " fila-error" : ""}`}
                    onClick={() => prepararYAbrirCorreccion(nombre)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") prepararYAbrirCorreccion(nombre);
                    }}
                  >
                    <span className="fila-campo-nombre">{nombreCampoLegible(nombre)}</span>
                    <span className="fila-campo-valor mono">
                      {formatearValorCampo(nombre, c.valor_efectivo)}
                    </span>
                    <span className="conf-bloque">
                      <span style={{ color: marcado ? "var(--coral)" : undefined }}>{conf}</span>
                      <span className="conf-barra">
                        <span
                          className={`conf-barra-relleno${marcado ? " baja" : ""}`}
                          style={{ width: `${Math.min(100, Math.max(0, conf))}%` }}
                        />
                      </span>
                    </span>
                  </div>
                );
              })}
            </div>

            {documento.validacion && documento.validacion.advertencias.length > 0 && (
              <div className="alerta alerta-ambar">
                <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
                  <IconoAdvertenciaAmbar />
                  <span>{documento.validacion.advertencias[0].mensaje}</span>
                </div>
              </div>
            )}

            <div style={{ marginTop: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
              {primerCampoMarcado && !yaValidado && (
                <button
                  type="button"
                  className="btn btn-primario btn-ancho"
                  onClick={() => prepararYAbrirCorreccion(primerCampoMarcado)}
                >
                  Revisar {nombreCampoLegible(primerCampoMarcado).toLowerCase()}
                </button>
              )}

              <button
                type="button"
                className={
                  !primerCampoMarcado && !reglasConError && !yaValidado
                    ? "btn btn-primario btn-ancho"
                    : "btn btn-contorno btn-ancho"
                }
                disabled={reglasConError || yaValidado || validando}
                onClick={onValidar}
              >
                {yaValidado
                  ? "Documento confirmado"
                  : validando
                    ? "Confirmando..."
                    : textoConfirmar}
              </button>

              <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--texto-apagado)" }}>
                {reglasConError
                  ? "Para confirmar, revisa los datos marcados. La confianza va de 0 a 100."
                  : yaValidado
                    ? "Documento validado y registrado en el historial."
                    : "Todas las reglas de verificación pasaron. Haz clic en un campo si deseas editarlo."}
              </p>
            </div>
          </aside>
        </div>
      </div>

      <input
        ref={inputOtraFotoRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,application/pdf"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onSubirOtraFoto(f);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function BarraColaStrip({
  cola,
  documentoActualId,
  tituloDoc,
  idxActual,
  docAnterior,
  docSiguiente,
  onNavegarDoc,
}: {
  cola: Array<{ id: number; estado: string }>;
  documentoActualId: number;
  tituloDoc: string;
  idxActual: number;
  docAnterior: { id: number } | null;
  docSiguiente: { id: number } | null;
  onNavegarDoc: (id: number) => void;
}) {
  return (
    <div className="cola-strip">
      <div className="cola-strip-izq">
        <div className="miniaturas">
          {cola.slice(0, 12).map((item) => {
            const activa = item.id === documentoActualId;
            let colorPunto = "var(--verde)";
            if (item.estado === "por_revisar" || item.estado === "error") {
              colorPunto = "var(--coral)";
            } else if (item.estado === "procesando") {
              colorPunto = "var(--ambar)";
            }
            return (
              <button
                key={item.id}
                type="button"
                className={`miniatura-btn${activa ? " activa" : ""}`}
                onClick={() => onNavegarDoc(item.id)}
                title={`Documento #${item.id} (${item.estado})`}
              >
                <span className="miniatura-punto" style={{ backgroundColor: colorPunto }} />
              </button>
            );
          })}
        </div>
        <div style={{ fontSize: 13.5, color: "var(--texto-secundario)", whiteSpace: "nowrap" }}>
          <strong style={{ color: "var(--texto-principal)" }}>{tituloDoc}</strong>
          {idxActual >= 0 && ` · ${idxActual + 1} de ${cola.length} documentos`}
        </div>
      </div>

      <div style={{ display: "flex", gap: 8 }}>
        <button
          type="button"
          className="btn btn-contorno btn-sm"
          disabled={!docAnterior}
          onClick={() => docAnterior && onNavegarDoc(docAnterior.id)}
        >
          Anterior
        </button>
        <button
          type="button"
          className="btn btn-contorno btn-sm"
          disabled={!docSiguiente}
          onClick={() => docSiguiente && onNavegarDoc(docSiguiente.id)}
        >
          Siguiente
        </button>
      </div>
    </div>
  );
}
