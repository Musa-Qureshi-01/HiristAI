import type { RequestHandler } from "express";
import { RateLimiterMemory } from "rate-limiter-flexible";
import { GatewayError, sendGatewayError } from "../errors/gateway-error.js";

export function createRateLimitMiddleware(
  requestsPerMinute: number,
): RequestHandler {
  const rateLimiter = new RateLimiterMemory({
    points: requestsPerMinute,
    duration: 60,
  });

  return (request, response, next) => {
    if (request.path === "/health" || request.path === "/ready") {
      next();
      return;
    }

    const clientIp = request.ip ?? request.socket.remoteAddress ?? "unknown";

    rateLimiter.consume(clientIp).then(
      () => next(),
      (result: unknown) => {
        if (result instanceof Error) {
          next(result);
          return;
        }

        const rateLimitResult = result as { msBeforeNext?: number };
        const retryAfter = Math.max(
          1,
          Math.ceil((rateLimitResult.msBeforeNext ?? 1000) / 1000),
        );
        response.setHeader("Retry-After", String(retryAfter));
        sendGatewayError(
          response,
          new GatewayError(
            429,
            "RATE_LIMITED",
            "Too many requests. Please try again later.",
          ),
        );
      },
    );
  };
}
