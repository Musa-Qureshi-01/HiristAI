import { describe, expect, it } from "vitest";
import { shouldForwardRequestHeader } from "./header-policy.js";

describe("request header policy", () => {
  it("forwards approved standard and safe custom headers", () => {
    expect(shouldForwardRequestHeader("authorization")).toBe(false);
    expect(shouldForwardRequestHeader("x-client-version")).toBe(true);
  });

  it("blocks forwarding and readiness headers", () => {
    expect(shouldForwardRequestHeader("host")).toBe(false);
    expect(shouldForwardRequestHeader("content-length")).toBe(false);
    expect(shouldForwardRequestHeader("x-forwarded-for")).toBe(false);
    expect(shouldForwardRequestHeader("x-readiness-token")).toBe(false);
    expect(shouldForwardRequestHeader("x-internal-user-id")).toBe(false);
  });
});
