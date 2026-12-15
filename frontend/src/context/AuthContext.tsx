import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  guardarToken,
  limpiarToken,
  obtenerToken,
  registrarHandlerNoAutorizado,
} from "../api/client";
import { loginApi, obtenerPerfilApi } from "../api/endpoints";
import type { Usuario } from "../api/types";

interface AuthContextValue {
  usuario: Usuario | null;
  cargando: boolean;
  autenticado: boolean;
  iniciarSesion: (email: string, password: string, recordar: boolean) => Promise<void>;
  cerrarSesion: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [usuario, setUsuario] = useState<Usuario | null>(null);
  const [cargando, setCargando] = useState<boolean>(() => Boolean(obtenerToken()));

  const cerrarSesion = useCallback(() => {
    limpiarToken();
    setUsuario(null);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    registrarHandlerNoAutorizado(() => {
      limpiarToken();
      setUsuario(null);
      queryClient.clear();
    });
    return () => registrarHandlerNoAutorizado(null);
  }, [queryClient]);

  useEffect(() => {
    const token = obtenerToken();
    if (!token) {
      setCargando(false);
      return;
    }

    let activo = true;
    obtenerPerfilApi()
      .then((perfil) => {
        if (activo) {
          setUsuario(perfil);
        }
      })
      .catch(() => {
        if (activo) {
          limpiarToken();
          setUsuario(null);
        }
      })
      .finally(() => {
        if (activo) {
          setCargando(false);
        }
      });

    return () => {
      activo = false;
    };
  }, []);

  const iniciarSesion = useCallback(
    async (email: string, password: string, recordar: boolean) => {
      const resp = await loginApi(email, password);
      guardarToken(resp.access_token, recordar);
      setUsuario(resp.usuario);
    },
    []
  );

  const valor = useMemo<AuthContextValue>(
    () => ({
      usuario,
      cargando,
      autenticado: Boolean(usuario),
      iniciarSesion,
      cerrarSesion,
    }),
    [usuario, cargando, iniciarSesion, cerrarSesion]
  );

  return <AuthContext.Provider value={valor}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth debe usarse dentro de AuthProvider.");
  }
  return ctx;
}
