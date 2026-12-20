import { requireOk } from "../../../lib/request-error";
import type { CandidateContext, RecommendationFeed } from "../types";

function gatewayUrl(path: string, params?: Record<string, string | number | undefined>) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  const url = new URL(path, base);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== "") url.searchParams.set(k, String(v));
    }
  }
  return url.href;
}

export function recommendationsUrl(params?: Record<string, string | number | undefined>) {
  return gatewayUrl("/api/v1/matching/recommendations", params);
}

export function refreshMatchingUrl(useAi = false) {
  return gatewayUrl("/api/v1/matching/refresh", { use_ai: useAi ? "true" : "false" });
}

export function matchDetailUrl(jobId: string) {
  return gatewayUrl(`/api/v1/matching/recommendations/${jobId}`);
}

export function evaluateMatchUrl(jobId: string) {
  return gatewayUrl(`/api/v1/matching/recommendations/${jobId}/evaluate`);
}

export function feedbackUrl() {
  return gatewayUrl("/api/v1/matching/feedback");
}

export function candidateContextUrl() {
  return gatewayUrl("/api/v1/candidate/context");
}

export function candidateEvidenceUrl(evidenceId: string) {
  return gatewayUrl(`/api/v1/candidate/evidence/${evidenceId}`);
}

export async function loadPersonalization(
  token: string | null,
  params: Parameters<typeof recommendationsUrl>[0],
): Promise<{ feed: RecommendationFeed; context: CandidateContext }> {
  const options: RequestInit = { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" };
  const [feedRes, ctxRes] = await Promise.all([
    fetch(recommendationsUrl(params), options),
    fetch(candidateContextUrl(), options),
  ]);
  requireOk(feedRes, "Could not load personalized recommendations.");
  requireOk(ctxRes, "Could not load candidate context.");
  const [feed, context] = await Promise.all([feedRes.json(), ctxRes.json()]);
  return { feed, context };
}

export async function mutateAndReload(
  url: string, options: RequestInit, message: string, reload: () => Promise<void>,
): Promise<void> {
  requireOk(await fetch(url, options), message);
  await reload();
}
