import { useEffect, useState } from "react";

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
      // storage full or unavailable (private mode): keep the in-memory state only
    }
  }, [storageKey, value]);

  return [value, setValue] as const;
}
