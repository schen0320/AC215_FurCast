// src/hooks/useApiQuery.ts
// Minimal data fetching: loading / error / data for one request, re-run when `key` changes.

import { useCallback, useEffect, useState } from "react";

interface QueryState<T> {
  data: T | undefined;
  error: Error | undefined;
  loading: boolean;
}

export function useApiQuery<T>(fetcher: () => Promise<T>, key: string) {
  const [state, setState] = useState<QueryState<T>>({ data: undefined, error: undefined, loading: true });
  const [version, setVersion] = useState(0);
  const [requested, setRequested] = useState({ key, version });

  // Mark loading synchronously when the request changes (avoids setState inside the effect body)
  if (requested.key !== key || requested.version !== version) {
    setRequested({ key, version });
    setState((s) => ({ ...s, loading: true, error: undefined }));
  }

  useEffect(() => {
    let cancelled = false;
    fetcher().then(
      (data) => !cancelled && setState({ data, error: undefined, loading: false }),
      (error: unknown) =>
        !cancelled &&
        setState((s) => ({ ...s, error: error instanceof Error ? error : new Error(String(error)), loading: false }))
    );
    return () => {
      cancelled = true;
    };
    // `key` identifies the request; fetcher is recreated every render
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const setData = useCallback((data: T) => setState({ data, error: undefined, loading: false }), []);
  return { ...state, reload, setData };
}
