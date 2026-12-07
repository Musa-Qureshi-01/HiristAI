function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const interviewsListUrl = () => gatewayUrl("/api/v1/interviews/interviews");
export const interviewPatchUrl = (id: string) =>
  gatewayUrl(`/api/v1/interviews/interviews/${id}`);
export const assessmentsListUrl = () => gatewayUrl("/api/v1/interviews/interviews/assessments");
export const assessmentPatchUrl = (id: string) =>
  gatewayUrl(`/api/v1/interviews/interviews/assessments/${id}`);
