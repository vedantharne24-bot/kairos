/**
 * Minimal typed HTTP client.
 * - Access token is kept in memory only (never localStorage) to limit XSS exposure.
 * - The refresh token lives in an httpOnly cookie; a 401 triggers one single-flight refresh + retry.
 */

const BASE = import.meta.env.VITE_API_BASE ?? "/api/v1";

export interface FieldError {
  field: string | null;
  message: string;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }

  /** Field-level messages keyed by field name (from 422 responses). */
  get fieldErrors(): Record<string, string> {
    if (!Array.isArray(this.details)) return {};
    const out: Record<string, string> = {};
    for (const item of this.details as FieldError[]) {
      if (item?.field) out[item.field] = item.message;
    }
    return out;
  }
}

let accessToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;
let onSessionExpired: (() => void) | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler;
}

export function refreshSession(): Promise<string | null> {
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" })
      .then(async (response) => {
        if (!response.ok) return null;
        const data = await response.json();
        accessToken = data.access_token;
        refreshListeners.forEach((listener) => listener(data));
        return data.access_token as string;
      })
      .catch(() => null)
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

type RefreshListener = (data: { access_token: string; user: unknown }) => void;
const refreshListeners = new Set<RefreshListener>();
export function onRefresh(listener: RefreshListener) {
  refreshListeners.add(listener);
  return () => refreshListeners.delete(listener);
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  auth?: boolean;
  signal?: AbortSignal;
}

function buildUrl(path: string, query?: RequestOptions["query"]) {
  const url = `${BASE}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

async function toError(response: Response): Promise<ApiError> {
  let payload: { error?: { code?: string; message?: string; details?: unknown } } | null = null;
  try {
    payload = await response.json();
  } catch {
    /* non-JSON error */
  }
  const error = payload?.error;
  const fallback =
    response.status >= 500
      ? "The server ran into a problem. Please try again in a moment."
      : response.status === 0
        ? "Can't reach the server."
        : "Request failed.";
  return new ApiError(response.status, error?.code ?? "error", error?.message ?? fallback, error?.details);
}

async function send(path: string, options: RequestOptions, retry: boolean): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.auth !== false && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), {
      method: options.method ?? "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      credentials: "include",
      signal: options.signal,
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(0, "network_error", "Can't reach the Kairos server. Check that the backend is running.");
  }
  if (response.status === 401 && retry && options.auth !== false) {
    const token = await refreshSession();
    if (token) return send(path, options, false);
    onSessionExpired?.();
  }
  return response;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options, true);
  if (!response.ok) throw await toError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Download a binary resource (e.g. PDF) with auth, then trigger a browser save. */
export async function download(path: string, filename: string): Promise<void> {
  const response = await send(path, {}, true);
  if (!response.ok) throw await toError(response);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
