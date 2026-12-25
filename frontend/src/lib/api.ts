import { reportError } from "./monitoring";

/** Message from an unknown thrown value. */
export function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

/** An HTTP error from the API, with its status code. */
export class ApiError extends Error {
  status: number;
  /** The API's X-Request-ID, to find this request in the backend logs. */
  requestId: string | null;
  constructor(status: number, message: string, requestId: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.requestId = requestId;
  }
}

async function readError(res: Response): Promise<ApiError> {
  const text = await res.text();
  let message = text;
  try {
    const body = JSON.parse(text);
    if (typeof body?.detail === "string") message = body.detail;
  } catch {
    // not JSON: keep the raw text
  }
  const err = new ApiError(res.status, message || `HTTP ${res.status}`, res.headers?.get("X-Request-ID") ?? null);
  // 5xx is our bug; 4xx (not logged in, no consent, validation) is expected.
  if (res.status >= 500) reportError(err);
  return err;
}

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

/**
 * What to tell the learner when the browser couldn't get an answer from the API at all.
 * The browser only says "Failed to fetch", which hides the three usual causes: the server is
 * down, the page is open at an address the server doesn't accept (on a laptop, often the
 * "Network" address that `next dev` prints), or the server crashed before answering.
 */
export function networkErrorMessage(apiBase: string, pageUrl: string | null): string {
  let base = "We couldn't reach the server. Check your connection and try again.";
  let api: URL | null = null;
  try {
    api = new URL(apiBase, pageUrl ?? undefined);
  } catch {
    return base;
  }
  const page = pageUrl ? new URL(pageUrl) : null;
  if (LOCAL_HOSTS.has(api.hostname)) {
    base = `We couldn't reach the server at ${api.origin}. Check that the backend is running, then try again.`;
    if (page && page.hostname !== "localhost") {
      return `${base} Also open this page at http://localhost:${page.port || "80"} rather than ${page.origin}: the server only accepts that address.`;
    }
  }
  return base;
}

/** fetch() that turns a network failure into a readable ApiError (status 0). */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(`${API_BASE}${path}`, { credentials: "include", ...init });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    const page = typeof window !== "undefined" ? window.location.href : null;
    throw new ApiError(0, networkErrorMessage(API_BASE, page));
  }
}

// Auth travels in an httpOnly cookie set by the API, so every request must
// include credentials. Page scripts never see the token.
export async function postJSON(path: string, body: unknown) {
  const res = await apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw await readError(res);
  return res.json();
}

export async function getJSON(path: string) {
  const res = await apiFetch(path);
  if (!res.ok) throw await readError(res);
  return res.json();
}

export async function deleteJSON(path: string) {
  const res = await apiFetch(path, { method: "DELETE" });
  if (!res.ok) throw await readError(res);
  return res.json();
}
