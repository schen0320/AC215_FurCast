// src/api/index.ts
// Picks the API implementation from environment variables (see .env.example):
//   VITE_API_MODE     = "mock" (default) | "real"
//   VITE_API_BASE_URL = BFF base URL incl. version prefix, e.g. http://localhost:8000/api/v1

import type { ApiClient } from "@/api/client";
import { createHttpClient } from "@/api/httpClient";
import { createMockClient } from "@/api/mock/mockClient";

export { ApiError } from "@/api/client";
export type { ApiClient } from "@/api/client";

function createApi(): ApiClient {
  const mode = import.meta.env.VITE_API_MODE ?? "mock";
  if (mode === "real") {
    const base = import.meta.env.VITE_API_BASE_URL;
    if (!base) throw new Error("VITE_API_MODE=real requires VITE_API_BASE_URL");
    return createHttpClient(base);
  }
  if (mode !== "mock") throw new Error(`Unknown VITE_API_MODE "${mode}" (use "mock" or "real")`);
  return createMockClient();
}

export const api: ApiClient = createApi();
