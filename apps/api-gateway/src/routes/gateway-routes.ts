import type { Express, RequestHandler } from "express";
import { sendGatewayError } from "../errors/gateway-error.js";
import { createMethodPolicyMiddleware } from "../middleware/method-policy.js";
import { ProxyRegistry } from "../proxy/proxy-registry.js";

export function registerGatewayRoutes(
  application: Express,
  proxyRegistry: ProxyRegistry,
  authenticationMiddleware: RequestHandler,
): void {
  application.use(
    "/api/v1/:serviceName",
    createMethodPolicyMiddleware(),
    authenticationMiddleware,
    (request, response, next) => {
      const serviceNameParameter = request.params.serviceName;
      const serviceName = Array.isArray(serviceNameParameter)
        ? serviceNameParameter[0]
        : serviceNameParameter;

      if (!serviceName) {
        next();
        return;
      }

      const handlerOrError = proxyRegistry.forward(serviceName);

      if ("status" in handlerOrError) {
        sendGatewayError(response, handlerOrError);
        return;
      }

      handlerOrError(request, response, next);
    },
  );
}
