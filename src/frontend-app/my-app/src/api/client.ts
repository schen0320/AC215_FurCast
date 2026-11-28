// src/api/client.ts
// The one interface the UI talks to. Two implementations:
//   httpClient (real BFF)  and  mockClient (in-memory fixtures)
// Selected by VITE_API_MODE in src/api/index.ts.

import type {
  Animal,
  AnimalCreate,
  AnimalList,
  AnimalUpdate,
  ApiErrorBody,
  ErrorCode,
  Health,
  ListAnimalsParams,
  ModelCatalog,
  Photo,
  RescoreTarget,
} from "@/api/types";

export interface ApiClient {
  readonly mode: "mock" | "real";
  health(): Promise<Health>;
  listAnimals(params?: ListAnimalsParams): Promise<AnimalList>;
  getAnimal(animalId: string): Promise<Animal>;
  createAnimal(body: AnimalCreate): Promise<Animal>;
  updateAnimal(animalId: string, body: AnimalUpdate): Promise<Animal>;
  uploadPhoto(animalId: string, file: File): Promise<Photo>;
  deletePhoto(animalId: string, photoId: string): Promise<void>;
  rescore(animalId: string, targets?: RescoreTarget[]): Promise<Animal>;
  listModels(): Promise<ModelCatalog>;
}

// Error thrown by both clients for non-2xx responses (contract §3.1)
export class ApiError extends Error {
  readonly status: number;
  readonly code: ErrorCode;
  readonly fields: string[];

  constructor(status: number, body: ApiErrorBody) {
    super(body.error);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.fields = body.fields ?? [];
  }
}
