import type { IncomingMessage, ServerResponse } from "node:http";
import type { Express } from "express";
import cors from "cors";
import helmet from "helmet";
import { pinoHttp } from "pino-http";
import type { Logger } from "pino";
import type { GatewayConfig } from "../config/gateway-config.js";

export function registerSecurityMiddleware(
  application: Express,
  config: GatewayConfig,
  logger: Logger,
): void {
  application.disable("x-powered-by");
  application.set("trust proxy", 1);
  application.use(
    pinoHttp({
      logger,
      serializers: {
        req: (req) => ({ id: req.id, method: req.method, path: req.url?.split("?")[0] }),
        res: (res) => ({ statusCode: res.statusCode }),
      },
      customProps: (_request: IncomingMessage, response: ServerResponse) => ({
        requestId: response.getHeader("x-request-id"),
      }),
    }),
  );
  application.use(helmet());
  application.use(
    cors({
      origin:
        config.nodeEnv === "development" || config.nodeEnv === "test"
          ? true
          : config.corsAllowedOrigins,
      methods: ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
      credentials: true,
      allowedHeaders: [
        "Authorization",
        "Accept",
        "Content-Type",
        "User-Agent",
        "X-Request-Id",
        "X-Upload-Id",
        "X-File-Name",
        "X-Previous-Resume",
      ],
      exposedHeaders: ["X-Request-Id"],
      maxAge: 600,
    }),
  );
}
