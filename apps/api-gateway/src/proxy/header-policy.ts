import type { ClientRequest } from "node:http";

// Note: 'authorization' is intentionally excluded from FORWARDED_STANDARD_HEADERS
// because incoming client credentials (e.g. Clerk tokens) are stripped and replaced
// with gateway-minted internal JWTs via applyRequestHeaderPolicy().
const FORWARDED_STANDARD_HEADERS = new Set([
  "accept",
  "content-type",
  "user-agent",
  "x-request-id",
]);

const BLOCKED_CUSTOM_HEADERS = new Set([
  "x-forwarded-for",
  "x-forwarded-host",
  "x-forwarded-proto",
  "x-real-ip",
  "x-readiness-token",
]);

const BLOCKED_RESPONSE_HEADERS = new Set([
  "server",
  "via",
  "x-powered-by",
  "x-aspnet-version",
  "x-runtime",
]);

export function shouldForwardRequestHeader(header: string): boolean {
  const normalizedHeader = header.toLowerCase();

  return (
    FORWARDED_STANDARD_HEADERS.has(normalizedHeader) ||
    (normalizedHeader.startsWith("x-") &&
      !BLOCKED_CUSTOM_HEADERS.has(normalizedHeader) &&
      !normalizedHeader.startsWith("x-internal-"))
  );
}

export function applyRequestHeaderPolicy(
  proxyRequest: ClientRequest,
  target: string,
  requestId: string,
  internalAccessToken?: string,
): void {
  for (const header of proxyRequest.getHeaderNames()) {
    if (!shouldForwardRequestHeader(header)) {
      proxyRequest.removeHeader(header);
    }
  }

  proxyRequest.setHeader("host", new URL(target).host);
  proxyRequest.setHeader("x-request-id", requestId);

  if (internalAccessToken) {
    proxyRequest.setHeader("authorization", `Bearer ${internalAccessToken}`);
  }
}

export function applyResponseHeaderPolicy(headers: Record<string, unknown>): void {
  for (const header of Object.keys(headers)) {
    const normalizedHeader = header.toLowerCase();

    if (
      BLOCKED_RESPONSE_HEADERS.has(normalizedHeader) ||
      normalizedHeader.startsWith("x-internal-") ||
      normalizedHeader.startsWith("x-upstream-")
    ) {
      delete headers[header];
    }
  }
}
