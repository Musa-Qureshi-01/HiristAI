import type { Express } from "express";
import { InternalJwtSigner } from "../auth/internal-jwt-signer.js";

export function registerInternalJwksRoute(
  application: Express,
  signer: InternalJwtSigner,
): void {
  application.get(
    "/.well-known/hiristai-internal-jwks.json",
    async (_request, response, next) => {
      try {
        const jwks = await signer.getJwks();
        response.setHeader("Cache-Control", "public, max-age=300");
        response.status(200).json(jwks);
      } catch (error) {
        next(error);
      }
    },
  );
}
