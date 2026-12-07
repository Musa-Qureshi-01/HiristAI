function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const followupsListUrl = (bucket?: string) => {
  const u = new URL(gatewayUrl("/api/v1/followups/followups"));
  if (bucket) u.searchParams.set("bucket", bucket);
  return u.href;
};
export const followupDetailUrl = (id: string) => gatewayUrl(`/api/v1/followups/followups/${id}`);
export const followupDraftUrl = (id: string) => gatewayUrl(`/api/v1/followups/followups/${id}/draft`);
export const followupCopyUrl = (id: string) => gatewayUrl(`/api/v1/followups/followups/${id}/copy`);
export const followupSnoozeUrl = (id: string) => gatewayUrl(`/api/v1/followups/followups/${id}/snooze`);
export const followupDismissUrl = (id: string) => gatewayUrl(`/api/v1/followups/followups/${id}/dismiss`);
export const followupCompleteUrl = (id: string) => gatewayUrl(`/api/v1/followups/followups/${id}/complete`);
