import { afterEach, describe, expect, it, vi } from "vitest";
import { loadJobs } from "./jobs";
import { requestErrorMessage } from "./request-error";
import {
  candidateEvidenceUrl,
  feedbackUrl,
  loadPersonalization,
  mutateAndReload,
  refreshMatchingUrl,
} from "../features/personalization/api/client";

const emptyJobs = { items: [], total: 0, page: 1, page_size: 20 };
const emptyFeed = { ...emptyJobs, context_version: 1, stale_count: 0 };
const context = { profile_id: "fixture", context_version: 1, content_hash: "fixture", evidence: [], resume_parse_status: null };
const job = { id: "fixture", title: "Backend Engineer", metadata_only: true, company_name: "Acme", location_raw: null, apply_url: "https://example.com/jobs/1" };

afterEach(() => vi.unstubAllGlobals());

describe("job loads", () => {
  it("preserves successful jobs and successful empty results", async () => {
    const results = { ...emptyJobs, items: [job], total: 1 };
    const fetchMock = vi.fn().mockResolvedValueOnce(Response.json(results)).mockResolvedValueOnce(Response.json(emptyJobs));
    vi.stubGlobal("fetch", fetchMock);
    await expect(loadJobs("fixture-token", { page: 2, source: "jobspy" })).resolves.toEqual(results);
    expect(fetchMock.mock.calls[0]?.[0]).toContain("source=jobspy");
    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ cache: "no-store", headers: { Authorization: "Bearer fixture-token" } });
    await expect(loadJobs("fixture-token")).resolves.toEqual(emptyJobs);
  });

  it.each([401, 403, 422, 429, 503])("rejects HTTP %i rather than returning empty data", async (status) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("private response body", { status })));
    await expect(loadJobs("fixture-token")).rejects.toThrow("Could not load jobs");
  });

  it("does not expose network errors or arbitrary request IDs", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValueOnce(new Error("secret URL")).mockResolvedValueOnce(new Response("private body", { status: 503, headers: { "x-request-id": "private-token" } })));
    for (let i = 0; i < 2; i++) {
      const message = await loadJobs("fixture-token").catch((error: unknown) => requestErrorMessage(error, "Could not load jobs"));
      expect(message).toContain("Could not load jobs");
      expect(message).not.toMatch(/secret|private/);
    }
  });
});

describe("personalization", () => {
  it("loads recommendations and context including a successful empty feed", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(emptyFeed)).mockResolvedValueOnce(Response.json(context)));
    await expect(loadPersonalization("fixture-token", {})).resolves.toEqual({ feed: emptyFeed, context });
  });

  it.each(["feed", "context"])("reports failed %s load instead of presenting an empty feed", async (part) => {
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce(part === "feed" ? new Response(null, { status: 503 }) : Response.json(emptyFeed))
      .mockResolvedValueOnce(part === "context" ? new Response(null, { status: 403 }) : Response.json(context)));
    await expect(loadPersonalization("fixture-token", {})).rejects.toThrow("Could not load");
  });

  it.each([
    { url: feedbackUrl(), method: "POST" },
    { url: candidateEvidenceUrl("fixture"), method: "PATCH" },
    { url: refreshMatchingUrl(), method: "POST" },
  ])("reloads $url only after a successful mutation", async ({ url, method }) => {
    const reload = vi.fn(async () => {});
    const id = "12345678-1234-1234-1234-123456789abc";
    const fetchMock = vi.fn().mockResolvedValueOnce(new Response("secret payload", { status: 422, headers: { "x-request-id": id } }))
      .mockRejectedValueOnce(new Error("secret network details"))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const message = "Could not update recommendations.";
    const failure = await mutateAndReload(url, { method }, message, reload).catch((error: unknown) => requestErrorMessage(error, message));
    expect(failure).toBe(`${message} Reference: ${id}.`);
    expect(reload).not.toHaveBeenCalled();
    const networkFailure = await mutateAndReload(url, { method }, message, reload).catch((error: unknown) => requestErrorMessage(error, message));
    expect(networkFailure).toBe(message);
    expect(reload).not.toHaveBeenCalled();
    await mutateAndReload(url, { method }, message, reload);
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
