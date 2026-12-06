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

export const resumesListUrl = () => gatewayUrl("/api/v1/resumes/");
export const resumeTemplatesUrl = () => gatewayUrl("/api/v1/resumes/templates");
export const importMasterResumeUrl = () => gatewayUrl("/api/v1/resumes/import");
export const resumeDetailUrl = (id: string) => gatewayUrl(`/api/v1/resumes/${id}`);
export const resumeVersionsUrl = (id: string) => gatewayUrl(`/api/v1/resumes/${id}/versions`);
export const restoreVersionUrl = (id: string, verId: string) =>
  gatewayUrl(`/api/v1/resumes/${id}/versions/${verId}/restore`);
export const approveVersionUrl = (id: string, verId: string) =>
  gatewayUrl(`/api/v1/resumes/${id}/versions/${verId}/approve`);
export const tailorResumeUrl = (id: string, useAi = true) =>
  gatewayUrl(`/api/v1/resumes/${id}/tailor`, { use_ai: useAi ? "true" : "false" });
export const patchSuggestionUrl = (sugId: string) =>
  gatewayUrl(`/api/v1/resumes/suggestions/${sugId}`);
export const applyTailoringRunUrl = (runId: string, approve = false) =>
  gatewayUrl(`/api/v1/resumes/tailoring-runs/${runId}/apply`, {
    approve: approve ? "true" : "false",
  });
export const assessResumeUrl = (id: string) => gatewayUrl(`/api/v1/resumes/${id}/assess`);
export const exportResumeUrl = (id: string) => gatewayUrl(`/api/v1/resumes/${id}/export`);
export const downloadArtifactUrl = (artId: string) =>
  gatewayUrl(`/api/v1/resumes/artifacts/${artId}/download`);
export const coverLettersUrl = () => gatewayUrl("/api/v1/resumes/cover-letters");
export const coverLetterDetailUrl = (id: string) =>
  gatewayUrl(`/api/v1/resumes/cover-letters/${id}`);
export const exportCoverLetterUrl = (id: string) =>
  gatewayUrl(`/api/v1/resumes/cover-letters/${id}/export`);
export const recommendationsForTailorUrl = () =>
  gatewayUrl("/api/v1/matching/recommendations", { page_size: 10 });
