/**
 * Optional error reporting with Sentry, on only when NEXT_PUBLIC_SENTRY_DSN is
 * set at build time. The SDK is loaded lazily, so builds without a DSN don't
 * ship it.
 *
 * Privacy: no user identity, cookies, IP or request bodies are sent, and
 * breadcrumbs from typing and console output are dropped (they could contain
 * the learner's code). Only the error, its stack, the page path and the
 * API request ID go out.
 */
import type { ErrorEvent, Breadcrumb } from "@sentry/browser";

const DSN = process.env.NEXT_PUBLIC_SENTRY_DSN;

type Sentry = typeof import("@sentry/browser");
let sentry: Promise<Sentry | null> | null = null;

export function scrubEvent(event: ErrorEvent): ErrorEvent {
  delete event.user;
  if (event.request) {
    delete event.request.cookies;
    delete event.request.headers;
    delete event.request.data;
    delete event.request.query_string;
    if (event.request.url) event.request.url = event.request.url.split("?")[0];
  }
  return event;
}

export function keepBreadcrumb(b: Breadcrumb): Breadcrumb | null {
  if (b.category === "ui.input" || b.category === "console") return null;
  return b;
}

export function initMonitoring(): Promise<Sentry | null> {
  if (!DSN || typeof window === "undefined") return Promise.resolve(null);
  sentry ??= import("@sentry/browser").then((S) => {
    S.init({
      dsn: DSN,
      environment: process.env.NEXT_PUBLIC_ENV || "production",
      tracesSampleRate: 0,
      beforeSend: scrubEvent,
      beforeBreadcrumb: keepBreadcrumb,
    });
    return S;
  });
  return sentry;
}

/** Report an error we caught ourselves (error boundary, failed API call). */
export function reportError(err: unknown, context: Record<string, string> = {}) {
  if (!DSN) return;
  const requestId = (err as { requestId?: string | null })?.requestId;
  initMonitoring().then((S) =>
    S?.captureException(err, { tags: { ...context, ...(requestId ? { request_id: requestId } : {}) } }),
  );
}
