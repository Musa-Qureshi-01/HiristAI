import express, { type Express } from "express";
import { verifyWebhook } from "@clerk/express/webhooks";
import type { GatewayConfig } from "../config/gateway-config.js";
import { GatewayError, sendGatewayError } from "../errors/gateway-error.js";
import { CoreWebhookForwarder } from "../proxy/core-webhook-forwarder.js";

const SUPPORTED_EVENTS = new Set([
  "user.created",
  "user.updated",
  "user.deleted",
]);

export function registerClerkWebhookRoute(
  application: Express,
  config: GatewayConfig,
  forwarder: CoreWebhookForwarder,
): void {
  application.post(
    "/webhooks/clerk",
    express.raw({ type: "application/json" }),
    async (request, response, next) => {
      try {
        const event = await verifyWebhook(request, {
          signingSecret: config.clerk.webhookSigningSecret,
        });
        const svixId = request.header("svix-id");

        if (!svixId) {
          throw new GatewayError(
            400,
            "WEBHOOK_SIGNATURE_INVALID",
            "The Clerk webhook delivery ID is missing.",
          );
        }

        if (!SUPPORTED_EVENTS.has(event.type)) {
          response.status(204).end();
          return;
        }

        if (!Buffer.isBuffer(request.body)) {
          throw new GatewayError(
            500,
            "GATEWAY_CONFIGURATION_ERROR",
            "Webhook payload must be a raw buffer.",
          );
        }

        await forwarder.forward({
          rawBody: request.body,
          svixId,
          requestId: response.locals.requestId as string,
        });
        response.status(200).json({ received: true });
      } catch (error) {
        if (error instanceof GatewayError) {
          sendGatewayError(response, error);
          return;
        }

        // Any verification error from Svix / Clerk webhook verification is a 400 Bad Request
        sendGatewayError(
          response,
          new GatewayError(
            400,
            "WEBHOOK_SIGNATURE_INVALID",
            error instanceof Error
              ? `Clerk webhook verification failed: ${error.message}`
              : "The Clerk webhook signature is invalid.",
          ),
        );
      }
    },
  );
}
