import { describe, expect, it } from "vitest";
import { loadGatewayConfig } from "./gateway-config.js";

const requiredEnvironment = {
  NODE_ENV: "test",
  CORE_API_URL: "http://localhost:4001",
  CORE_SERVICE_NAMES: "candidate,resumes",
  READINESS_TOKEN: "test-readiness-token",
  CORS_ALLOWED_ORIGINS: "http://localhost:3000",
  CLERK_SECRET_KEY: "sk_test_placeholder",
  CLERK_PUBLISHABLE_KEY: "pk_test_placeholder",
  CLERK_AUTHORIZED_PARTIES: "http://localhost:3000",
  CLERK_WEBHOOK_SIGNING_SECRET: "whsec_placeholder",
  INTERNAL_JWT_ACTIVE_KID: "test-key",
  INTERNAL_JWT_ED25519_PRIVATE_KEY_BASE64: "test-placeholder",
};

describe("loadGatewayConfig", () => {
  it("parses configurable core and AI services", () => {
    const config = loadGatewayConfig({
      ...requiredEnvironment,
      AI_SERVICE_NAMES: "resume-ai",
      AI_SERVICE_URLS: '{"resume-ai":"http://localhost:4010"}',
    });

    expect(config.coreServiceNames).toEqual(new Set(["candidate", "resumes"]));
    expect(config.aiServiceNames).toEqual(new Set(["resume-ai"]));
    expect(config.aiServiceUrls.get("resume-ai")).toBe("http://localhost:4010");
  });

  it("rejects production configuration without an explicit CORS allowlist", () => {
    expect(() =>
      loadGatewayConfig({
        ...requiredEnvironment,
        NODE_ENV: "production",
        CORS_ALLOWED_ORIGINS: "",
      }),
    ).toThrow("CORS_ALLOWED_ORIGINS");
  });

  it("rejects malformed AI service configuration", () => {
    expect(() =>
      loadGatewayConfig({
        ...requiredEnvironment,
        AI_SERVICE_URLS: "not-json",
      }),
    ).toThrow("AI_SERVICE_URLS");
  });
});
