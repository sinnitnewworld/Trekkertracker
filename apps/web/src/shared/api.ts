/** Small fetch wrapper for the Trekker Tracker App API (RFC 9457 errors, cookie sessions). */

export interface Problem {
  status: number;
  code: string;
  title: string;
  errors?: { field: string; code: string; message: string }[];
  [k: string]: unknown;
}

export class ApiError extends Error {
  constructor(public problem: Problem) {
    super(problem.title);
  }
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  let body = init.body;
  if (init.json !== undefined) {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers, body, credentials: 'same-origin' });
  } catch {
    throw new ApiError({ status: 0, code: 'offline', title: "Can't reach the field station" });
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError({ status: res.status, code: data.code ?? 'error', title: data.title ?? res.statusText, ...data });
  }
  return data as T;
}

export const siteUrl = (siteId: string, path: string) => `/app/v1/sites/${siteId}${path}`;

/** Random UUID v4. crypto.randomUUID only exists on HTTPS pages, so build one from getRandomValues as a fallback. */
export function uuid(): string {
  if (typeof crypto.randomUUID === 'function' && window.isSecureContext) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/** A random wristband code (128 bits), for wristbands printed after check-in. */
export function newWristbandCode(): string {
  const b = new Uint8Array(16);
  crypto.getRandomValues(b);
  return btoa(String.fromCharCode(...b)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
