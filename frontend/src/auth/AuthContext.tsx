import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { apiError, http, token } from "../api/client";
import type { Me, Store } from "../api/types";

interface Auth {
  me: Me | null;
  loading: boolean;
  error: string | null;
  /** Selected store id, or "all". Sent as X-Store-Id. */
  storeId: string;
  /** The selected store, or null for "All my stores". */
  store: Store | null;
  isManager: boolean;
  selectStore: (id: string) => void;
  login: (email: string, password: string) => Promise<Me>;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);
const storeKey = (user: Me) => `supermart.store.${user.id}`;

function initialStore(user: Me): string {
  if (user.stores.length === 1) return String(user.stores[0].id);
  const saved = localStorage.getItem(storeKey(user));
  return saved && user.stores.some((s) => String(s.id) === saved) ? saved : "all";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient();
  const [me, setMe] = useState<Me | null>(null);
  const [storeId, setStoreId] = useState("all");
  const [loading, setLoading] = useState(Boolean(token.get()));
  const [error, setError] = useState<string | null>(null);

  const loadMe = useCallback(async () => {
    const { data } = await http.get<Me>("/auth/me", { headers: { "X-Store-Id": "all" } });
    setMe(data);
    return data;
  }, []);

  useEffect(() => {
    if (!token.get()) return;
    loadMe()
      .then((user) => setStoreId(initialStore(user)))
      .catch((reason) => setError(apiError(reason).message))
      .finally(() => setLoading(false));
  }, [loadMe]);

  const value = useMemo<Auth>(
    () => ({
      me,
      loading,
      error,
      storeId,
      store: me?.stores.find((s) => String(s.id) === storeId) ?? null,
      isManager: me?.role === "owner" || me?.role === "admin",
      selectStore: (id) => {
        if (me) localStorage.setItem(storeKey(me), id);
        setStoreId(id);
      },
      login: async (email, password) => {
        const { data } = await http.post<{ access_token: string }>("/auth/login", { email, password });
        token.set(data.access_token);
        const user = await loadMe();
        setStoreId(initialStore(user));
        setError(null);
        return user;
      },
      logout: () => {
        token.clear();
        queries.clear();
        setMe(null);
      },
      refreshMe: async () => void (await loadMe()),
    }),
    [me, loading, error, storeId, loadMe, queries],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}

export const homePath = (user: Me) => (user.role === "staff" ? "/billing" : "/dashboard");
