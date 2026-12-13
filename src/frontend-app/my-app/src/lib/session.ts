// src/lib/session.ts
// The signed-in staff member (draft login, contract §3.3). Kept in sessionStorage so it ends
// when the browser tab closes; every read and write is wrapped because storage can be
// unavailable (private mode, blocked site data). Components read it with useSession().

import { useSyncExternalStore } from "react";
import { USE_MOCK } from "@/config/env";
import type { LoginResponse } from "@/types/api";

const KEY = "furcast:session:v1";
export type Session = LoginResponse;

const listeners = new Set<() => void>();
let cached: Session | null | undefined; // undefined = not read yet

function read(): Session | null {
  if (cached !== undefined) return cached;
  if (!USE_MOCK) return (cached = null);
  try {
    const raw = sessionStorage.getItem(KEY);
    const s = raw ? (JSON.parse(raw) as Session) : null;
    cached = s && s.token && s.staff?.name && new Date(s.expiresAt) > new Date() ? s : null;
  } catch {
    cached = null;
  }
  return cached;
}

function emit() {
  listeners.forEach((l) => l());
}

export function getSession(): Session | null {
  const s = read();
  // Expired while the tab was open: treat as signed out
  if (USE_MOCK && s && new Date(s.expiresAt) <= new Date()) {
    clearSession();
    return null;
  }
  return s;
}

export function setSession(s: Session) {
  cached = s;
  if (!USE_MOCK) {
    emit();
    return;
  }
  try {
    sessionStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    // storage unavailable: the session lasts until the page reloads
  }
  emit();
}

export function clearSession() {
  cached = null;
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // ignore
  }
  emit();
}

export function useSession(): Session | null {
  return useSyncExternalStore(
    (onChange) => {
      listeners.add(onChange);
      return () => listeners.delete(onChange);
    },
    getSession,
    () => null
  );
}
