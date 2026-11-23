import express from "express";
import pino from "pino";
import type { GatewayConfig } from "./config/gateway-config.js";
import { GatewayError, routeNotFound, sendGatewayError } from "./errors/gateway-error.js";
import { createMethodPolicyMiddleware } from "./middleware/method-policy.js";
import { createRateLimitMiddleware } from "./middleware/rate-limit.js";
import { createRequestContextMiddleware } from "./middleware/request-context.js";
import { registerSecurityMiddleware } from "./middleware/security.js";
import { ProxyRegistry } from "./proxy/proxy-registry.js";
import { registerGatewayRoutes } from "./routes/gateway-routes.js";
import { registerHealthRoutes } from "./routes/health-routes.js";

export function createGatewayApp(config: GatewayConfig) {
  const application = express();
  const logger = pino({ enabled: config.nodeEnv !== "test" });

  application.use(createRequestContextMiddleware());
  registerSecurityMiddleware(application, config, logger);
  registerHealthRoutes(application, config);
  application.use(createRateLimitMiddleware(config.rateLimitPerMinute));
  registerGatewayRoutes(application, new ProxyRegistry(config, logger));
  application.use(createMethodPolicyMiddleware());
  application.use((_request, response) => {
    sendGatewayError(response, routeNotFound());
  });
  application.use(
    (
      error: Error,
      _request: express.Request,
      response: express.Response,
      _next: express.NextFunction,
    ) => {
      logger.error(
        { err: error, requestId: response.locals.requestId },
        "Unhandled gateway error",
      );

      if (!response.headersSent) {
        sendGatewayError(
          response,
          new GatewayError(
            500,
            "GATEWAY_CONFIGURATION_ERROR",
            "The gateway could not process the request.",
          ),
        );
      }
    },
  );

  return application;
}
