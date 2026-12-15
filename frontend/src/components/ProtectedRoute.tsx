import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Navbar } from "./Navbar";

export function ProtectedRoute() {
  const { autenticado, cargando } = useAuth();

  if (cargando) {
    return (
      <div
        style={{
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: "12px",
          color: "var(--texto-secundario)",
        }}
      >
        <span className="spinner" />
        <span>Verificando sesión...</span>
      </div>
    );
  }

  if (!autenticado) {
    return <Navigate to="/acceso" replace />;
  }

  return (
    <div className="app-shell">
      <Navbar />
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
