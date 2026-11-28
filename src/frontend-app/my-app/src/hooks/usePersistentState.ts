import { useEffect, useState } from "react";

// useState that is mirrored to localStorage. Storage failures are ignored on purpose
// (private mode / quota): the state still works for the current session.
export function usePersistentState<T>(storageKey: string, initialValue: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      return saved !== null ? (JSON.parse(saved) as T) : initialValue;
    } catch {
      return initialValue;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(value));
    } catch {
      /* storage unavailable: keep in-memory state only */
    }
  }, [storageKey, value]);

  return [value, setValue] as const;
}
