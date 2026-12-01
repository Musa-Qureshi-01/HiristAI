import { generateKeyPairSync } from "node:crypto";
import { createLocalJWKSet, jwtVerify } from "jose";
import { expect, it } from "vitest";
import { InternalJwtSigner } from "./internal-jwt-signer.js";

it("publishes only the public Ed25519 key that verifies a user's gateway token", async () => {
  const { privateKey } = generateKeyPairSync("ed25519");
  const signer = new InternalJwtSigner({
    issuer: "gateway",
    audience: "core",
    activeKeyId: "test",
    ttlSeconds: 60,
    clockToleranceSeconds: 0,
    additionalPublicJwks: '{"keys":[]}',
    ed25519PrivateKeyBase64: Buffer.from(
      privateKey.export({ type: "pkcs8", format: "pem" }),
    ).toString("base64"),
  });
  const jwks = await signer.getJwks();
  expect(jwks.keys[0]).not.toHaveProperty("d");
  const token = await signer.signUserToken({
    clerkUserId: "user_test",
    clerkSessionId: "sess_test",
  });
  const { payload } = await jwtVerify(token, createLocalJWKSet(jwks), {
    issuer: "gateway",
    audience: "core",
    algorithms: ["EdDSA"],
  });
  expect(payload).toMatchObject({
    sub: "user_test",
    sid: "sess_test",
    scope: ["user:request"],
  });
});

it("refuses a rotation JWKS containing private key material", async () => {
  const { privateKey } = generateKeyPairSync("ed25519");
  const privateJwk = privateKey.export({ format: "jwk" });
  const signer = new InternalJwtSigner({
    issuer: "gateway",
    audience: "core",
    activeKeyId: "active",
    ttlSeconds: 60,
    clockToleranceSeconds: 0,
    additionalPublicJwks: JSON.stringify({
      keys: [{ ...privateJwk, kid: "previous" }],
    }),
    ed25519PrivateKeyBase64: Buffer.from(
      privateKey.export({ type: "pkcs8", format: "pem" }),
    ).toString("base64"),
  });
  await expect(signer.initialize()).rejects.toThrow("public Ed25519");
});
