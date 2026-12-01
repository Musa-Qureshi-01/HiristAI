import { createServer, type Server } from "node:http";
import { createHmac, generateKeyPairSync, randomBytes } from "node:crypto";
import { createLocalJWKSet, jwtVerify, SignJWT } from "jose";
import express from "express";
import type { RequestHandler } from "express";
import request from "supertest";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { createGatewayApp } from "./app.js";
import type { GatewayConfig } from "./config/gateway-config.js";

type RunningServer = {
  server: Server;
  url: string;
};

async function start(application: express.Express): Promise<RunningServer> {
  const server = createServer(application);

  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();

  if (!address || typeof address === "string") {
    throw new Error("Could not determine test server address.");
  }

  return { server, url: `http://127.0.0.1:${address.port}` };
}

async function stop(server: Server): Promise<void> {
  await new Promise<void>((resolve, reject) =>
    server.close((error) => (error ? reject(error) : resolve())),
  );
}

function gatewayConfig(coreApiUrl: string, overrides: Partial<GatewayConfig> = {}): GatewayConfig {
  return {
    port: 0,
    nodeEnv: "test",
    coreApiUrl,
    coreServiceNames: new Set(["candidate"]),
    aiServiceNames: new Set(["resume-ai"]),
    aiServiceUrls: new Map(),
    coreApiTimeoutMs: 30_000,
    aiServiceTimeoutMs: 60_000,
    readinessTimeoutMs: 5_000,
    rateLimitPerMinute: 50,
    corsAllowedOrigins: [],
    readinessToken: "test-readiness-token",
    clerk: {
      secretKey: "sk_test_placeholder",
      publishableKey: "pk_test_placeholder",
      authorizedParties: ["http://localhost:3000"],
      webhookSigningSecret: "whsec_placeholder",
    },
    internalJwt: {
      issuer: "hiristai-api-gateway",
      audience: "hiristai-core-api",
      activeKeyId: "test-key",
      ed25519PrivateKeyBase64: "test-placeholder",
      ttlSeconds: 300,
      clockToleranceSeconds: 30,
      additionalPublicJwks: '{"keys":[]}',
    },
    coreClerkWebhookPath: "/internal/webhooks/clerk",
    ...overrides,
  };
}

const bypassAuthentication: RequestHandler = (_request, response, next) => {
  response.locals.internalAccessToken = "internal-test-token";
  next();
};

const bypassClerkSession: RequestHandler = (_request, _response, next) => {
  next();
};

function createTestGateway(config: GatewayConfig) {
  return createGatewayApp(config, {
    clerkSessionMiddleware: bypassClerkSession,
    authenticationMiddleware: bypassAuthentication,
  });
}

describe("HiristAI API Gateway", () => {
  let core: RunningServer;

  beforeAll(async () => {
    const coreApplication = express();
    coreApplication.use(express.json());
    coreApplication.get("/health", (_request, response) => {
      response.status(200).json({ status: "ok" });
    });
    coreApplication.use((request, response) => {
      response.json({
        path: request.path,
        query: request.query,
        body: request.body,
        authorization: request.header("authorization"),
        requestId: request.header("x-request-id"),
        customHeader: request.header("x-client-version"),
        readinessToken: request.header("x-readiness-token"),
      });
    });
    core = await start(coreApplication);
  });

  afterAll(async () => {
    await stop(core.server);
  });

  it("reports gateway liveness and protected core readiness", async () => {
    const app = createTestGateway(gatewayConfig(core.url));

    await request(app).get("/health").expect(200, { status: "ok" });
    await request(app)
      .get("/ready")
      .expect(401)
      .expect((response) => {
        expect(response.body.error.code).toBe("READINESS_UNAUTHORIZED");
      });
    await request(app)
      .get("/ready")
      .set("X-Readiness-Token", "test-readiness-token")
      .expect(200, { status: "ready" });
  });

  it("rewrites the public prefix and preserves query, body, and allowed headers", async () => {
    const app = createTestGateway(gatewayConfig(core.url));

    await request(app)
      .post("/api/v1/candidate/profile?view=summary")
      .set("Authorization", "Bearer test-token")
      .set("X-Client-Version", "1.0.0")
      .set("X-Readiness-Token", "must-not-forward")
      .send({ name: "Asha" })
      .expect(200)
      .expect((response) => {
        expect(response.body).toMatchObject({
          path: "/profile",
          query: { view: "summary" },
          body: { name: "Asha" },
          authorization: "Bearer internal-test-token",
          customHeader: "1.0.0",
        });
        expect(response.body.requestId).toBeTruthy();
        expect(response.body.readinessToken).toBeUndefined();
      });
  });

  it("forwards the browser's résumé bytes and upload headers to Core", async () => {
    const receiver = express();
    const file = Buffer.alloc(256 * 1024, 0x80);
    const filename = encodeURIComponent("My résumé.pdf");
    const uploadId = "6b7df422-37fb-4d2d-ba41-aa06db3e1788";
    receiver.post("/profile/resume", express.raw({ type: "application/pdf", limit: "5mb" }), (req, res) => {
      res.json({
        intact: Buffer.isBuffer(req.body) && req.body.equals(file),
        uploadId: req.header("x-upload-id"),
        filename: req.header("x-file-name"),
        previous: req.header("x-previous-resume"),
      });
    });
    const upstream = await start(receiver);
    try {
      const gateway = createTestGateway(gatewayConfig(upstream.url, {coreServiceNames: new Set(["users"])}));
      const route = "/api/v1/users/profile/resume";
      const preflight = await request(gateway).options(route)
        .set("Origin", "http://localhost:3000")
        .set("Access-Control-Request-Method", "POST")
        .set("Access-Control-Request-Headers", "authorization,content-type,x-upload-id,x-file-name,x-previous-resume")
        .expect(204);
      const allowed = preflight.headers["access-control-allow-headers"].toLowerCase().split(/,\s*/);
      expect(allowed).toEqual(expect.arrayContaining(["authorization","content-type","x-upload-id","x-file-name","x-previous-resume"]));
      await request(gateway).post(route).type("application/pdf")
        .set("X-Upload-Id", uploadId).set("X-File-Name", filename).set("X-Previous-Resume", "previous")
        .send(file).expect(200, {intact: true, uploadId, filename, previous: "previous"});
    } finally {
      await stop(upstream.server);
    }
  });

  it("returns a stable error for unknown services and unavailable AI services", async () => {
    const app = createTestGateway(gatewayConfig(core.url));

    await request(app)
      .get("/api/v1/unknown/anything")
      .expect(404)
      .expect((response) => {
        expect(response.body.error.code).toBe("ROUTE_NOT_FOUND");
      });
    await request(app)
      .get("/api/v1/resume-ai/tailor")
      .expect(503)
      .expect((response) => {
        expect(response.body.error.code).toBe("AI_SERVICE_UNAVAILABLE");
      });
  });

  it("hides unreachable core upstream details behind a stable error", async () => {
    const app = createTestGateway(gatewayConfig("http://127.0.0.1:1"));

    await request(app)
      .get("/api/v1/candidate/profile")
      .expect(502)
      .expect((response) => {
        expect(response.body.error.code).toBe("UPSTREAM_UNAVAILABLE");
        expect(response.text).not.toContain("127.0.0.1:1");
      });
  });

  it("proxies configured AI services and rejects unsupported methods", async () => {
    const aiApplication = express();
    aiApplication.use((request, response) => {
      response.json({ path: request.path });
    });
    const ai = await start(aiApplication);
    const app = createTestGateway(
      gatewayConfig(core.url, {
        aiServiceUrls: new Map([["resume-ai", ai.url]]),
      }),
    );

    await request(app)
      .post("/api/v1/resume-ai/tailor")
      .expect(200, { path: "/tailor" });
    await request(app)
      .trace("/api/v1/candidate/profile")
      .expect(405)
      .expect("Allow", "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS");

    await stop(ai.server);
  });

  it("applies the configured rate limit without limiting health checks", async () => {
    const app = createTestGateway(
      gatewayConfig(core.url, { rateLimitPerMinute: 1 }),
    );

    await request(app).get("/health").expect(200);
    await request(app).get("/health").expect(200);
    await request(app).get("/api/v1/candidate/profile").expect(200);
    await request(app)
      .get("/api/v1/candidate/profile")
      .expect(429)
      .expect((response) => {
        expect(response.body.error.code).toBe("RATE_LIMITED");
      });
  });

  it("serves internal JWKS public keys without authentication", async () => {
    const mockSigner = {
      getJwks: async () => ({ keys: [{ kid: "test-kid", kty: "OKP", crv: "Ed25519" }] }),
    } as any;
    const app = createGatewayApp(gatewayConfig(core.url), {
      clerkSessionMiddleware: bypassClerkSession,
      authenticationMiddleware: bypassAuthentication,
      internalJwtSigner: mockSigner,
    });

    const response = await request(app)
      .get("/.well-known/hiristai-internal-jwks.json")
      .expect(200);

    expect(response.headers["cache-control"]).toBe("public, max-age=300");
    expect(response.body.keys).toHaveLength(1);
    expect(response.body.keys[0].kid).toBe("test-kid");
  });

  it("rejects invalid Clerk webhook requests with 400 Bad Request", async () => {
    const app = createTestGateway(gatewayConfig(core.url));

    const response = await request(app)
      .post("/webhooks/clerk")
      .set("Content-Type", "application/json")
      .send({ type: "user.created" })
      .expect(400);

    expect(response.body.error.code).toBe("WEBHOOK_SIGNATURE_INVALID");
  });

  it("authenticates a signed session using the Clerk SDK and forwards a verifiable user identity", async () => {
    const clerkKeys = generateKeyPairSync("rsa", { modulusLength: 2048 });
    const config = gatewayConfig(core.url);
    const host = "profile-fixture.clerk.accounts.dev";
    config.clerk.publishableKey = "pk_test_" + Buffer.from(host + "$").toString("base64");
    config.internalJwt.ed25519PrivateKeyBase64 = Buffer.from(generateKeyPairSync("ed25519").privateKey.export({format: "pem", type: "pkcs8"})).toString("base64");
    vi.stubEnv("CLERK_JWT_KEY", clerkKeys.publicKey.export({format: "pem", type: "spki"}).toString());
    try {
      const app = createGatewayApp(config);
      // Clerk's current SDK distinguishes session tokens from template tokens by header category.
      const session = (azp: string) => new SignJWT({ sid: "sess_fixture", azp, v: 2, sts: "active" })
        .setProtectedHeader({alg: "RS256", kid: "fixture", typ: "JWT", cat: "cl_B7d4PD111AAA"}).setIssuer("https://" + host)
        .setIssuedAt().setExpirationTime("1m").setSubject("user_fixture");
      const result = await request(app).get("/api/v1/candidate/profile")
        .auth(await session("http://localhost:3000").sign(clerkKeys.privateKey), {type: "bearer"}).expect(200);
      const keys = await request(app).get("/.well-known/hiristai-internal-jwks.json").expect(200);
      const verified = await jwtVerify(result.body.authorization.slice(7), createLocalJWKSet(keys.body), {
        issuer: config.internalJwt.issuer, audience: config.internalJwt.audience, algorithms: ["EdDSA"],
      });
      expect(verified.payload).toMatchObject({sub: "user_fixture", sid: "sess_fixture", scope: ["user:request"]});
      await request(app).get("/api/v1/candidate/profile")
        .auth(await session("https://other.example").sign(clerkKeys.privateKey), {type: "bearer"}).expect(401);
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it("accepts a correctly signed Clerk delivery and detects a changed payload", async () => {
    const config = gatewayConfig(core.url);
    const secret = randomBytes(32);
    config.clerk.webhookSigningSecret = "whsec_" + secret.toString("base64");
    config.internalJwt.ed25519PrivateKeyBase64 = Buffer.from(generateKeyPairSync("ed25519").privateKey.export({format: "pem", type: "pkcs8"})).toString("base64");
    const app = createTestGateway(config);
    const raw = JSON.stringify({type: "user.created", data: {id: "user_fixture"}}, null, 2);
    const id = "msg_fixture";
    const timestamp = Math.floor(Date.now() / 1000).toString();
    const signature = createHmac("sha256", secret).update([id, timestamp, raw].join(".")).digest("base64");
    const headers = {"svix-id": id, "svix-timestamp": timestamp, "svix-signature": "v1," + signature};
    await request(app).post("/webhooks/clerk").set(headers).type("json").send(raw).expect(200);
    await request(app).post("/webhooks/clerk").set(headers).type("json").send(raw + " ").expect(400);
  });

  it("rejects unauthenticated API requests with 401 AUTHENTICATION_REQUIRED", async () => {
    const unauthenticatedClerkSession: RequestHandler = (req, _res, next) => {
      const authFn = () => ({ isAuthenticated: false, userId: null, sessionId: null });
      (authFn as any)[Symbol.for("@clerk/express.auth")] = true;
      (req as any).auth = authFn;
      next();
    };

    const app = createGatewayApp(gatewayConfig(core.url), {
      clerkSessionMiddleware: unauthenticatedClerkSession,
    });

    const response = await request(app)
      .get("/api/v1/candidate/profile")
      .expect(401);

    expect(response.body.error.code).toBe("AUTHENTICATION_REQUIRED");
  });
});
