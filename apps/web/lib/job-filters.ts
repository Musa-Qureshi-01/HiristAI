import { routes } from "@/config/workspaces";
type Params = Record<string, string | string[] | undefined>;
export const options = {
  region: [
    "india",
    "north_america",
    "europe",
    "nordics",
    "middle_east",
    "apac",
  ],
  remote_type: ["remote", "hybrid", "onsite"],
  seniority: ["intern", "entry", "mid", "senior", "lead", "staff"],
  employment_type: ["internship", "full_time", "part_time", "contract"],
  sort: ["newest", "match", "posted_at", "ghost_risk_asc"],
};
export const labels: Record<string, string> = {
  match: "Best fit",
  onsite: "On-site",
  apac: "Asia-Pacific",
  newest: "Recently seen",
  posted_at: "Posting date",
  ghost_risk_asc: "Lowest stale-posting risk",
};

export const sources = {
  catalog: "Employer career sites",
  jobspy: "Job boards",
  remote_feeds: "Remote job feeds",
} as const;
export function jobFilters(params: Params) {
  const filters: Record<string, string> = {};
  for (const key of Object.keys(options) as (keyof typeof options)[]) {
    const v = params[key];
    if (typeof v === "string" && options[key].includes(v)) filters[key] = v;
  }
  for (const key of ["q", "skill"]) {
    const v = params[key];
    if (typeof v === "string" && v.trim())
      filters[key] = v.trim().slice(0, key === "skill" ? 64 : 200);
  }
  const page =
    typeof params.page === "string"
      ? Math.max(1, Math.min(100000, parseInt(params.page, 10) || 1))
      : 1;
  const roles = [
    ...new Set(
      [params.role ?? []]
        .flat()
        .map((r) => r.trim().slice(0, 200))
        .filter(Boolean),
    ),
  ];
  const source =
    params.source === "jobspy" || params.source === "remote_feeds"
      ? params.source
      : "catalog";
  return { filters, roles, source, page };
}
export type JobFilters = ReturnType<typeof jobFilters>;
export function catalogLink({ filters, roles, source, page }: JobFilters) {
  const query = new URLSearchParams(filters);
  for (const role of roles) query.append("role", role);
  if (source !== "catalog") query.set("source", source);
  if (page > 1) query.set("page", String(page));
  return routes.jobs + (query.size ? "?" + query : "");
}
