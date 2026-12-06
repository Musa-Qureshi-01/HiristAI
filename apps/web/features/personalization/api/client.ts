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
