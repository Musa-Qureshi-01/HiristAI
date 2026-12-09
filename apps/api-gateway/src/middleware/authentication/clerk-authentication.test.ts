import { generateKeyPairSync } from "node:crypto";
import express from "express";
import { createLocalJWKSet, jwtVerify } from "jose";
import request from "supertest";
import { describe, expect, it, vi } from "vitest";
import { InternalJwtSigner } from "../../auth/internal-jwt-signer.js";
import { createRequireClerkSessionMiddleware } from "./clerk-authentication.js";

const { getAuth } = vi.hoisted(() => ({ getAuth: vi.fn() }));
vi.mock("@clerk/express", () => ({ getAuth, clerkMiddleware: vi.fn() }));

describe("Job Search operator issuance", () => {
  const { privateKey } = generateKeyPairSync("ed25519");
  const signer = new InternalJwtSigner({
    issuer: "test-gateway",
    audience: "test-core",
    activeKeyId: "test-key",
    ed25519PrivateKeyBase64: Buffer.from(privateKey.export({ type: "pkcs8", format: "pem" })).toString("base64"),
    ttlSeconds: 300,
    clockToleranceSeconds: 0,
    additionalPublicJwks: '{"keys":[]}',
  });
  const uuid = "00000000-0000-0000-0000-000000000001";

  it.each([
    ["get", "job-sources", "/sources", "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", "/sources", "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", `/sources/${uuid}/discover`, "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", `/jobs/${uuid}/verify`, "user_trusted", "admin:jobs"],
    ["get", "job-ingestion", "/admin/companies", "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", "/admin/companies", "user_trusted", "admin:jobs"],
    ["put", "job-ingestion", `/admin/companies/${uuid}`, "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", `/admin/companies/${uuid}/verify`, "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", `/admin/companies/${uuid}/enable`, "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", `/admin/companies/${uuid}/pause`, "user_trusted", "admin:jobs"],
    ["post", "job-ingestion", `/admin/companies/${uuid}/verify`, "user_ordinary", "user:request"],
    ["get", "job-ingestion", "/jobs", "user_trusted", "user:request"],
    ["get", "job-ingestion", "/sources", "user_ordinary", "user:request"],
    ["get", "unrelated", "/sources", "user_trusted", "user:request"],
  ] as const)("scopes %s /%s%s for %s", async (method, alias, path, userId, scope) => {
    getAuth.mockReturnValue({ isAuthenticated: true, userId, sessionId: "sess_test" });
    const app = express();
    app.use("/api/v1/:serviceName", createRequireClerkSessionMiddleware(signer, {
      coreServiceNames: new Set(["job-sources", "job-ingestion", "unrelated"]),
      aiServiceNames: new Set(),
      jobSearchOperatorUserIds: new Set(["user_trusted"]),
    }), (_req, res) => res.json({ token: res.locals.internalAccessToken }));

    const result = await request(app)[method](`/api/v1/${alias}${path}`).set("x-role", "admin");
    expect(result.status).toBe(200);
    const { payload } = await jwtVerify(result.body.token, createLocalJWKSet(await signer.getJwks()), {
      issuer: "test-gateway",
      audience: "test-core",
    });
    expect(payload.scope).toEqual([scope]);
    expect(payload.sub).toBe(userId);
    expect(payload.sid).toBe("sess_test");
    expect(payload.exp! - payload.iat!).toBe(scope === "admin:jobs" ? 60 : 300);
  });
});
