// src/services/api.ts
// fetch client for the FurCast BFF (docs/ms4/backend_api_contract.md v0.3).
// Base URL: VITE_API_BASE_URL (default "/api/v1"). With VITE_USE_MOCK=true, MSW
// (src/mocks) intercepts these same requests in the browser — components never know.

import type {
  Animal,
  AnimalList,
  AnimalPhotoUploadResponse,
  AnimalUpdate,
  ApiErrorBody,
  BffHealth,
  DashboardSummary,
  ErrorCode,
  EstimateResponse,
  IntakeCreated,
  IntakeSubmission,
  ListAnimalsParams,
  LoginRequest,
  LoginResponse,
  ModelCatalog,
  PredictionDistribution,
  RatePhotosResponse,
  ServiceHealth,
  Shelter,
  ShelterUpdate,
  StaffFeedback,
  Suggestion,
  SuggestionChangeResponse,
  SuggestionStatus,
  UploadedPhoto,
} from "@/types/api";
import { clearSession, getSession, setSession } from "@/lib/session";
import { USE_MOCK } from "@/config/env";
import { firebaseAuth } from "@/services/firebase";
import { onAuthStateChanged, signInWithEmailAndPassword, signOut, type User } from "firebase/auth";

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api/v1").replace(/\/+$/, "");

// Slow model calls (contract §4.3/4.4: 150 s per request on the server)
export const SLOW_REQUEST_TIMEOUT_MS = 155_000;
const DEFAULT_TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  readonly status: number;
  readonly code: ErrorCode | "NETWORK_ERROR" | "TIMEOUT";
  readonly fields: string[];
  readonly suggestion?: Suggestion;

  constructor(status: number, code: ApiError["code"], message: string, fields: string[] = [], suggestion?: Suggestion) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.suggestion = suggestion;
  }
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  const headers = new Headers(init.headers);
  try {
    if (!headers.has("Authorization")) {
      const token = USE_MOCK ? getSession()?.token : await firebaseAuth().currentUser?.getIdToken();
      if (token) headers.set("Authorization", `Bearer ${token}`);
    }
    res = await fetch(API_BASE_URL + path, { ...init, headers, signal: controller.signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(0, "TIMEOUT", "The server took too long to respond. Please try again.");
    }
    throw new ApiError(0, "NETWORK_ERROR", "Could not reach the FurCast server.");
  } finally {
    clearTimeout(timer);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    /* non-JSON body (e.g. proxy error page) */
  }
  if (!res.ok) {
    const e = (body as Partial<ApiErrorBody> | null) ?? {};
    // Token missing or expired: sign out so the app shows the login page
    if ((res.status === 401 || res.status === 403) && e.error?.code === "UNAUTHORIZED") {
      clearSession();
      if (!USE_MOCK) void signOut(firebaseAuth()).catch(() => {});
    }
    throw new ApiError(
      res.status,
      e.error?.code ?? "INTERNAL_ERROR",
      e.error?.message ?? `Request failed (HTTP ${res.status}).`,
      e.error?.fields ?? [],
      e.suggestion
    );
  }
  return body as T;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body ?? {}),
});

// ---------- login (draft, contract §3.3) ----------
async function staffSession(user: User): Promise<LoginResponse> {
  const token = await user.getIdTokenResult(true);
  const staff = await request<LoginResponse["staff"]>("/auth/session", {
    headers: { Authorization: `Bearer ${token.token}` },
  });
  return { token: "", expiresAt: token.expirationTime, staff: { ...staff, uid: user.uid } };
}

export async function restoreStaffSession(): Promise<void> {
  if (USE_MOCK) return;
  const auth = firebaseAuth();
  await auth.authStateReady();
  onAuthStateChanged(auth, (user) => { if (!user) clearSession(); });
  if (auth.currentUser) setSession(await staffSession(auth.currentUser));
}

export async function login(body: LoginRequest): Promise<LoginResponse> {
  if (USE_MOCK) return request<LoginResponse>("/auth/login", json("POST", body));
  const auth = firebaseAuth();
  let user: User;
  try {
    ({ user } = await signInWithEmailAndPassword(auth, body.email, body.password));
  } catch (error) {
    const code = (error as { code?: string })?.code;
    if (code === "auth/network-request-failed" || code === "auth/too-many-requests") {
      throw new ApiError(0, "NETWORK_ERROR", "Sign-in is temporarily unavailable. Try again later.");
    }
    throw new ApiError(401, "INVALID_CREDENTIALS", "Could not sign in with those credentials.");
  }
  try {
    return await staffSession(user);
  } catch (error) {
    await signOut(auth).catch(() => {});
    throw error;
  }
}
export async function logout(): Promise<void> {
  try {
    if (USE_MOCK) await request<void>("/auth/logout", json("POST", {}));
    else await signOut(firebaseAuth());
  } finally {
    clearSession(); // sign out locally even if the server call fails
  }
}

// ---------- health / summary ----------
export const getHealth = () => request<BffHealth>("/health");
export const getDashboardSummary = () => request<DashboardSummary>("/dashboard/summary");

// ---------- animals ----------
export function listAnimals(params: ListAnimalsParams = {}): Promise<AnimalList> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) {
      if (v.length) qs.set(k, v.join(",")); // comma-separated (v0.1)
    } else qs.set(k, String(v));
  }
  const q = qs.toString();
  return request<AnimalList>(`/animals${q ? `?${q}` : ""}`);
}
export const getAnimal = (id: string) => request<Animal>(`/animals/${encodeURIComponent(id)}`);
export const updateAnimal = (id: string, body: AnimalUpdate) =>
  request<Animal>(`/animals/${encodeURIComponent(id)}`, json("PATCH", body), 300_000);

export function uploadAnimalPhoto(id: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<AnimalPhotoUploadResponse>(
    `/animals/${encodeURIComponent(id)}/photo`,
    { method: "POST", body: form },
    190_000
  );
}

export const addSuggestion = (animalId: string, message: string, actionLabel?: string) =>
  request<SuggestionChangeResponse>(
    `/animals/${encodeURIComponent(animalId)}/suggestions`,
    json("POST", actionLabel ? { message, actionLabel } : { message })
  );

export const updateSuggestion = (
  animalId: string,
  suggestionId: string,
  status: SuggestionStatus,
  expectedStatus?: SuggestionStatus
) =>
  request<SuggestionChangeResponse>(
    `/animals/${encodeURIComponent(animalId)}/suggestions/${encodeURIComponent(suggestionId)}`,
    json("PATCH", expectedStatus ? { status, expectedStatus } : { status })
  );

// ---------- intake ----------
export const getIntakePhotos = (id: string) =>
  request<{ photos: UploadedPhoto[] }>(`/intakes/${encodeURIComponent(id)}/photos`);
export const createIntake = () => request<IntakeCreated>("/intakes", json("POST", {}));

export function uploadIntakePhotos(intakeId: string, files: File[]) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return request<{ photos: UploadedPhoto[] }>(`/intakes/${encodeURIComponent(intakeId)}/photos`, {
    method: "POST",
    body: form,
  });
}

export const deleteIntakePhoto = (intakeId: string, photoId: string) =>
  request<void>(`/intakes/${encodeURIComponent(intakeId)}/photos/${encodeURIComponent(photoId)}`, { method: "DELETE" });

export const rateIntakePhotos = (intakeId: string, photoIds?: string[]) =>
  request<RatePhotosResponse>(
    `/intakes/${encodeURIComponent(intakeId)}/photos/rate`,
    json("POST", photoIds ? { photoIds } : {}),
    // one model call per photo, run one after another on the server
    SLOW_REQUEST_TIMEOUT_MS * Math.max(1, photoIds?.length ?? 5)
  );

export const estimateIntake = (intakeId: string, coverPhotoId: string) =>
  request<EstimateResponse>(
    `/intakes/${encodeURIComponent(intakeId)}/estimate`,
    json("POST", { coverPhotoId }),
    SLOW_REQUEST_TIMEOUT_MS
  );

export const publishIntake = (submission: IntakeSubmission) =>
  request<Animal>(`/intakes/${encodeURIComponent(submission.intakeId)}/publish`, json("POST", submission), 300_000);

// ---------- models / monitoring / shelter ----------
export const getModels = () => request<ModelCatalog>("/models");
export const getServiceHealth = () => request<ServiceHealth>("/monitoring/services", {}, 120_000);
export const getPredictionDistribution = () => request<PredictionDistribution>("/monitoring/predictions");
export const getStaffFeedback = (window: "all_time" | "recent" = "all_time") =>
  request<StaffFeedback>(`/monitoring/feedback?window=${window}`);
export const getShelter = () => request<Shelter>("/shelter");
export const putShelter = (body: ShelterUpdate) => request<Shelter>("/shelter", json("PUT", body));
