import { z } from "zod";

const environmentSchema = z
  .object({
    PORT: z.coerce.number().int().positive().default(4000),
    NODE_ENV: z
      .enum(["development", "test", "staging", "production"])
      .default("development"),
    CORE_API_URL: z.string().url(),
    CORE_SERVICE_NAMES: z.string().min(1),
    JOB_SEARCH_OPERATOR_USER_IDS: z.string().default("").refine(
      (value) => [...parseNameList(value)].every((id) => /^user_[A-Za-z0-9]+$/.test(id)),
      "Expected comma-separated Clerk user IDs.",
    ),
    AI_SERVICE_NAMES: z.string().default(""),
    AI_SERVICE_URLS: z.string().default("{}"),
    CORE_API_TIMEOUT_MS: z.coerce.number().int().positive().default(30_000),
    AI_SERVICE_TIMEOUT_MS: z.coerce.number().int().positive().default(60_000),
    READINESS_TIMEOUT_MS: z.coerce.number().int().positive().default(5_000),
    RATE_LIMIT_PER_MINUTE: z.coerce.number().int().positive().default(50),
    CORS_ALLOWED_ORIGINS: z.string().optional(),
    READINESS_TOKEN: z.string().min(16),
    CLERK_SECRET_KEY: z.string().min(1),
    CLERK_PUBLISHABLE_KEY: z.string().min(1),
    CLERK_AUTHORIZED_PARTIES: z.string().min(1),
    CLERK_WEBHOOK_SIGNING_SECRET: z.string().min(1),
    INTERNAL_JWT_ISSUER: z.string().min(1).default("hiristai-api-gateway"),
    INTERNAL_JWT_AUDIENCE: z.string().min(1).default("hiristai-core-api"),
    INTERNAL_JWT_ACTIVE_KID: z.string().min(1),
    INTERNAL_JWT_ED25519_PRIVATE_KEY_BASE64: z.string().min(1),
    INTERNAL_JWT_TTL_SECONDS: z.coerce.number().int().min(60).max(900).default(300),
    INTERNAL_JWT_CLOCK_TOLERANCE_SECONDS: z.coerce.number().int().min(0).max(120).default(30),
    INTERNAL_JWT_ADDITIONAL_PUBLIC_JWKS: z.string().default('{"keys":[]}'),
    CORE_CLERK_WEBHOOK_PATH: z.string().startsWith("/").default("/internal/webhooks/clerk"),
  })
  .superRefine((value, context) => {
    if (
      value.NODE_ENV !== "development" &&
      value.NODE_ENV !== "test" &&
      !value.CORS_ALLOWED_ORIGINS?.split(",").some((origin) => origin.trim())
    ) {
      context.addIssue({
        code: "custom",
        path: ["CORS_ALLOWED_ORIGINS"],
        message: "CORS_ALLOWED_ORIGINS is required outside development.",
      });
    }
    if (!value.CLERK_AUTHORIZED_PARTIES.split(",").some((party) => party.trim())) {
      context.addIssue({ code: "custom", path: ["CLERK_AUTHORIZED_PARTIES"], message: "At least one authorized party is required." });
    }
  });

export type GatewayConfig = {
  port: number;
  nodeEnv: "development" | "test" | "staging" | "production";
  coreApiUrl: string;
  coreServiceNames: Set<string>;
  jobSearchOperatorUserIds?: ReadonlySet<string>;
  aiServiceNames: Set<string>;
  aiServiceUrls: Map<string, string>;
  coreApiTimeoutMs: number;
  aiServiceTimeoutMs: number;
  readinessTimeoutMs: number;
  rateLimitPerMinute: number;
  corsAllowedOrigins: string[];
  readinessToken: string;
  clerk: {
    secretKey: string;
    publishableKey: string;
    authorizedParties: string[];
    webhookSigningSecret: string;
  };
  internalJwt: {
    issuer: string;
    audience: string;
    activeKeyId: string;
    ed25519PrivateKeyBase64: string;
    ttlSeconds: number;
    clockToleranceSeconds: number;
    additionalPublicJwks: string;
  };
  coreClerkWebhookPath: string;
};

function parseNameList(value: string): Set<string> {
  return new Set(
    value
      .split(",")
      .map((name) => name.trim())
      .filter(Boolean),
  );
}

function parseAiServiceUrls(value: string): Map<string, string> {
  let parsed: unknown;

  try {
    parsed = JSON.parse(value);
  } catch {
    throw new Error("AI_SERVICE_URLS must be valid JSON.");
  }

  const result = z.record(z.string(), z.string().url()).safeParse(parsed);

  if (!result.success) {
    throw new Error("AI_SERVICE_URLS must map service names to valid URLs.");
  }

  return new Map(Object.entries(result.data));
}

function parseCsv(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function loadGatewayConfig(
  environment: NodeJS.ProcessEnv = process.env,
): GatewayConfig {
  const parsed = environmentSchema.safeParse(environment);

  if (!parsed.success) {
    throw new Error(`Gateway configuration is invalid: ${parsed.error.message}`);
  }

  return {
    port: parsed.data.PORT,
    nodeEnv: parsed.data.NODE_ENV,
    coreApiUrl: parsed.data.CORE_API_URL,
    coreServiceNames: parseNameList(parsed.data.CORE_SERVICE_NAMES),
    jobSearchOperatorUserIds: parseNameList(parsed.data.JOB_SEARCH_OPERATOR_USER_IDS),
    aiServiceNames: parseNameList(parsed.data.AI_SERVICE_NAMES),
    aiServiceUrls: parseAiServiceUrls(parsed.data.AI_SERVICE_URLS),
    coreApiTimeoutMs: parsed.data.CORE_API_TIMEOUT_MS,
    aiServiceTimeoutMs: parsed.data.AI_SERVICE_TIMEOUT_MS,
    readinessTimeoutMs: parsed.data.READINESS_TIMEOUT_MS,
    rateLimitPerMinute: parsed.data.RATE_LIMIT_PER_MINUTE,
    corsAllowedOrigins: parsed.data.CORS_ALLOWED_ORIGINS
      ? parseCsv(parsed.data.CORS_ALLOWED_ORIGINS)
      : [],
    readinessToken: parsed.data.READINESS_TOKEN,
    clerk: {
      secretKey: parsed.data.CLERK_SECRET_KEY,
      publishableKey: parsed.data.CLERK_PUBLISHABLE_KEY,
      authorizedParties: parseCsv(parsed.data.CLERK_AUTHORIZED_PARTIES),
      webhookSigningSecret: parsed.data.CLERK_WEBHOOK_SIGNING_SECRET,
    },
    internalJwt: {
      issuer: parsed.data.INTERNAL_JWT_ISSUER,
      audience: parsed.data.INTERNAL_JWT_AUDIENCE,
      activeKeyId: parsed.data.INTERNAL_JWT_ACTIVE_KID,
      ed25519PrivateKeyBase64:
        parsed.data.INTERNAL_JWT_ED25519_PRIVATE_KEY_BASE64,
      ttlSeconds: parsed.data.INTERNAL_JWT_TTL_SECONDS,
      clockToleranceSeconds: parsed.data.INTERNAL_JWT_CLOCK_TOLERANCE_SECONDS,
      additionalPublicJwks: parsed.data.INTERNAL_JWT_ADDITIONAL_PUBLIC_JWKS,
    },
    coreClerkWebhookPath: parsed.data.CORE_CLERK_WEBHOOK_PATH,
  };
}
