function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const responsesListUrl = (needsReview?: boolean,category?:string) => {
  const u = new URL(gatewayUrl("/api/v1/responses/responses"));
  if(category)u.searchParams.set("category",category);if (needsReview !== undefined) u.searchParams.set("needs_review", String(needsReview));
  return u.href;
};

export const correctResponseUrl = (id: string) =>
  gatewayUrl(`/api/v1/responses/responses/${id}/correct`);
export const linkResponseUrl = (id: string) =>
  gatewayUrl(`/api/v1/responses/responses/${id}/link`);
export const unlinkResponseUrl = (id: string) =>
  gatewayUrl(`/api/v1/responses/responses/${id}/unlink`);

