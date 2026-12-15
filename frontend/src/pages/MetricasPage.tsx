import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { obtenerMetricasApi } from "../api/endpoints";
import {
  formatCLP,
  formatDecimalCL,
  nombreCampoLegible,
} from "../utils/formato";

export function MetricasPage() {
  const { data: metricas, isLoading, error, refetch } = useQuery({
    queryKey: ["metricas"],
    queryFn: obtenerMetricasApi,
  });

  if (isLoading) {
    return (
      <div className="metricas-wrap">
        <div style={{ display: "flex", alignItems: "center", gap: 12, color: "var(--texto-secundario)" }}>
          <span className="spinner" />
          <span>Cargando métricas...</span>
        </div>
      </div>
    );
  }

  if (error || !metricas) {
    return (
      <div className="metricas-wrap">
        <div className="alerta alerta-coral" style={{ maxWidth: 520 }}>
          <span>
            {error instanceof Error ? error.message : "No se pudieron cargar las métricas."}
          </span>
          <button type="button" className="btn btn-secundario btn-sm" onClick={() => refetch()}>
            Reintentar
          </button>
        </div>
      </div>
    );
  }

  const camposConDatos = metricas.correcciones_por_campo_critico.filter(
    (c) => c.exactitud_ia_porcentaje !== null
  );
  const exactitudMediaIA =
    camposConDatos.length > 0
      ? camposConDatos.reduce((acc, c) => acc + (c.exactitud_ia_porcentaje ?? 0), 0) /
        camposConDatos.length
      : null;

  const usaAtencionEnGrafico = metricas.tiempo_atencion_por_semana.length > 0;
  const serieSemanal = usaAtencionEnGrafico
    ? metricas.tiempo_atencion_por_semana
    : metricas.tiempo_por_semana;

  const datosGrafico = serieSemanal.map((item) => ({
    semana: item.semana,
    tiempo_medio_min: item.tiempo_medio_min,
    etiqueta: formatDecimalCL(item.tiempo_medio_min, 1),
    documentos: item.documentos_validados,
  }));

  const maxY = Math.max(
    5,
    metricas.linea_base_min + 0.5,
    ...datosGrafico.map((d) => d.tiempo_medio_min + 0.5)
  );

  const tiempoPrincipalMin =
    metricas.tiempo_atencion_medio_min !== null
      ? metricas.tiempo_atencion_medio_min
      : metricas.tiempo_medio_min;

  return (
    <div className="metricas-wrap">
      <div>
        <h1 style={{ margin: 0, fontSize: 26, fontWeight: 700 }}>Métricas</h1>
        <p style={{ margin: "4px 0 0", color: "var(--texto-secundario)", fontSize: 13.5 }}>
          {metricas.por_fuente.ia} documentos leídos con IA · {metricas.por_fuente.xml} importados
          por XML ({metricas.documentos_validados} confirmados en total).
        </p>
      </div>

      <div className="metricas-grid">
        <div>
          <h2 className="metricas-titular">
            {tiempoPrincipalMin !== null
              ? `Cada guía toma ${formatDecimalCL(tiempoPrincipalMin, 1)} minutos de atención en vez de ${formatDecimalCL(metricas.linea_base_min, 1)}.`
              : "Aún no hay documentos confirmados para medir tiempo de atención."}
          </h2>
          <p style={{ margin: "0 0 8px", color: "var(--texto-secundario)", maxWidth: 560 }}>
            Tiempo de atención: desde que abres el documento por primera vez en revisión hasta que
            lo confirmas. La meta es {formatDecimalCL(metricas.meta_min, 1)} minutos o menos.
          </p>
          {metricas.tiempo_medio_min !== null && (
            <p style={{ margin: "0 0 22px", color: "var(--texto-apagado)", fontSize: 13 }}>
              Tiempo total desde la subida hasta la confirmación:{" "}
              <strong className="mono" style={{ color: "var(--texto-secundario)" }}>
                {formatDecimalCL(metricas.tiempo_medio_min, 1)} min
              </strong>
              {!usaAtencionEnGrafico && " (mostrado mientras se registran aperturas en revisión)"}.
            </p>
          )}

          <div
            className="metricas-chart-box"
            style={{
              width: "100%",
              height: 320,
              backgroundColor: "rgba(22, 32, 44, 0.45)",
              border: "1px solid var(--border-sutil)",
              borderRadius: 10,
              padding: "20px 12px 10px 4px",
              overflow: "hidden",
            }}
          >
            {datosGrafico.length === 0 ? (
              <div
                style={{
                  height: "100%",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  color: "var(--texto-apagado)",
                  fontSize: 13.5,
                  textAlign: "center",
                  padding: "0 24px",
                }}
              >
                Confirma al menos un documento para visualizar la evolución semanal frente a la
                línea base de 4,5 min y la meta de 1,5 min.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={datosGrafico} margin={{ top: 24, right: 20, left: 0, bottom: 8 }}>
                  <CartesianGrid stroke="#29384a" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="semana"
                    tick={{ fill: "#9aa9bc", fontSize: 12 }}
                    axisLine={{ stroke: "#394b61" }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, Math.ceil(maxY)]}
                    tick={{ fill: "#9aa9bc", fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                    unit=" min"
                  />
                  <Tooltip
                    cursor={{ fill: "rgba(255,255,255,0.04)" }}
                    contentStyle={{
                      backgroundColor: "#1f2b3a",
                      border: "1px solid #394b61",
                      borderRadius: 8,
                      color: "#f1f5f9",
                      fontSize: 13,
                    }}
                    formatter={(value: number) => [
                      `${formatDecimalCL(Number(value), 2)} min`,
                      usaAtencionEnGrafico ? "Tiempo de atención" : "Tiempo desde subida",
                    ]}
                  />
                  <ReferenceLine
                    y={metricas.linea_base_min}
                    stroke="#e86b5a"
                    strokeDasharray="6 5"
                    strokeWidth={2}
                    label={{
                      value: `Línea base: ${formatDecimalCL(metricas.linea_base_min, 1)} min`,
                      position: "insideTopRight",
                      fill: "#e86b5a",
                      fontSize: 11,
                    }}
                  />
                  <ReferenceLine
                    y={metricas.meta_min}
                    stroke="#62c49b"
                    strokeDasharray="6 5"
                    strokeWidth={2}
                    label={{
                      value: `Meta: ${formatDecimalCL(metricas.meta_min, 1)} min`,
                      position: "insideTopRight",
                      fill: "#62c49b",
                      fontSize: 11,
                    }}
                  />
                  <Bar
                    dataKey="tiempo_medio_min"
                    fill="#f2a93b"
                    radius={[3, 3, 0, 0]}
                    maxBarSize={76}
                  >
                    <LabelList
                      dataKey="etiqueta"
                      position="top"
                      fill="#f1f5f9"
                      fontSize={12}
                      fontWeight={700}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
          <div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
              <span className="metricas-kpi-grande">
                {exactitudMediaIA !== null ? `${formatDecimalCL(exactitudMediaIA, 1)} %` : "-"}
              </span>
              <span style={{ color: "var(--texto-secundario)", fontSize: 14 }}>meta 95 %</span>
            </div>
            <div style={{ color: "var(--texto-secundario)", fontSize: 13, marginTop: 2 }}>
              Exactitud de lectura de la IA (sin errores de proveedor)
            </div>
          </div>

          <div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
              <span className="metricas-kpi-grande">
                {formatDecimalCL(metricas.horas_ahorradas_estimadas, 1)} h
              </span>
              <span style={{ color: "var(--texto-secundario)", fontSize: 14 }}>ahorradas</span>
            </div>
            <div style={{ color: "var(--texto-secundario)", fontSize: 13, marginTop: 2 }}>
              Estimadas frente a la línea base de {formatDecimalCL(metricas.linea_base_min, 1)} min
              por documento
            </div>
          </div>

          <div>
            <h3 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 700 }}>
              Exactitud de lectura de la IA por dato
            </h3>
            {metricas.correcciones_por_campo_critico.map((item) => {
              const pct = item.exactitud_ia_porcentaje;
              const bajoMeta = pct !== null && pct < 95;
              return (
                <div key={item.campo} className="exactitud-fila">
                  <span style={{ color: "var(--texto-secundario)", fontSize: 13 }}>
                    {nombreCampoLegible(item.campo)}
                  </span>
                  <div
                    className="exactitud-track"
                    title={`Errores de lectura IA: ${item.corregidos}/${item.total} (errores de documento excluidos: ${item.errores_documento})`}
                  >
                    <div
                      className={`exactitud-fill${bajoMeta ? " bajo-meta" : ""}`}
                      style={{ width: `${pct ?? 0}%` }}
                    />
                    <span className="exactitud-meta-marca" title="Meta 95 %" />
                  </div>
                  <span
                    className="mono"
                    style={{
                      textAlign: "right",
                      fontSize: 13,
                      fontWeight: 600,
                      color: bajoMeta ? "var(--coral)" : "var(--texto-principal)",
                    }}
                  >
                    {pct !== null ? `${Math.round(pct)} %` : "-"}
                  </span>
                </div>
              );
            })}
            {metricas.otros_campos_ia && (
              <div className="exactitud-sep">
                {(() => {
                  const otros = metricas.otros_campos_ia;
                  const pctOtros = otros.exactitud_ia_porcentaje;
                  const bajoMetaOtros = pctOtros !== null && pctOtros < 95;
                  return (
                    <div className="exactitud-fila exactitud-fila-otros">
                      <span
                        style={{
                          color: "var(--texto-secundario)",
                          fontSize: 12.5,
                          lineHeight: 1.25,
                        }}
                      >
                        Otros campos (razón social, RUT receptor)
                      </span>
                      <div
                        className="exactitud-track"
                        title={`Errores de lectura IA en campos no críticos: ${otros.corregidos}/${otros.total}`}
                      >
                        <div
                          className={`exactitud-fill${bajoMetaOtros ? " bajo-meta" : ""}`}
                          style={{ width: `${pctOtros ?? 0}%` }}
                        />
                        <span className="exactitud-meta-marca" title="Meta 95 %" />
                      </div>
                      <span
                        className="mono"
                        style={{
                          textAlign: "right",
                          fontSize: 13,
                          fontWeight: 600,
                          color: bajoMetaOtros ? "var(--coral)" : "var(--texto-principal)",
                        }}
                      >
                        {pctOtros !== null ? `${Math.round(pctOtros)} %` : "-"}
                      </span>
                    </div>
                  );
                })()}
              </div>
            )}
            <p style={{ margin: "12px 0 0", fontSize: 12, color: "var(--texto-apagado)" }}>
              Excluye correcciones por error del documento del proveedor y documentos rechazados.
              La marca vertical indica la meta de 95 %.
            </p>
          </div>
        </div>
      </div>

      <div className="metricas-cards-inf">
        <div className="metrica-card">
          <div style={{ fontSize: 12.5, color: "var(--texto-secundario)" }}>
            Errores de proveedor detectados
          </div>
          <div
            className="mono"
            style={{
              fontSize: 24,
              fontWeight: 700,
              marginTop: 6,
              color:
                metricas.errores_proveedor.total_detectados > 0
                  ? "var(--coral)"
                  : "var(--texto-principal)",
            }}
          >
            {metricas.errores_proveedor.total_detectados}
          </div>
          <div style={{ fontSize: 12, color: "var(--texto-apagado)", marginTop: 6 }}>
            Total: {metricas.errores_proveedor.por_regla.total} · IVA:{" "}
            {metricas.errores_proveedor.por_regla.iva} · RUT:{" "}
            {metricas.errores_proveedor.por_regla.rut}
          </div>
          <div style={{ fontSize: 11.5, color: "var(--texto-apagado)", marginTop: 4 }}>
            Rechazados: {metricas.errores_proveedor.documentos_rechazados} · Corregidos:{" "}
            {metricas.errores_proveedor.documentos_corregidos}
          </div>
        </div>

        <div className="metrica-card">
          <div style={{ fontSize: 12.5, color: "var(--texto-secundario)" }}>
            Costo medio por documento
          </div>
          <div className="mono" style={{ fontSize: 24, fontWeight: 700, marginTop: 6 }}>
            {metricas.costos.costo_medio_clp !== null
              ? `$ ${formatDecimalCL(metricas.costos.costo_medio_clp, 2)} CLP`
              : "Sin datos"}
          </div>
          <div style={{ fontSize: 12, color: "var(--texto-apagado)", marginTop: 6 }}>
            Total:{" "}
            {metricas.costos.costo_total_clp !== null
              ? `$ ${formatDecimalCL(metricas.costos.costo_total_clp, 2)} CLP (USD ${metricas.costos.costo_total_usd?.toFixed(5)})`
              : "-"}{" "}
            · USD/CLP {formatCLP(metricas.costos.usd_clp)}
          </div>
        </div>

        <div className="metrica-card">
          <div style={{ fontSize: 12.5, color: "var(--texto-secundario)" }}>
            Documentos por origen
          </div>
          <div className="mono" style={{ fontSize: 24, fontWeight: 700, marginTop: 6 }}>
            {metricas.por_fuente.ia} IA · {metricas.por_fuente.xml} XML
          </div>
          <div style={{ fontSize: 12, color: "var(--texto-apagado)", marginTop: 6 }}>
            Fotos: {metricas.por_origen.foto ?? 0} · PDF: {metricas.por_origen.pdf ?? 0} · XML:{" "}
            {metricas.por_origen.xml ?? 0}
          </div>
        </div>

        <div className="metrica-card">
          <div style={{ fontSize: 12.5, color: "var(--texto-secundario)" }}>
            Documentos por estado
          </div>
          <div className="mono" style={{ fontSize: 24, fontWeight: 700, marginTop: 6 }}>
            {metricas.por_estado.validado ?? 0} confirmados
          </div>
          <div style={{ fontSize: 12, color: "var(--texto-apagado)", marginTop: 6 }}>
            Por revisar: {metricas.por_estado.por_revisar ?? 0} · Listos:{" "}
            {metricas.por_estado.listo ?? 0} · Rechazados: {metricas.por_estado.rechazado ?? 0} ·
            Error: {metricas.por_estado.error ?? 0}
          </div>
        </div>
      </div>
    </div>
  );
}
