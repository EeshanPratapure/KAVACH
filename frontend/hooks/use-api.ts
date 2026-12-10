"use client";

import { useCallback, useEffect, useState } from "react";

interface UseApiOptions {
  /** Re-fetch every N milliseconds while the component is visible. */
  refreshInterval?: number;
}

interface UseApiResult<T> {
  data: T | undefined;
  error: Error | undefined;
  loading: boolean;
  refresh: () => Promise<void>;
}

/**
 * Small data-fetching hook: loading/error state, manual refresh and optional polling.
 * Pass a stable fetcher (e.g. `api.health`), not an inline arrow function.
 */
export function useApi<T>(fetcher: () => Promise<T>, { refreshInterval }: UseApiOptions = {}): UseApiResult<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<Error>();
  const [loading, setLoading] = useState(true);

  // Run the fetcher and report the outcome; `isActive` lets callers ignore late results.
  const load = useCallback(
    (isActive: () => boolean = () => true) =>
      fetcher().then(
        (result) => {
          if (!isActive()) return;
          setData(result);
          setError(undefined);
          setLoading(false);
        },
        (err: unknown) => {
          if (!isActive()) return;
          setError(err instanceof Error ? err : new Error(String(err)));
          setLoading(false);
        },
      ),
    [fetcher],
  );

  useEffect(() => {
    let active = true;
    const isActive = () => active;
    void load(isActive);
    const id = refreshInterval ? setInterval(() => void load(isActive), refreshInterval) : undefined;
    return () => {
      active = false;
      if (id) clearInterval(id);
    };
  }, [load, refreshInterval]);

  const refresh = useCallback(() => load(), [load]);

  return { data, error, loading, refresh };
}
