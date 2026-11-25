# Clerk login and signup

`@hiristai/auth` creates the two links that start HiristAI's hosted Clerk flows. Clerk presents the methods enabled for the instance, handles verification, and redirects the browser to the configured return URL.

In the existing Clerk application `app_3MVmWVvx42ZSCMKOx1WOkVLhX4b`, open **Account Portal → Overview**. Copy the origin from the sign-in URL for the environment you are using. Set the return URL to a page owned by the consuming application and permitted by Clerk. Both values come from trusted application configuration. The package needs only these public URLs.

```ts
import { createClerkAuth } from "@hiristai/auth";

const { signInUrl, signUpUrl } = createClerkAuth({
  accountPortalOrigin: "https://accounts.example.com",
  returnUrl: "https://app.example.com/",
});
```

Replace the example URLs with the instance and app URLs. Use either returned string as a link target or an HTTP redirect destination. When the frontend is connected, use its Clerk SDK to read the active session. Reaching the return URL alone is insufficient proof of authentication.

Run `npm run build --workspace @hiristai/auth` before importing the compiled package. Run its checks with `npm test --workspace @hiristai/auth` and `npm run check-types --workspace @hiristai/auth`.

[Clerk Account Portal setup](https://clerk.com/docs/guides/account-portal/getting-started) · [Direct links and allowed return URLs](https://clerk.com/docs/guides/account-portal/direct-links)
