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

export function uuid(): string {
  return crypto.randomUUID();
}

/** A random wristband code (128 bits), for wristbands printed after check-in. */
export function newWristbandCode(): string {
  const b = new Uint8Array(16);
  crypto.getRandomValues(b);
  return btoa(String.fromCharCode(...b)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
