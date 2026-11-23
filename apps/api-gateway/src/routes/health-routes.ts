import { timingSafeEqual } from "node:crypto";
import type { Express } from "express";
import type { GatewayConfig } from "../config/gateway-config.js";
import { GatewayError, sendGatewayError } from "../errors/gateway-error.js";

function hasValidReadinessToken(
  receivedToken: string | undefined,
  expectedToken: string,
): boolean {
  if (!receivedToken) {
    return false;
  }

  const received = Buffer.from(receivedToken);
  const expected = Buffer.from(expectedToken);

  return (
    received.length === expected.length && timingSafeEqual(received, expected)
  );
}

export function registerHealthRoutes(
  application: Express,
  config: GatewayConfig,
): void {
  application.get("/health", (_request, response) => {
    response.status(200).json({ status: "ok" });
  });

  application.get("/ready", async (request, response) => {
    if (
      !hasValidReadinessToken(
        request.header("x-readiness-token"),
        config.readinessToken,
      )
    ) {
      sendGatewayError(
        response,
        new GatewayError(
          401,
          "READINESS_UNAUTHORIZED",
          "A valid readiness token is required.",
        ),
      );
      return;
    }

    try {
      const healthUrl = new URL("/health", config.coreApiUrl);
      const upstreamResponse = await fetch(healthUrl, {
        headers: { "x-request-id": response.locals.requestId as string },
        signal: AbortSignal.timeout(config.readinessTimeoutMs),
      });

      if (!upstreamResponse.ok) {
        throw new Error("Core API readiness probe failed.");
      }

      response.status(200).json({ status: "ready" });
    } catch {
      sendGatewayError(
        response,
        new GatewayError(
          503,
          "CORE_API_UNAVAILABLE",
          "The core API is unavailable.",
        ),
      );
    }
  });
}
