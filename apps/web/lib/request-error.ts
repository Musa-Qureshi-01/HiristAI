class GatewayRequestError extends Error {}

export function requireOk(response: Response, message: string): void {
  if (response.ok) return;
  const id = response.headers.get("x-request-id");
  // Only display the gateway's generated UUID form, never response bodies.
  const reference = id && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)
    ? ` Reference: ${id}.`
    : "";
  throw new GatewayRequestError(message + reference);
}

export function requestErrorMessage(error: unknown, fallback: string): string {
  return error instanceof GatewayRequestError ? error.message : fallback;
}
