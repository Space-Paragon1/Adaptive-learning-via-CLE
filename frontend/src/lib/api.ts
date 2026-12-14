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

// Auth travels in an httpOnly cookie set by the API, so every request must
// include credentials. Page scripts never see the token.
export async function postJSON(path: string, body: unknown) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(body),
  });
  if (!res.ok) throw await readError(res);
  return res.json();
}

export async function getJSON(path: string) {
  const res = await fetch(`${API_BASE}${path}`, { credentials: "include" });
  if (!res.ok) throw await readError(res);
  return res.json();
}

export async function deleteJSON(path: string) {
  const res = await fetch(`${API_BASE}${path}`, { method: "DELETE", credentials: "include" });
  if (!res.ok) throw await readError(res);
  return res.json();
}
