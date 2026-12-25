const INGEST_PATH = "/api/v1/events/ingest";

/**
 * 503 for a request that never reached the API (or lost its connection to it).
 *
 * On the pixel ingest path the Origin is mirrored exactly as the API does, so a
 * browser reports a plain 503 instead of a CORS error on the customer's site.
 * Nothing else from the caller is echoed.
 */
export function unavailable(request: Request, retryAfterSeconds: number): Response {
  const headers = new Headers({
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
    "Retry-After": String(retryAfterSeconds),
  });
  if (new URL(request.url).pathname === INGEST_PATH) {
    const origin = request.headers.get("Origin");
    headers.set("Access-Control-Allow-Origin", origin ?? "*");
    if (origin) {
      headers.set("Access-Control-Allow-Credentials", "true");
      headers.set("Vary", "Origin");
    }
  }
  const body = JSON.stringify({ detail: "Service temporarily unavailable. Please retry shortly." });
  return new Response(body, { status: 503, headers });
}
