// src/mocks/browser.ts — MSW worker for VITE_USE_MOCK=true
import { setupWorker } from "msw/browser";
import { handlers } from "@/mocks/handlers";

export const worker = setupWorker(...handlers);
