import type { Response } from "express";

export type GatewayErrorCode =
  | "AI_SERVICE_UNAVAILABLE"
  | "AUTHENTICATION_REQUIRED"
  | "CORE_API_UNAVAILABLE"
  | "GATEWAY_CONFIGURATION_ERROR"
  | "METHOD_NOT_ALLOWED"
  | "RATE_LIMITED"
  | "READINESS_UNAUTHORIZED"
  | "ROUTE_NOT_FOUND"
  | "UPSTREAM_TIMEOUT"
  | "UPSTREAM_UNAVAILABLE"
  | "WEBHOOK_DELIVERY_FAILED"
  | "WEBHOOK_SIGNATURE_INVALID";

export class GatewayError extends Error {
  public constructor(
    public readonly status: number,
    public readonly code: GatewayErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "GatewayError";
  }
}

export function sendGatewayError(response: Response, error: GatewayError): void {
  if (response.headersSent) {
    return;
  }

  response.status(error.status).json({
    error: {
      code: error.code,
      message: error.message,
      requestId: response.locals.requestId,
    },
  });
}

export function routeNotFound(): GatewayError {
  return new GatewayError(
    404,
    "ROUTE_NOT_FOUND",
    "The requested route does not exist.",
  );
}
