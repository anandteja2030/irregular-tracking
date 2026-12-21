import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { api, describeError, setCsrfToken } from "../lib/api";
import type { AuthStatus, AuthUser } from "../lib/types";

interface AuthContextValue {
  loading: boolean;
  authEnabled: boolean;
  needsSetup: boolean;
  user: AuthUser | null;
  permissions: string[];
  csrfToken: string | null;
  error: string | null;
  can: (permission: string) => boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** The API is the security boundary. This provider only decides which
 * surfaces to show and when to send the operator to the sign-in page. If the
 * status call fails, the console stays usable in its offline state; every
 * protected API call is still refused by the backend. */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const next = await api.authStatus();
      setCsrfToken(next.csrf_token ?? null);
      setStatus(next);
      setError(null);
    } catch (cause) {
      setError(describeError(cause));
      setStatus((previous) =>
        previous ?? {
          auth_enabled: false,
          mode: "unknown",
          needs_setup: false,
          authenticated: false,
          user: null,
          permissions: [],
          csrf_token: null,
          expires_ts: null,
          cookie_secure: false,
        },
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const onUnauthorized = () => {
      setCsrfToken(null);
      setStatus((previous) =>
        previous
          ? { ...previous, authenticated: false, user: null, permissions: [] }
          : previous,
      );
    };
    window.addEventListener("nc:unauthorized", onUnauthorized);
    return () => window.removeEventListener("nc:unauthorized", onUnauthorized);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const next = await api.login(username, password);
    setCsrfToken(next.csrf_token ?? null);
    setStatus({
      auth_enabled: true,
      mode: "on",
      needs_setup: false,
      authenticated: true,
      user: next.user,
      permissions: next.permissions,
      csrf_token: next.csrf_token,
      expires_ts: next.expires_ts,
      cookie_secure: next.cookie_secure ?? false,
      roles: next.roles,
    });
    setError(null);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setCsrfToken(null);
      setStatus((previous) =>
        previous
          ? {
              ...previous,
              authenticated: false,
              user: null,
              permissions: [],
              csrf_token: null,
              expires_ts: null,
            }
          : previous,
      );
    }
  }, []);

  const value = useMemo<AuthContextValue>(() => {
    const authEnabled = status?.auth_enabled ?? false;
    const permissions = status?.permissions ?? [];
    return {
      loading,
      authEnabled,
      needsSetup: status?.needs_setup ?? false,
      user: status?.user ?? null,
      permissions,
      csrfToken: status?.csrf_token ?? null,
      error,
      can: (permission: string) =>
        !authEnabled || permissions.includes(permission),
      login,
      logout,
      refresh: load,
    };
  }, [status, loading, error, login, logout, load]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

const FALLBACK: AuthContextValue = {
  loading: false,
  authEnabled: false,
  needsSetup: false,
  user: null,
  permissions: [],
  csrfToken: null,
  error: null,
  // A component rendered outside the provider (for example in an isolated
  // test) shows its surface; the API still enforces every permission.
  can: () => true,
  login: async () => undefined,
  logout: async () => undefined,
  refresh: async () => undefined,
};

export function useAuth(): AuthContextValue {
  return useContext(AuthContext) ?? FALLBACK;
}
