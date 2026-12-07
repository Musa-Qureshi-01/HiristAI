function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const calendarEventsUrl = (params?: { start?: string; end?: string; event_type?: string }) => {
  const u = new URL(gatewayUrl("/api/v1/calendar/calendar/events"));
  if (params?.start) u.searchParams.set("start", params.start);
  if (params?.end) u.searchParams.set("end", params.end);
  if (params?.event_type) u.searchParams.set("event_type", params.event_type);
  return u.href;
};

export const calendarEventDetailUrl = (id: string) =>
  gatewayUrl(`/api/v1/calendar/calendar/events/${id}`);
export const calendarEventCancelUrl = (id: string) =>
  gatewayUrl(`/api/v1/calendar/calendar/events/${id}/cancel`);
export const calendarEventSyncUrl = (id: string) =>
  gatewayUrl(`/api/v1/calendar/calendar/events/${id}/sync`);
export const calendarEventExportIcsUrl = (id: string) =>
  gatewayUrl(`/api/v1/calendar/calendar/events/${id}/export.ics`);
export const calendarConnectionsUrl = () => gatewayUrl("/api/v1/calendar/calendar/connections");
