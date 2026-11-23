import { z } from "zod";

const environmentSchema = z
  .object({
    PORT: z.coerce.number().int().positive().default(4000),
    NODE_ENV: z
      .enum(["development", "test", "staging", "production"])
      .default("development"),
    CORE_API_URL: z.string().url(),
    CORE_SERVICE_NAMES: z.string().min(1),
    AI_SERVICE_NAMES: z.string().default(""),
    AI_SERVICE_URLS: z.string().default("{}"),
    CORE_API_TIMEOUT_MS: z.coerce.number().int().positive().default(30_000),
    AI_SERVICE_TIMEOUT_MS: z.coerce.number().int().positive().default(60_000),
    READINESS_TIMEOUT_MS: z.coerce.number().int().positive().default(5_000),
    RATE_LIMIT_PER_MINUTE: z.coerce.number().int().positive().default(50),
    CORS_ALLOWED_ORIGINS: z.string().optional(),
    READINESS_TOKEN: z.string().min(16),
  })
  .superRefine((value, context) => {
    if (
      value.NODE_ENV !== "development" &&
      !value.CORS_ALLOWED_ORIGINS?.trim()
    ) {
      context.addIssue({
        code: "custom",
        path: ["CORS_ALLOWED_ORIGINS"],
        message: "CORS_ALLOWED_ORIGINS is required outside development.",
      });
    }
  });

export type GatewayConfig = {
  port: number;
  nodeEnv: "development" | "test" | "staging" | "production";
  coreApiUrl: string;
  coreServiceNames: Set<string>;
  aiServiceNames: Set<string>;
  aiServiceUrls: Map<string, string>;
  coreApiTimeoutMs: number;
  aiServiceTimeoutMs: number;
  readinessTimeoutMs: number;
  rateLimitPerMinute: number;
  corsAllowedOrigins: string[];
  readinessToken: string;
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
    aiServiceNames: parseNameList(parsed.data.AI_SERVICE_NAMES),
    aiServiceUrls: parseAiServiceUrls(parsed.data.AI_SERVICE_URLS),
    coreApiTimeoutMs: parsed.data.CORE_API_TIMEOUT_MS,
    aiServiceTimeoutMs: parsed.data.AI_SERVICE_TIMEOUT_MS,
    readinessTimeoutMs: parsed.data.READINESS_TIMEOUT_MS,
    rateLimitPerMinute: parsed.data.RATE_LIMIT_PER_MINUTE,
    corsAllowedOrigins:
      parsed.data.CORS_ALLOWED_ORIGINS?.split(",")
        .map((origin) => origin.trim())
        .filter(Boolean) ?? [],
    readinessToken: parsed.data.READINESS_TOKEN,
  };
}
