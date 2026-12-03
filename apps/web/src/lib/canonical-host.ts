// Canonical origin is the non-www https host already used by robots.txt `Host`
// and the homepage canonical tag (`https://getbeam.fyi`).

export const CANONICAL_ORIGIN = "https://getbeam.fyi";
export const CANONICAL_HOST = "getbeam.fyi";

function bareHost(host: string): string {
  return host.split(":")[0].trim().toLowerCase();
}

/**
 * Permanent redirect target for http and www requests that reach the app.
 * Returns null when the request is already on the canonical origin, or when
 * the host is something else (preview URLs, localhost).
 */
export function canonicalRedirectTarget(
  hostHeader: string | null,
  forwardedProto: string | null,
  pathname: string,
  search: string
): string | null {
  if (!hostHeader) return null;
  const host = bareHost(hostHeader);
  const isApex = host === CANONICAL_HOST;
  const isWww = host === `www.${CANONICAL_HOST}`;
  if (!isApex && !isWww) return null;

  const proto = (forwardedProto || "").split(",")[0].trim().toLowerCase();
  const isHttp = proto === "http";
  if (isApex && !isHttp) return null;

  return `${CANONICAL_ORIGIN}${pathname || "/"}${search || ""}`;
}

const NOINDEX_PREFIXES = ["/sign-in", "/sign-up", "/login", "/signup"];

export function isAuthNoindexPath(pathname: string): boolean {
  return NOINDEX_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
}
