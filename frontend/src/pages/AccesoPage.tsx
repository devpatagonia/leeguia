import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function AccesoPage() {
  const { autenticado, iniciarSesion } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [recordar, setRecordar] = useState(true);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mostrarAviso, setMostrarAviso] = useState(false);

  if (autenticado) {
    return <Navigate to="/" replace />;
  }

  async function manejarSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setEnviando(true);
    try {
      await iniciarSesion(email.trim(), password, recordar);
      navigate("/", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudo iniciar sesión. Intenta nuevamente.");
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="acceso-layout">
      <section className="acceso-mesa" aria-hidden="true">
        <div className="acceso-hoja-wrap">
          <div className="acceso-hoja-sombra-atras" />
          <div className="acceso-hoja-demo">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
              <div>
                <div style={{ fontWeight: 700, fontSize: 12 }}>ARIDOS Y MADERAS</div>
                <div style={{ fontWeight: 700, fontSize: 12 }}>QUILLECO LTDA.</div>
                <div style={{ color: "#525c68", marginTop: 4, fontSize: 9.5 }}>
                  Venta de aridos y maderas
                  <br />
                  Camino a Quilleco km 4
                </div>
              </div>
              <div
                style={{
                  border: "1.5px solid #b91c1c",
                  padding: "6px 8px",
                  textAlign: "center",
                  color: "#b91c1c",
                  fontSize: 9.5,
                  position: "relative",
                  minWidth: 124,
                }}
              >
                <span
                  style={{
                    position: "absolute",
                    top: -15,
                    left: "50%",
                    transform: "translateX(-50%)",
                    background: "#f2a93b",
                    color: "#141d28",
                    fontWeight: 700,
                    fontSize: 9,
                    padding: "1px 6px",
                    borderRadius: 2,
                  }}
                >
                  99 %
                </span>
                <div style={{ border: "1.5px solid #f2a93b", padding: "1px 4px", marginBottom: 2 }}>
                  R.U.T.: 76.123.456-0
                </div>
                <div style={{ fontWeight: 700 }}>GUIA DE DESPACHO</div>
                <div>
                  N°{" "}
                  <span style={{ border: "1.5px solid #f2a93b", padding: "0 3px" }}>
                    18452
                  </span>
                </div>
                <div style={{ marginTop: 2 }}>S.I.I. LOS ANGELES</div>
              </div>
            </div>

            <div style={{ height: 1, background: "#d4cec0", margin: "12px 0" }} />

            <div style={{ fontSize: 10, lineHeight: 1.7 }}>
              <div>
                Fecha:{" "}
                <span style={{ border: "1.5px solid #f2a93b", padding: "0 4px" }}>
                  24-11-2026
                </span>{" "}
                <span
                  style={{
                    background: "#f2a93b",
                    color: "#141d28",
                    fontWeight: 700,
                    fontSize: 9,
                    padding: "1px 5px",
                    borderRadius: 2,
                  }}
                >
                  96 %
                </span>
              </div>
              <div>Señor(es): COMERCIAL ÑANDÚ SPA</div>
              <div>RUT: 76.854.019-5</div>
            </div>

            <div style={{ height: 1, background: "#d4cec0", margin: "10px 0" }} />

            <div style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>120 Pino 2x4 x 3,2 m</span>
                <span style={{ border: "1px solid #f2a93b", padding: "0 4px" }}>372.000</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>6 Arena gruesa m3</span>
                <span style={{ border: "1px solid #f2a93b", padding: "0 4px" }}>168.000</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>40 Placa OSB 11 mm</span>
                <span style={{ border: "1px solid #f2a93b", padding: "0 4px" }}>708.000</span>
              </div>
            </div>

            <div style={{ height: 1, background: "#d4cec0", margin: "10px 0" }} />

            <div style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 10.5 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>NETO</span>
                <span style={{ border: "1.5px solid #f2a93b", padding: "0 5px" }}>1.248.000</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>IVA 19%</span>
                <span style={{ border: "1.5px solid #f2a93b", padding: "0 5px" }}>237.120</span>
              </div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  fontWeight: 700,
                }}
              >
                <span>TOTAL</span>
                <span
                  style={{
                    border: "2px solid #e86b5a",
                    background: "rgba(232,107,90,0.12)",
                    padding: "1px 5px",
                  }}
                >
                  1.485.120
                </span>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <span
                  style={{
                    background: "#e86b5a",
                    color: "#fff",
                    fontSize: 9,
                    fontWeight: 700,
                    padding: "2px 7px",
                    borderRadius: 2,
                  }}
                >
                  71 % · revisar
                </span>
              </div>
            </div>
          </div>
        </div>

        <div className="acceso-hero">
          <h1>Las guías de papel, leídas y cuadradas antes del cierre.</h1>
          <p>Fotografía la guía al recibir la carga. Revisas solo lo que no cuadra.</p>
        </div>
      </section>

      <section className="acceso-panel">
        <div className="acceso-form-box">
          <div className="marca" style={{ fontSize: 24 }}>
            <span className="marca-lee">Lee</span>
            <span className="marca-guia">Guía</span>
          </div>

          <h2 className="acceso-titulo">Ingresa a tu cuenta</h2>
          <p className="acceso-subtitulo">Comercial Ñandú SpA</p>

          <form onSubmit={manejarSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div>
              <label htmlFor="correo" className="campo-label">
                Correo
              </label>
              <input
                id="correo"
                type="email"
                className="input-texto"
                placeholder="ana.rios@comercialnandu.cl"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
              />
            </div>

            <div>
              <label htmlFor="contrasena" className="campo-label">
                Contraseña
              </label>
              <input
                id="contrasena"
                type="password"
                className="input-texto"
                placeholder="Ingresa tu contraseña"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
            </div>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 13 }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--texto-secundario)", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={recordar}
                  onChange={(e) => setRecordar(e.target.checked)}
                  style={{ accentColor: "var(--ambar)", width: 15, height: 15 }}
                />
                <span>Recordarme en este equipo</span>
              </label>
            </div>

            {error && (
              <div className="alerta alerta-coral" role="alert">
                <span>{error}</span>
              </div>
            )}

            <button type="submit" className="btn btn-primario btn-ancho" disabled={enviando}>
              {enviando ? (
                <>
                  <span className="spinner" style={{ borderTopColor: "#141d28" }} />
                  <span>Ingresando...</span>
                </>
              ) : (
                "Ingresar"
              )}
            </button>
          </form>

          <div className="acceso-privacidad">
            Tus documentos solo los ve tu empresa y no se usan para entrenar modelos de IA.{" "}
            <button
              type="button"
              onClick={() => setMostrarAviso((v) => !v)}
              style={{
                background: "none",
                border: "none",
                color: "var(--texto-secundario)",
                textDecoration: "underline",
                cursor: "pointer",
                padding: 0,
                fontSize: "inherit",
              }}
            >
              Aviso de privacidad
            </button>
          </div>

          {mostrarAviso && (
            <div
              style={{
                marginTop: 12,
                padding: 14,
                borderRadius: 8,
                backgroundColor: "rgba(20, 29, 40, 0.7)",
                border: "1px solid var(--border-sutil)",
                fontSize: 12,
                color: "var(--texto-secundario)",
                lineHeight: 1.55,
              }}
            >
              Al iniciar sesión aceptas el uso de tus documentos exclusivamente para control
              contable y tributario interno (Ley 19.628 y Ley 21.719). Las imágenes quedan en
              almacenamiento privado, las contraseñas se almacenan con hash y ningún documento
              se utiliza para entrenar modelos de IA.
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
