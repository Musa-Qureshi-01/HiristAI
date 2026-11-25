import { describe, expect, it } from "vitest";
import { createClerkAuth } from "../src/index.js";

const config = {
  accountPortalOrigin: "https://accounts.example.com",
  returnUrl: "https://app.example.com/jobs?source=saved&view=list#recent",
};

describe("Clerk Account Portal", () => {
  it("opens each hosted flow with the complete app return URL", () => {
    const { signInUrl, signUpUrl } = createClerkAuth(config);
    for (const [href, path] of [
      [signInUrl, "/sign-in"],
      [signUpUrl, "/sign-up"],
    ] as const) {
      const url = new URL(href);
      expect(url.origin).toBe(config.accountPortalOrigin);
      expect(url.pathname).toBe(path);
      expect([...url.searchParams]).toEqual([
        ["redirect_url", config.returnUrl],
      ]);
    }
  });

  it("supports a development instance and localhost return", () => {
    const { signInUrl } = createClerkAuth({
      accountPortalOrigin: "https://example.accounts.dev/",
      returnUrl: "http://localhost:3000/",
    });
    expect(new URL(signInUrl).searchParams.get("redirect_url")).toBe(
      "http://localhost:3000/",
    );
  });

  it.each([
    "http://accounts.example.com",
    "https://accounts.example.com/user",
    "https://name@accounts.example.com",
  ])("rejects an invalid portal origin %s", (accountPortalOrigin) =>
    expect(() => createClerkAuth({ ...config, accountPortalOrigin })).toThrow(),
  );

  it.each([
    "/dashboard",
    "javascript:void(0)",
    "http://app.example.com",
    "https://name@app.example.com",
  ])("rejects an invalid application return URL %s", (returnUrl) =>
    expect(() => createClerkAuth({ ...config, returnUrl })).toThrow(),
  );
});
