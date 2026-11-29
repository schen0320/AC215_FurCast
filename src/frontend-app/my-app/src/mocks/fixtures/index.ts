// src/mocks/fixtures/index.ts
// Mock fixtures, importable by the browser mock and by tests.
//   animals.ts        seed animals, REAL Austin results (MS3 README §2.4), Pawpularity values
//   breed.ts          REAL breed-model outputs (docs/reports/breed_identification/external_commons_v1/predictions.json)
//   modelCatalog.json GET /models body, copied from docs/ms4/backend_api_contract.md §8.1
export * from "@/mocks/fixtures/animals";
export * from "@/mocks/fixtures/breed";
export { default as MODEL_CATALOG } from "@/mocks/fixtures/modelCatalog.json";
