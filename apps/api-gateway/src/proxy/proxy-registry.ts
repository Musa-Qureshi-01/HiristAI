import type { Request, RequestHandler, Response } from "express";
import { createProxyMiddleware } from "http-proxy-middleware";
import type { Logger } from "pino";
import type { GatewayConfig } from "../config/gateway-config.js";
import { GatewayError, sendGatewayError } from "../errors/gateway-error.js";
import {
  applyRequestHeaderPolicy,
  applyResponseHeaderPolicy,
} from "./header-policy.js";

type ProxyTarget = {
  target: string;
  timeoutMs: number;
};

function isExpressResponse(
  response: Response | import("node:net").Socket,
): response is Response {
  return "locals" in response;
}

function classifyUpstreamError(error: Error): GatewayError {
  const timeoutCodes = new Set([
    "ETIMEDOUT",
    "ESOCKETTIMEDOUT",
    "ECONNABORTED",
  ]);
  const errorCode = (error as NodeJS.ErrnoException).code;

  if (errorCode && timeoutCodes.has(errorCode)) {
    return new GatewayError(
      504,
      "UPSTREAM_TIMEOUT",
      "The upstream service did not respond before the gateway timeout.",
    );
  }

  return new GatewayError(
    502,
    "UPSTREAM_UNAVAILABLE",
    "The upstream service is unavailable.",
  );
}

export class ProxyRegistry {
  private readonly handlers = new Map<string, RequestHandler>();

  public constructor(
    private readonly config: GatewayConfig,
    private readonly logger: Logger,
  ) {}

  public forward(serviceName: string): RequestHandler | GatewayError {
    const target = this.resolveTarget(serviceName);

    if (target instanceof GatewayError) {
      return target;
    }

    const existingHandler = this.handlers.get(serviceName);

    if (existingHandler) {
      return existingHandler;
    }

    const handler = this.createHandler(serviceName, target);
    this.handlers.set(serviceName, handler);

    return handler;
  }

  private resolveTarget(serviceName: string): ProxyTarget | GatewayError {
    if (this.config.aiServiceNames.has(serviceName)) {
      const target = this.config.aiServiceUrls.get(serviceName);

      return target
        ? { target, timeoutMs: this.config.aiServiceTimeoutMs }
        : new GatewayError(
            503,
            "AI_SERVICE_UNAVAILABLE",
            "The requested AI service is unavailable for now.",
          );
    }

    if (this.config.coreServiceNames.has(serviceName)) {
      return {
        target: this.config.coreApiUrl,
        timeoutMs: this.config.coreApiTimeoutMs,
      };
    }

    return new GatewayError(
      404,
      "ROUTE_NOT_FOUND",
      "The requested route does not exist.",
    );
  }

  private createHandler(
    serviceName: string,
    target: ProxyTarget,
  ): RequestHandler {
    return createProxyMiddleware<Request, Response>({
      target: target.target,
      changeOrigin: true,
      proxyTimeout: target.timeoutMs,
      timeout: target.timeoutMs,
      on: {
        proxyReq: (proxyRequest, _request, response) => {
          applyRequestHeaderPolicy(
            proxyRequest,
            target.target,
            response.locals.requestId as string,
            response.locals.internalAccessToken as string | undefined,
          );
        },
        proxyRes: (proxyResponse) => {
          applyResponseHeaderPolicy(proxyResponse.headers);
        },
        error: (error, _request, response) => {
          if (!isExpressResponse(response) || response.writableEnded) {
            return;
          }

          const gatewayError = classifyUpstreamError(error);
          this.logger.warn(
            { err: error, serviceName, requestId: response.locals.requestId },
            "Upstream proxy request failed",
          );
          sendGatewayError(response, gatewayError);
        },
      },
    });
  }
}
