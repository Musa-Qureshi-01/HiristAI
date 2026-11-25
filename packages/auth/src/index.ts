export interface ClerkAuthConfig {
  /** Trusted HTTPS origin shown in Clerk Dashboard → Account Portal. */
  accountPortalOrigin: string;
  /** Fixed application URL to return to after either authentication flow. */
  returnUrl: string;
}

export function createClerkAuth({
  accountPortalOrigin,
  returnUrl,
}: ClerkAuthConfig) {
  const portal = new URL(accountPortalOrigin);
  if (portal.protocol !== "https:" || portal.href !== portal.origin + "/") {
    throw new TypeError("accountPortalOrigin must be an HTTPS origin.");
  }

  const destination = new URL(returnUrl);
  const localHttp =
    destination.protocol === "http:" &&
    ["localhost", "127.0.0.1", "[::1]"].includes(destination.hostname);
  if (
    (!localHttp && destination.protocol !== "https:") ||
    destination.username ||
    destination.password
  ) {
    throw new TypeError(
      "returnUrl must be an HTTPS or local development URL without credentials.",
    );
  }

  function portalLink(path: string): string {
    const url = new URL(path, portal);
    url.searchParams.set("redirect_url", destination.href);
    return url.href;
  }

  return {
    signInUrl: portalLink("/sign-in"),
    signUpUrl: portalLink("/sign-up"),
  } as const;
}
