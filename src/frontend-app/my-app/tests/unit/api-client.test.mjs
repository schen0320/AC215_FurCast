import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { stripTypeScriptTypes } from "node:module";
import test from "node:test";
import { createContext, SourceTextModule, SyntheticModule } from "node:vm";

const source = await readFile(new URL("../../src/services/api.ts", import.meta.url), "utf8");

async function client(fetch, token) {
  const context = createContext({
    fetch, AbortController, DOMException, Headers, URLSearchParams, FormData, setTimeout, clearTimeout,
  });
  const dependencies = {
    "@/config/env": { USE_MOCK: true },
    "@/lib/session": { getSession: () => token ? { token } : null, clearSession() {}, setSession() {} },
    "@/services/firebase": { firebaseAuth: () => assert.fail("Mock session must not use Firebase") },
    "firebase/auth": {
      browserPopupRedirectResolver: {},
      createUserWithEmailAndPassword() {},
      GoogleAuthProvider: class {},
      onAuthStateChanged() {},
      sendEmailVerification() {},
      signInWithEmailAndPassword() {},
      signInWithPopup() {},
      signOut() {},
    },
  };
  const module = new SourceTextModule(stripTypeScriptTypes(source), {
    context,
    initializeImportMeta(meta) {
      meta.env = { VITE_API_BASE_URL: "/api/v1/" };
    },
  });
  await module.link((specifier) => {
    const exports = dependencies[specifier];
    assert.ok(exports, `Unexpected import ${specifier}`);
    return new SyntheticModule(Object.keys(exports), function () {
      for (const [name, value] of Object.entries(exports)) this.setExport(name, value);
    }, { context });
  });
  await module.evaluate();
  return module.namespace;
}

test("animal list filters use the BFF contract's comma-separated query format", async () => {
  const api = await client(async (path) => {
    const url = new URL(path, "https://furcast.test");
    assert.equal(url.pathname, "/api/v1/animals");
    assert.equal(url.searchParams.get("species"), "Dog,Cat");
    assert.equal(url.searchParams.get("page"), "2");
    assert.equal(url.searchParams.get("hasPhoto"), "false");
    assert.equal(url.searchParams.has("search"), false);
    return Response.json({ items: [], total: 0 });
  });
  const list = await api.listAnimals({ species: ["Dog", "Cat"], page: 2, hasPhoto: false, search: "" });
  assert.equal(list.total, 0);
});

test("intake photo uploads encode the ID and send one files part per photo", async () => {
  const api = await client(async (path, request) => {
    assert.equal(path, "/api/v1/intakes/intake%2F42/photos");
    assert.equal(request.method, "POST");
    assert.equal(request.headers.get("Content-Type"), null);
    assert.equal(request.headers.get("Authorization"), "Bearer fixture-token");
    assert.deepEqual(request.body.getAll("files").map((file) => file.name), ["front.png", "side.png"]);
    return Response.json({ photos: [] });
  }, "fixture-token");
  await api.uploadIntakePhotos("intake/42", [
    new File(["front"], "front.png", { type: "image/png" }),
    new File(["side"], "side.png", { type: "image/png" }),
  ]);
});

test("validation errors preserve code, message and field paths", async () => {
  const api = await client(async () => Response.json({
    error: { code: "VALIDATION_ERROR", message: "Invalid animal", fields: ["intake.ageDays"] },
  }, { status: 422 }));
  await assert.rejects(() => api.getAnimal("a"), (error) => {
    assert.ok(error instanceof api.ApiError);
    assert.equal(error.status, 422);
    assert.equal(error.code, "VALIDATION_ERROR");
    assert.equal(error.message, "Invalid animal");
    assert.deepEqual(Array.from(error.fields), ["intake.ageDays"]);
    return true;
  });
});

test("transport failures and upstream timeouts map to different UI errors", async () => {
  for (const [cause, code] of [
    [new TypeError("offline"), "NETWORK_ERROR"],
    [new DOMException("aborted", "AbortError"), "TIMEOUT"],
  ]) {
    const api = await client(async () => { throw cause; });
    await assert.rejects(() => api.getHealth(), { status: 0, code });
  }
});
