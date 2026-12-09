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
  config: Pick<GatewayConfig, "coreServiceNames" | "aiServiceNames" | "jobSearchOperatorUserIds">,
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

      const identity = {
        clerkUserId: auth.userId,
        clerkSessionId: auth.sessionId,
      };
      const service = request.params.serviceName;
      const operatorRoute = isJobSearchOperatorRoute(request.method, request.path);
      const operator = typeof service === "string" &&
        (service === "job-sources" || service === "job-ingestion") &&
        config.coreServiceNames.has(service) && !config.aiServiceNames.has(service) &&
        operatorRoute && config.jobSearchOperatorUserIds?.has(auth.userId);
      response.locals.internalAccessToken = operator
        ? await signer.signJobSearchOperatorToken(identity)
        : await signer.signUserToken(identity);
      next();
    } catch (error) {
      next(error);
    }
  };
}

function isJobSearchOperatorRoute(method: string, path: string): boolean {
  if (path === "/sources" || path === "/admin/companies") {
    return method === "GET" || method === "POST";
  }
  const uuid = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
  if (method === "PUT") return new RegExp(`^/admin/companies/${uuid}$`, "i").test(path);
  return method === "POST" && new RegExp(
    `^(?:/sources/${uuid}/discover|/jobs/${uuid}/verify|/admin/companies/${uuid}/(?:verify|enable|pause))$`, "i",
  ).test(path);
}
