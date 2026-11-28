// Loads docs/ms4/openapi.yaml and returns Ajv validators for its component schemas.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import Ajv2020 from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { parse } from "yaml";

const here = dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = resolve(here, "../../../..");
export const OPENAPI_PATH = resolve(REPO_ROOT, "docs/ms4/openapi.yaml");
export const CONTRACT_PATH = resolve(REPO_ROOT, "docs/ms4/backend_api_contract.md");

const spec = parse(readFileSync(OPENAPI_PATH, "utf8"));
const ajv = new Ajv2020({ strict: false, allErrors: true });
addFormats(ajv);
ajv.addSchema({ $id: "openapi", components: spec.components });

export function validate(schemaName: string, value: unknown): string[] {
  const fn = ajv.getSchema(`openapi#/components/schemas/${schemaName}`);
  if (!fn) throw new Error(`Unknown schema ${schemaName}`);
  if (fn(value)) return [];
  return (fn.errors ?? []).map((e) => `${e.instancePath || "/"} ${e.message}`);
}

// JSON code blocks in the contract markdown (non-JSON blocks are skipped)
export function contractJsonExamples(): unknown[] {
  const md = readFileSync(CONTRACT_PATH, "utf8");
  const out: unknown[] = [];
  for (const m of md.matchAll(/```json\n([\s\S]*?)```/g)) {
    try {
      out.push(JSON.parse(m[1]));
    } catch {
      // illustrative blocks with comments / ellipses
    }
  }
  return out;
}
