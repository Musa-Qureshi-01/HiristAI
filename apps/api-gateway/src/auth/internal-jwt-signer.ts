import { createPublicKey, randomUUID } from "node:crypto";
import {
  importPKCS8,
  SignJWT,
  type JWK,
} from "jose";
import type { GatewayConfig } from "../config/gateway-config.js";

type AdditionalJwks = { keys: JWK[] };

export class InternalJwtSigner {
  private signingKey: Promise<CryptoKey> | undefined;

  public constructor(private readonly config: GatewayConfig["internalJwt"]) {}

  private getSigningKey(): Promise<CryptoKey> {
    if (!this.signingKey) {
      this.signingKey = Promise.resolve().then(() => {
        const pem = Buffer.from(
          this.config.ed25519PrivateKeyBase64,
          "base64",
        ).toString("utf8");

        if (!pem.includes("BEGIN PRIVATE KEY")) {
          throw new Error(
            "INTERNAL_JWT_ED25519_PRIVATE_KEY_BASE64 must decode to a PKCS#8 private key.",
          );
        }

        return importPKCS8(pem, "EdDSA");
      });
    }

    return this.signingKey;
  }

  public async initialize(): Promise<void> {
    await this.getSigningKey();
    await this.getJwks();
  }

  public async signUserToken(input: {
    clerkUserId: string;
    clerkSessionId: string;
  }): Promise<string> {
    return this.sign({
      subject: input.clerkUserId,
      sessionId: input.clerkSessionId,
      scope: ["user:request"],
    });
  }

  public async signServiceToken(input: {
    scope: string[];
    eventId?: string;
  }): Promise<string> {
    return this.sign({
      subject: "service:hiristai-api-gateway",
      scope: input.scope,
      eventId: input.eventId,
    });
  }

  public async signJobSearchOperatorToken(input: {
    clerkUserId: string;
    clerkSessionId: string;
  }): Promise<string> {
    return this.sign({
      subject: input.clerkUserId,
      sessionId: input.clerkSessionId,
      scope: ["admin:jobs"],
      ttlSeconds: Math.min(this.config.ttlSeconds, 60),
    });
  }

  public async getJwks(): Promise<AdditionalJwks> {
    const pem = Buffer.from(this.config.ed25519PrivateKeyBase64, "base64");
    const activePublicJwk = createPublicKey(pem).export({ format: "jwk" });

    const configuredKeys = this.parseAdditionalPublicJwks();
    const keys = [
      {
        ...activePublicJwk,
        kid: this.config.activeKeyId,
        alg: "EdDSA",
        use: "sig",
      },
      ...configuredKeys.filter((key) => key.kid !== this.config.activeKeyId),
    ];

    return { keys };
  }

  private async sign(input: {
    subject: string;
    scope: string[];
    sessionId?: string;
    eventId?: string;
    ttlSeconds?: number;
  }): Promise<string> {
    const signingKey = await this.getSigningKey();
    const claims: Record<string, string | string[]> = { scope: input.scope };

    if (input.sessionId) {
      claims.sid = input.sessionId;
    }

    if (input.eventId) {
      claims.event_id = input.eventId;
    }

    return new SignJWT(claims)
      .setProtectedHeader({
        alg: "EdDSA",
        kid: this.config.activeKeyId,
        typ: "JWT",
      })
      .setIssuer(this.config.issuer)
      .setAudience(this.config.audience)
      .setSubject(input.subject)
      .setIssuedAt()
      .setExpirationTime(`${input.ttlSeconds ?? this.config.ttlSeconds}s`)
      .setJti(randomUUID())
      .sign(signingKey);
  }

  private parseAdditionalPublicJwks(): JWK[] {
    let parsed: unknown;

    try {
      parsed = JSON.parse(this.config.additionalPublicJwks);
    } catch {
      throw new Error("INTERNAL_JWT_ADDITIONAL_PUBLIC_JWKS must be valid JSON.");
    }

    if (
      !parsed ||
      typeof parsed !== "object" ||
      !Array.isArray((parsed as AdditionalJwks).keys)
    ) {
      throw new Error(
        "INTERNAL_JWT_ADDITIONAL_PUBLIC_JWKS must be a JWKS object with a keys array.",
      );
    }

    const keys = (parsed as AdditionalJwks).keys;
    const seen = new Set([this.config.activeKeyId]);
    for (const key of keys) {
      if (!key || typeof key !== "object" || key.kty !== "OKP" || key.crv !== "Ed25519" || typeof key.x !== "string" || typeof key.kid !== "string" || !key.kid || "d" in key || seen.has(key.kid) || (key.alg !== undefined && key.alg !== "EdDSA") || (key.use !== undefined && key.use !== "sig")) {
        throw new Error("Additional JWKS keys must be unique public Ed25519 signing keys.");
      }
      seen.add(key.kid);
    }
    return keys.map(({ kty, crv, x, kid }) => ({ kty, crv, x, kid, alg: "EdDSA", use: "sig" }));
  }
}
