// src/config/env.ts
// Mock mode: requests to the BFF are answered by MSW (src/mocks) in the browser.
// VITE_USE_MOCK=true/false wins; if unset, `npm run dev` uses mocks and production builds do not.
export const USE_MOCK: boolean = import.meta.env.VITE_USE_MOCK
  ? import.meta.env.VITE_USE_MOCK === "true"
  : import.meta.env.DEV;
