function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const emailMessagesUrl = (params?: { category?: string; q?: string }) => {
  const u = new URL(gatewayUrl("/api/v1/email-intelligence/email-intelligence/messages"));
  if (params?.category) u.searchParams.set("category", params.category);
  if (params?.q) u.searchParams.set("q", params.q);
  return u.href;
};

export const emailMessageDetailUrl = (id: string) =>
  gatewayUrl(`/api/v1/email-intelligence/email-intelligence/messages/${id}`);

