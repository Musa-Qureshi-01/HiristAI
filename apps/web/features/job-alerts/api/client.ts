function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const jobAlertsListUrl = () => gatewayUrl("/api/v1/job-alerts/job-alerts");
export const jobAlertDetailUrl = (id: string) => gatewayUrl(`/api/v1/job-alerts/job-alerts/${id}`);
export const jobAlertPreviewUrl = () => gatewayUrl("/api/v1/job-alerts/job-alerts/preview");
export const jobAlertPauseUrl = (id: string) => gatewayUrl(`/api/v1/job-alerts/job-alerts/${id}/pause`);
export const jobAlertResumeUrl = (id: string) => gatewayUrl(`/api/v1/job-alerts/job-alerts/${id}/resume`);
export const jobAlertMatchesUrl = (id: string) => gatewayUrl(`/api/v1/job-alerts/job-alerts/${id}/matches`);
