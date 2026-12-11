import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "../auth/AuthContext";
import { http } from "./client";

export type Params = Record<string, string | number | boolean | number[] | null | undefined>;

/** GET for the selected store. The store is part of the key, so switching stores refetches everything. */
export function useApi<T>(path: string, params: Params = {}, enabled = true) {
  const { storeId } = useAuth();
  return useQuery({
    queryKey: [storeId, path, params],
    queryFn: () => fetchApi<T>(storeId, path, params),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export async function fetchApi<T>(storeId: string, path: string, params: Params = {}): Promise<T> {
  const response = await http.get<T>(path, {
    params,
    paramsSerializer: { indexes: null },
    headers: { "X-Store-Id": storeId },
  });
  return response.data;
}

interface Write {
  method?: "post" | "put" | "delete";
  path: string;
  body?: unknown;
  headers?: Record<string, string>;
}

/** Write for the selected store, then refresh whatever is on screen. */
export function useWrite<T = unknown>() {
  const { storeId } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ method = "post", path, body, headers }: Write) => {
      const response = await http.request<T>({
        method,
        url: path,
        data: body,
        headers: { "X-Store-Id": storeId, ...headers },
      });
      return response.data;
    },
    onSuccess: () => client.invalidateQueries(),
  });
}
