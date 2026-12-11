import axios from "axios";

const TOKEN = "supermart.token";

// sessionStorage keeps one login per browser window, so owner and staff can be open side by side.
export const token = {
  get: () => sessionStorage.getItem(TOKEN),
  set: (value: string) => sessionStorage.setItem(TOKEN, value),
  clear: () => sessionStorage.clear(),
};

export const API_BASE = `${import.meta.env.VITE_API_URL ?? ""}/api`;
export const http = axios.create({ baseURL: API_BASE });

http.interceptors.request.use((config) => {
  const value = token.get();
  if (value) config.headers.Authorization = `Bearer ${value}`;
  return config;
});

http.interceptors.response.use(undefined, (error) => {
  if (error.response?.status === 401 && token.get()) {
    token.clear();
    window.location.assign("/login");
  }
  return Promise.reject(error);
});

export interface ApiError {
  code: string;
  message: string;
  lines?: { product_id: number; code: string; message: string }[];
}

export function apiError(error: unknown): ApiError {
  if (axios.isAxiosError(error) && error.response?.data?.error) return error.response.data.error;
  return { code: "network", message: "Cannot reach the server. Check that the backend is running." };
}
