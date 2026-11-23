import { clerkMiddleware, getAuth } from "@clerk/express";
import type { RequestHandler } from "express";
import type { GatewayConfig } from "../../config/gateway-config.js";
import { GatewayError, sendGatewayError } from "../../errors/gateway-error.js";
import { InternalJwtSigner } from "../../auth/internal-jwt-signer.js";

export function createClerkSessionMiddleware(
  config: GatewayConfig,
): RequestHandler {
  return clerkMiddleware({
    secretKey: config.clerk.secretKey,
    publishableKey: config.clerk.publishableKey,
    authorizedParties: config.clerk.authorizedParties,
  });
}

export function createRequireClerkSessionMiddleware(
  signer: InternalJwtSigner,
): RequestHandler {
  return async (request, response, next) => {
    if (request.method === "OPTIONS") {
      next();
      return;
    }

    try {
      const auth = getAuth(request, { acceptsToken: "session_token" });

      if (!auth.isAuthenticated || !auth.userId || !auth.sessionId) {
        sendGatewayError(
          response,
          new GatewayError(
            401,
            "AUTHENTICATION_REQUIRED",
            "A valid Clerk session is required.",
          ),
        );
        return;
      }

      response.locals.internalAccessToken = await signer.signUserToken({
        clerkUserId: auth.userId,
        clerkSessionId: auth.sessionId,
      });
      next();
    } catch (error) {
      next(error);
    }
  };
}
