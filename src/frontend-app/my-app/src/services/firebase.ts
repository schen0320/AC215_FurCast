import { initializeApp } from "firebase/app";
import { browserSessionPersistence, initializeAuth } from "firebase/auth";

let auth: ReturnType<typeof initializeAuth> | undefined;

export function firebaseAuth() {
  if (auth) return auth;
  const { VITE_FIREBASE_API_KEY: apiKey, VITE_FIREBASE_AUTH_DOMAIN: authDomain,
    VITE_FIREBASE_PROJECT_ID: projectId, VITE_FIREBASE_APP_ID: appId } = import.meta.env;
  if (!apiKey || !authDomain || !projectId || !appId) {
    throw new Error("Firebase is not configured for this build. Contact your administrator.");
  }
  auth = initializeAuth(initializeApp({ apiKey, authDomain, projectId, appId }), {
    persistence: browserSessionPersistence,
  });
  return auth;
}
