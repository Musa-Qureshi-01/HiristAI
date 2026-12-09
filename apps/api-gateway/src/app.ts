import express from "express";
import pino from "pino";
import { InternalJwtSigner } from "./auth/internal-jwt-signer.js";
import type { GatewayConfig } from "./config/gateway-config.js";
import { GatewayError, routeNotFound, sendGatewayError } from "./errors/gateway-error.js";
import { createMethodPolicyMiddleware } from "./middleware/method-policy.js";
import { createRateLimitMiddleware } from "./middleware/rate-limit.js";
import { createRequestContextMiddleware } from "./middleware/request-context.js";
import { registerSecurityMiddleware } from "./middleware/security.js";
import {
  createClerkSessionMiddleware,
  createRequireClerkSessionMiddleware,
} from "./middleware/authentication/clerk-authentication.js";
import { CoreWebhookForwarder } from "./proxy/core-webhook-forwarder.js";
import { ProxyRegistry } from "./proxy/proxy-registry.js";
import { registerClerkWebhookRoute } from "./routes/clerk-webhook-route.js";
import { registerGatewayRoutes } from "./routes/gateway-routes.js";
import { registerHealthRoutes } from "./routes/health-routes.js";
import { registerInternalJwksRoute } from "./routes/internal-jwks-route.js";
import { registerOAuthCallbackRoute } from "./routes/oauth-callback-route.js";

export type GatewayDependencies = {
  clerkSessionMiddleware?: express.RequestHandler;
  authenticationMiddleware?: express.RequestHandler;
  internalJwtSigner?: InternalJwtSigner;
};

export function createGatewayApp(
  config: GatewayConfig,
  dependencies: GatewayDependencies = {},
) {
  const application = express();
  const logger = pino({ enabled: config.nodeEnv !== "test" });
  const internalJwtSigner =
    dependencies.internalJwtSigner ?? new InternalJwtSigner(config.internalJwt);
  const authenticationMiddleware =
    dependencies.authenticationMiddleware ??
    createRequireClerkSessionMiddleware(internalJwtSigner, config);
  const clerkSessionMiddleware =
    dependencies.clerkSessionMiddleware ?? createClerkSessionMiddleware(config);

  application.use(createRequestContextMiddleware());
  registerSecurityMiddleware(application, config, logger);
  registerHealthRoutes(application, config);
  registerInternalJwksRoute(application, internalJwtSigner);
  application.use(createRateLimitMiddleware(config.rateLimitPerMinute));
  registerClerkWebhookRoute(
    application,
    config,
    new CoreWebhookForwarder(config, internalJwtSigner),
  );
  registerOAuthCallbackRoute(application, config, internalJwtSigner);
  application.use("/api/v1", clerkSessionMiddleware);
  registerGatewayRoutes(
    application,
    new ProxyRegistry(config, logger),
    authenticationMiddleware,
  );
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
