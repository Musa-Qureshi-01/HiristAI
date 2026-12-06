function gatewayUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:4000";
  return new URL(path, base).href;
}

export const integrationsOverviewUrl = () => gatewayUrl("/api/v1/integrations/integrations");
export const integrationConnectUrl = (provider: string) =>
  gatewayUrl(`/api/v1/integrations/integrations/${provider}/connect`);
export const integrationSyncUrl = (connectionId: string) =>
  gatewayUrl(`/api/v1/integrations/integrations/${connectionId}/sync`);
export const integrationDisconnectUrl = (connectionId: string) =>
  gatewayUrl(`/api/v1/integrations/integrations/${connectionId}`);

