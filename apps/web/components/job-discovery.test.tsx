import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import JobsPage from "../app/(candidate)/jobs/page";

vi.mock("@clerk/nextjs/server", () => ({
  auth: async () => ({ userId: "fixture-user", getToken: async () => "fixture-token" }),
}));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ getToken: async () => "fixture-token" }),
  SignOutButton: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), redirect: vi.fn() }));

afterEach(() => vi.unstubAllGlobals());

const empty = { items: [], total: 0, page: 1, page_size: 20 };

it("renders an empty state only for a successful empty response", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(empty)));
  const markup = renderToStaticMarkup(await JobsPage({ params: Promise.resolve({}), searchParams: Promise.resolve({}) }));
  expect(markup).toContain("No matching jobs found");
  expect(markup).not.toContain("Retry jobs");
});

it("renders successful job results", async () => {
  const job = { metadata_only: true, id: "fixture", title: "Backend Engineer", company_name: "Acme", location_raw: null, apply_url: "https://example.com/jobs/1" };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ ...empty, items: [job], total: 1 })));
  const markup = renderToStaticMarkup(await JobsPage({ params: Promise.resolve({}), searchParams: Promise.resolve({}) }));
  expect(markup).toContain("Backend Engineer");
  expect(markup).not.toContain("No matching jobs found");
});

it.each(["http", "network"])("renders an explicit %s error and retry action, not an empty state", async (kind) => {
  vi.stubGlobal("fetch", kind === "http"
    ? vi.fn().mockResolvedValue(new Response("private response", { status: 503 }))
    : vi.fn().mockRejectedValue(new Error("private network details")));
  const markup = renderToStaticMarkup(await JobsPage({ params: Promise.resolve({}), searchParams: Promise.resolve({}) }));
  expect(markup).toContain('role="alert"');
  expect(markup).toContain("Retry jobs");
  expect(markup).not.toContain("No matching jobs found");
  expect(markup).not.toContain("private");
});
