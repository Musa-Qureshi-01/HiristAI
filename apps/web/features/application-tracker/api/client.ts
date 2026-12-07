function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const trackerListUrl = (params?: { stage?: string; q?: string }) => {
  const u = new URL(gatewayUrl("/api/v1/tracker/tracker/applications"));
  if (params?.stage) u.searchParams.set("stage", params.stage);
  if (params?.q) u.searchParams.set("q", params.q);
  return u.href;
};

export const trackerCreateUrl = () => gatewayUrl("/api/v1/tracker/tracker/applications");
export const trackerDetailUrl = (id: string) =>
  gatewayUrl(`/api/v1/tracker/tracker/applications/${id}`);
export const trackerTransitionUrl = (id: string) =>
  gatewayUrl(`/api/v1/tracker/tracker/applications/${id}/transition`);
export const trackerNotesUrl = (id: string) =>
  gatewayUrl(`/api/v1/tracker/tracker/applications/${id}/notes`);
