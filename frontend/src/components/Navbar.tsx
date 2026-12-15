import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { listarDocumentosApi } from "../api/endpoints";
import { useAuth } from "../context/AuthContext";
import { inicialesUsuario } from "../utils/formato";

export function Navbar() {
  const { usuario, cerrarSesion } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuAbierto, setMenuAbierto] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const { data: pendientes } = useQuery({
    queryKey: ["documentos", "por_revisar_count"],
    queryFn: () => listarDocumentosApi({ estado: "por_revisar", por_pagina: 1 }),
    refetchInterval: 20000,
  });

  const { data: listos } = useQuery({
    queryKey: ["documentos", "listo_count"],
    queryFn: () => listarDocumentosApi({ estado: "listo", por_pagina: 1 }),
    refetchInterval: 20000,
  });

  const contadorRevisar = (pendientes?.total ?? 0) + (listos?.total ?? 0);

  useEffect(() => {
    const manejarClick = (ev: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(ev.target as Node)) {
        setMenuAbierto(false);
      }
    };
    document.addEventListener("mousedown", manejarClick);
    return () => document.removeEventListener("mousedown", manejarClick);
  }, []);

  const esSubir = location.pathname === "/";
  const esRevisar =
    location.pathname.startsWith("/revisar") ||
    location.pathname.startsWith("/documentos/");
  const esHistorial = location.pathname.startsWith("/historial");
  const esMetricas = location.pathname.startsWith("/metricas");

  return (
    <header className="navbar">
      <div className="navbar-izq">
        <Link to="/" className="marca" aria-label="LeeGuía inicio">
          <span className="marca-lee">Lee</span>
          <span className="marca-guia">Guía</span>
        </Link>

        <nav className="nav-links" aria-label="Navegación principal">
          <Link to="/" className={`nav-link${esSubir ? " activo" : ""}`}>
            Subir documento
          </Link>
          <Link to="/revisar" className={`nav-link${esRevisar ? " activo" : ""}`}>
            <span>Por revisar</span>
            {contadorRevisar > 0 && (
              <span className="nav-badge">{contadorRevisar}</span>
            )}
          </Link>
          <Link to="/historial" className={`nav-link${esHistorial ? " activo" : ""}`}>
            Historial
          </Link>
          <Link to="/metricas" className={`nav-link${esMetricas ? " activo" : ""}`}>
            Métricas
          </Link>
        </nav>
      </div>

      <div className="navbar-der" ref={menuRef}>
        <span className="usuario-etiqueta">
          {usuario?.nombre || "Usuaria"} · Comercial Ñandú SpA
        </span>
        <button
          type="button"
          className="avatar-btn"
          onClick={() => setMenuAbierto((v) => !v)}
          aria-expanded={menuAbierto}
          aria-label="Menú de usuario"
        >
          {inicialesUsuario(usuario?.nombre)}
        </button>

        {menuAbierto && (
          <div className="menu-usuario" role="menu">
            <div className="menu-usuario-nombre">{usuario?.nombre}</div>
            <div className="menu-usuario-correo">{usuario?.email}</div>
            <div className="menu-usuario-correo" style={{ marginTop: 4 }}>
              Rol: {usuario?.rol} · Comercial Ñandú SpA
            </div>
            <div className="menu-usuario-sep" />
            <button
              type="button"
              className="btn btn-contorno btn-sm btn-ancho"
              onClick={() => {
                setMenuAbierto(false);
                cerrarSesion();
                navigate("/acceso", { replace: true });
              }}
            >
              Cerrar sesión
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
