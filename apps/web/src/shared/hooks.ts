import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, api } from './api';

/** Loads a URL now and every `everyMs`. Keeps the last good data if a refresh fails. */
export function usePoll<T>(url: string | null, everyMs = 10000) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const timer = useRef<number>();

  const load = useCallback(async () => {
    if (!url) return;
    try {
      setData(await api<T>(url));
      setError(null);
      setUpdatedAt(new Date());
    } catch (e) {
      setError(e as ApiError);
    }
  }, [url]);

  useEffect(() => {
    load();
    timer.current = window.setInterval(load, everyMs);
    return () => window.clearInterval(timer.current);
  }, [load, everyMs]);

  return { data, error, updatedAt, reload: load };
}

/** Reads and writes one localStorage key safely (private windows can throw). */
export function useStored<T>(key: string, initial: T): [T, (v: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? (JSON.parse(raw) as T) : initial;
    } catch {
      return initial;
    }
  });
  const set = useCallback(
    (v: T) => {
      setValue(v);
      try {
        localStorage.setItem(key, JSON.stringify(v));
      } catch {
        /* storage unavailable: keep in memory only */
      }
    },
    [key],
  );
  return [value, set];
}

/** Minutes between now and an ISO time. */
export function minutesSince(iso: string): number {
  return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
}

export function hhmm(d: Date | string | null | undefined): string {
  if (!d) return '';
  const x = typeof d === 'string' ? new Date(d) : d;
  return x.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
}
