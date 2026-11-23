import type { RequestHandler } from "express";
import { GatewayError, sendGatewayError } from "../errors/gateway-error.js";

export const SUPPORTED_METHODS = [
  "GET",
  "POST",
  "PUT",
  "PATCH",
  "DELETE",
  "HEAD",
  "OPTIONS",
] as const;

export function isSupportedMethod(method: string): boolean {
  return SUPPORTED_METHODS.includes(
    method as (typeof SUPPORTED_METHODS)[number],
  );
}

export function createMethodPolicyMiddleware(): RequestHandler {
  return (request, response, next) => {
    if (isSupportedMethod(request.method)) {
      next();
      return;
    }

    response.setHeader("Allow", SUPPORTED_METHODS.join(", "));
    sendGatewayError(
      response,
      new GatewayError(
        405,
        "METHOD_NOT_ALLOWED",
        "The HTTP method is not supported by this gateway.",
      ),
    );
  };
}
