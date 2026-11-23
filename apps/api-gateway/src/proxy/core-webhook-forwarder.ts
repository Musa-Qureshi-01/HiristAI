import type { GatewayConfig } from "../config/gateway-config.js";
import { GatewayError } from "../errors/gateway-error.js";
import { InternalJwtSigner } from "../auth/internal-jwt-signer.js";

export class CoreWebhookForwarder {
  public constructor(
    private readonly config: GatewayConfig,
    private readonly signer: InternalJwtSigner,
  ) {}

  public async forward(input: {
    rawBody: Buffer;
    svixId: string;
    requestId: string;
  }): Promise<void> {
    const accessToken = await this.signer.signServiceToken({
      scope: ["webhooks:clerk:deliver"],
      eventId: input.svixId,
    });
    const endpoint = new URL(
      this.config.coreClerkWebhookPath,
      this.config.coreApiUrl,
    );

    let upstreamResponse: Response;

    try {
      upstreamResponse = await fetch(endpoint, {
        method: "POST",
        headers: {
          authorization: `Bearer ${accessToken}`,
          "content-type": "application/json",
          "x-clerk-svix-id": input.svixId,
          "x-request-id": input.requestId,
        },
        body: new Uint8Array(input.rawBody),
        signal: AbortSignal.timeout(this.config.coreApiTimeoutMs),
      });
    } catch {
      throw new GatewayError(
        502,
        "WEBHOOK_DELIVERY_FAILED",
        "The verified webhook could not be delivered to the Core Backend.",
      );
    }

    if (!upstreamResponse.ok) {
      throw new GatewayError(
        502,
        "WEBHOOK_DELIVERY_FAILED",
        "The verified webhook could not be accepted by the Core Backend.",
      );
    }
  }
}
