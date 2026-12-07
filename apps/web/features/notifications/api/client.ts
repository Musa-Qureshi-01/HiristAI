function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const notificationsListUrl = (params?: {
  unread_only?: boolean;
  include_archived?: boolean;
  category?: string;
  q?: string;
}) => {
  const u = new URL(gatewayUrl("/api/v1/notifications/notifications"));
  if (params?.unread_only) u.searchParams.set("unread_only", "true");
  if (params?.include_archived) u.searchParams.set("include_archived", "true");
  if (params?.category) u.searchParams.set("category", params.category);
  if (params?.q) u.searchParams.set("q", params.q);
  return u.href;
};

export const notificationsUnreadCountUrl = () =>
  gatewayUrl("/api/v1/notifications/notifications/unread-count");
export const notificationsStreamUrl = () =>
  gatewayUrl("/api/v1/notifications/notifications/stream");
export const notificationReadUrl = (id: string) =>
  gatewayUrl(`/api/v1/notifications/notifications/${id}/read`);
export const notificationUnreadUrl = (id: string) =>
  gatewayUrl(`/api/v1/notifications/notifications/${id}/unread`);
export const notificationsReadAllUrl = () =>
  gatewayUrl("/api/v1/notifications/notifications/read-all");
export const notificationArchiveUrl = (id: string) =>
  gatewayUrl(`/api/v1/notifications/notifications/${id}/archive`);
export const notificationPreferencesUrl = () =>
  gatewayUrl("/api/v1/notifications/notifications/preferences");
