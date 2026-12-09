"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Fetch data on mount and when `key` changes; `reload()` refetches and resolves once state is set. */
export function useLoad<T>(fetcher: () => Promise<T>, key: unknown = null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ref = useRef(fetcher);
  useEffect(() => {
    ref.current = fetcher;
  });

  useEffect(() => {
    let alive = true;
    ref.current()
      .then((d) => alive && (setData(d), setError(null)))
      .catch((e) => alive && setError(String(e)));
    return () => {
      alive = false;
    };
  }, [key]);

  const reload = useCallback(async () => {
    try {
      setData(await ref.current());
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  return { data, error, reload };
}
