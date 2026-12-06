import type { Express } from "express";
import type { InternalJwtSigner } from "../auth/internal-jwt-signer.js";
import type { GatewayConfig } from "../config/gateway-config.js";
import { GatewayError, sendGatewayError } from "../errors/gateway-error.js";

export function registerOAuthCallbackRoute(
  application: Express,
  config: GatewayConfig,
  internalJwtSigner: InternalJwtSigner,
): void {
  application.get("/api/v1/integrations/:provider/callback", async (request, response) => {
    const provider = String(request.params.provider || "");
    if (provider !== "google" && provider !== "microsoft") {
      sendGatewayError(response, new GatewayError(422, "UPSTREAM_UNAVAILABLE", "Unsupported OAuth provider."));
      return;
    }
    if (!config.coreApiUrl) {
      sendGatewayError(response, new GatewayError(503, "CORE_API_UNAVAILABLE", "Core API URL is not configured."));
      return;
    }

    const queryIndex = request.originalUrl.indexOf("?");
    const qs = queryIndex >= 0 ? request.originalUrl.slice(queryIndex) : "";
    const target = `${config.coreApiUrl.replace(/\/$/, "")}/integrations/${provider}/callback${qs}`;

    try {
      const token = await internalJwtSigner.signServiceToken({
        scope: ["integrations:oauth:callback"],
      });
      const upstream = await fetch(target, {
        method: "GET",
        redirect: "manual",
        headers: {
          authorization: `Bearer ${token}`,
          "x-request-id": String(response.locals.requestId || ""),
        },
      });
      const location = upstream.headers.get("location");
      if (location) {
        response.redirect(upstream.status >= 300 && upstream.status < 400 ? upstream.status : 302, location);
        return;
      }
      const body = await upstream.text();
      response.status(upstream.status).type(upstream.headers.get("content-type") || "application/json").send(body);
    } catch {
      sendGatewayError(response, new GatewayError(502, "UPSTREAM_UNAVAILABLE", "OAuth callback upstream failed."));
    }
  });
}

