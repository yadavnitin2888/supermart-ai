import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";

import { apiError } from "./api/client";
import { AuthProvider } from "./auth/AuthContext";
import AppRoutes from "./routes";

// Retry only when the server did not answer. A 4xx (for example "customer not found") is final.
const retry = (failures: number, error: unknown) => failures < 1 && apiError(error).code === "network";
const queries = new QueryClient({ defaultOptions: { queries: { retry, staleTime: 5_000 } } });

export default function App() {
  return (
    <QueryClientProvider client={queries}>
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
