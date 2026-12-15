import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AccesoPage } from "./pages/AccesoPage";
import { HistorialPage } from "./pages/HistorialPage";
import { MetricasPage } from "./pages/MetricasPage";
import { ResultadoPage } from "./pages/ResultadoPage";
import { SubirPage } from "./pages/SubirPage";

export function App() {
  return (
    <Routes>
      <Route path="/acceso" element={<AccesoPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<SubirPage />} />
        <Route path="/revisar" element={<ResultadoPage />} />
        <Route path="/documentos/:id" element={<ResultadoPage />} />
        <Route path="/historial" element={<HistorialPage />} />
        <Route path="/metricas" element={<MetricasPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
