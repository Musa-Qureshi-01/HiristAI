function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const applicationsListUrl = () => gatewayUrl("/api/v1/applications/applications");
export const applicationDetailUrl = (id: string) =>
  gatewayUrl(`/api/v1/applications/applications/${id}`);
export const prepareApplicationUrl = (id: string) =>
  gatewayUrl(`/api/v1/applications/applications/${id}/prepare`);
export const patchAnswersUrl = (id: string) =>
  gatewayUrl(`/api/v1/applications/applications/${id}/answers`);
export const approveApplicationUrl = (id: string) =>
  gatewayUrl(`/api/v1/applications/applications/${id}/approve`);
export const submitApplicationUrl = (id: string) =>
  gatewayUrl(`/api/v1/applications/applications/${id}/submit`);
export const cancelApplicationUrl = (id: string) =>
  gatewayUrl(`/api/v1/applications/applications/${id}/cancel`);
export const answerBankUrl = () => gatewayUrl("/api/v1/applications/answer-bank");
export const applicationEventsUrl=(id:string)=>gatewayUrl(`/api/v1/applications/applications/${encodeURIComponent(id)}/events`);
