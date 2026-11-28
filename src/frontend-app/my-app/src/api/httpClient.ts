// src/api/httpClient.ts
// Real BFF client (fetch). Base URL from VITE_API_BASE_URL, e.g. http://localhost:8000/api/v1

import { ApiError, type ApiClient } from "@/api/client";
import type {
  Animal,
  AnimalCreate,
  AnimalList,
  AnimalUpdate,
  ApiErrorBody,
  Health,
  ListAnimalsParams,
  ModelCatalog,
  Photo,
  RescoreTarget,
} from "@/api/types";

export function createHttpClient(baseUrl: string): ApiClient {
  const base = baseUrl.replace(/\/+$/, "");

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    let res: Response;
    try {
      res = await fetch(base + path, init);
    } catch {
      throw new ApiError(0, { error: "Could not reach the FurCast server.", code: "internal_error" });
    }
    if (res.status === 204) return undefined as T;
    const text = await res.text();
    let body: unknown = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      // non-JSON body (proxy error page etc.)
    }
    if (!res.ok) {
      const err = body as Partial<ApiErrorBody> | null;
      throw new ApiError(res.status, {
        error: typeof err?.error === "string" ? err.error : `Request failed (HTTP ${res.status}).`,
        code: err?.code ?? "internal_error",
        fields: Array.isArray(err?.fields) ? err.fields : [],
      });
    }
    return body as T;
  }

  const json = (method: string, body: unknown): RequestInit => ({
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  return {
    mode: "real",
    health: () => request<Health>("/health"),
    listAnimals(params: ListAnimalsParams = {}) {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(params)) {
        if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      }
      const suffix = qs.toString() ? `?${qs}` : "";
      return request<AnimalList>(`/animals${suffix}`);
    },
    getAnimal: (id) => request<Animal>(`/animals/${encodeURIComponent(id)}`),
    createAnimal: (body: AnimalCreate) => request<Animal>("/animals", json("POST", body)),
    updateAnimal: (id, body: AnimalUpdate) =>
      request<Animal>(`/animals/${encodeURIComponent(id)}`, json("PATCH", body)),
    uploadPhoto(id, file) {
      const form = new FormData();
      form.append("file", file);
      return request<Photo>(`/animals/${encodeURIComponent(id)}/photos`, { method: "POST", body: form });
    },
    deletePhoto: (id, photoId) =>
      request<void>(`/animals/${encodeURIComponent(id)}/photos/${encodeURIComponent(photoId)}`, {
        method: "DELETE",
      }),
    rescore: (id, targets?: RescoreTarget[]) =>
      request<Animal>(`/animals/${encodeURIComponent(id)}/rescore`, json("POST", targets ? { targets } : {})),
    listModels: () => request<ModelCatalog>("/models"),
  };
}
