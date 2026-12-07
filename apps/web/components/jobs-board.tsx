import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import Link from "next/link";
import { CandidateNav } from "./candidate-nav";
import { JobDiscovery } from "./job-discovery";
import { ProfileEditor } from "./profile-editor";
import { PersonalizedFeed } from "@/features/personalization/components/personalized-feed";
import { jobsSearchUrl, type JobSearchResponse } from "@/lib/jobs";
import { profileUrl, type Profile } from "@/lib/profile";
import { RoleInput } from "./role-input";
import { Button } from "./ui/button";
import { Select, Input } from "./ui/input";

type Params = Record<string, string | string[] | undefined>;
const options = {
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
  sort: ["newest", "posted_at", "ghost_risk_asc"],
};
function Choice({
  name,
  label,
  value,
}: {
  name: keyof typeof options;
  label: string;
  value: string;
}) {
  const labels: Record<string, string> = {
    onsite: "On-site",
    apac: "Asia-Pacific",
    newest: "Recently seen",
    posted_at: "Posting date",
    ghost_risk_asc: "Lowest stale-posting risk",
  };
  return (
    <label>
      {label}
      <Select name={name} defaultValue={value}>
        <option value="">{name === "sort" ? "Default order" : "Any"}</option>
        {options[name].map((v) => (
          <option key={v} value={v}>
            {labels[v] ||
              (v[0]?.toUpperCase() + v.slice(1)).replaceAll("_", " ")}
          </option>
        ))}
      </Select>
    </label>
  );
}
export async function JobsBoard({
  params,
  dashboard = false,
}: {
  params: Params;
  dashboard?: boolean;
}) {
  const session = await auth();
  if (!session.userId) redirect("/auth/login");
  const token = await session.getToken();
  async function read<T>(url: string): Promise<T | null> {
    try {
      const res = await fetch(url, {
        headers: { Authorization: "Bearer " + token },
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      return res.ok ? await res.json() : null;
    } catch {
      return null;
    }
  }
  const path = dashboard ? "/dashboard" : "/jobs";
  const get = (k: string) =>
    typeof params[k] === "string" ? params[k].trim() : "";
  const profile = dashboard ? await read<Profile>(profileUrl()) : null;
  const roles = profile?.preferences?.target_roles || [];
  const role = get("role");
  const filter = new URLSearchParams();
  if (role && (!dashboard || roles.includes(role)))
    filter.set("role", role.slice(0, 200));
  if (!dashboard) {
    for (const key of Object.keys(options) as (keyof typeof options)[])
      if (options[key].includes(get(key))) filter.set(key, get(key));
    if (get("skill")) filter.set("skill", get("skill").slice(0, 64));
  }
  const page = Math.max(
    1,
    Math.min(2147483647, parseInt(get("page"), 10) || 1),
  );
  const href = (n: number) => {
    const p = new URLSearchParams(filter);
    p.set("page", String(n));
    return path + "?" + p;
  };
  const list =
    dashboard && !roles.length
      ? null
      : await read<JobSearchResponse>(
          jobsSearchUrl({
            ...Object.fromEntries(filter),
            page,
            ...(dashboard
              ? { role: filter.get("role") || roles[0], sort: "match" }
              : {}),
          }),
        );
  const panel =
    dashboard && profile ? (
      <section className="rounded-xl border border-border bg-surface p-5">
        <h2 className="text-xl font-semibold">Your profile</h2>
        <p className="my-3 text-sm">
          {roles.join(" · ") || "Add a target role to see openings here."}
        </p>
        {profile.preferences && (
          <p className="mb-2 text-sm">
            {[
              profile.preferences.experience,
              ...profile.preferences.arrangements,
            ].join(" · ")}
          </p>
        )}
        <p className="break-words text-sm text-muted-foreground">
          {profile.resume?.filename || "No résumé uploaded"}{" "}
          {profile.resume?.parsing && " · " + profile.resume.parsing.status}
        </p>
        <details className="mt-4" open={!roles.length || undefined}>
          <summary className="cursor-pointer font-medium">
            Edit preferences and résumé
          </summary>
          <ProfileEditor initial={profile} dashboard />
        </details>
        <Link className="mt-4 inline-block underline" href="/resumes">
          Open Resume Studio
        </Link>
      </section>
    ) : null;
  return (
    <main className="mx-auto max-w-7xl px-5 pb-16 md:px-9">
      <CandidateNav current={path} />
      <h1 className="heading-sub">
        {dashboard ? "Your openings" : "Browse jobs"}
      </h1>
      <p className="mb-6 mt-2 text-muted-foreground">
        {dashboard
          ? "Active openings for your saved roles, ordered by available match score."
          : "Explore active openings across the job catalog."}
      </p>
      {dashboard && ["uploaded", "failed"].includes(get("resume")) && (
        <p role="status">
          {get("resume") === "uploaded"
            ? "Your résumé was uploaded."
            : "Your upload could not be confirmed. Retry in your profile."}
        </p>
      )}
      <form
        key={filter.toString()}
        action={path}
        className="mb-7 flex flex-wrap items-end gap-3 rounded-xl border border-border bg-surface-subtle p-4 text-sm font-medium [&_label]:min-w-36 [&_label]:flex-1"
      >
        {dashboard ? (
          <label>
            Target role
            <Select name="role" defaultValue={filter.get("role") || ""}>
              <option value="">All my roles</option>
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </Select>
          </label>
        ) : (
          <>
            <RoleInput initial={role} />
            <Choice name="region" label="Region" value={get("region")} />
            <Choice
              name="remote_type"
              label="Work mode"
              value={get("remote_type")}
            />
            <details
              open={
                Boolean(
                  get("skill") ||
                  get("seniority") ||
                  get("employment_type") ||
                  get("sort"),
                ) || undefined
              }
              className="basis-full"
            >
              <summary className="cursor-pointer py-1">More filters</summary>
              <div className="mt-3 flex flex-wrap gap-3">
                <label>
                  Skill
                  <Input
                    name="skill"
                    defaultValue={get("skill")}
                    maxLength={64}
                  />
                </label>
                <Choice
                  name="seniority"
                  label="Seniority"
                  value={get("seniority")}
                />
                <Choice
                  name="employment_type"
                  label="Employment type"
                  value={get("employment_type")}
                />
                <Choice name="sort" label="Sort by" value={get("sort")} />
              </div>
            </details>
          </>
        )}
        <Button type="submit">
          {dashboard ? "Filter openings" : "Search jobs"}
        </Button>
        {filter.size > 0 && (
          <Link className="p-2 underline" href={path}>
            Clear filters
          </Link>
        )}
      </form>
      <JobDiscovery
        key={href(page)}
        jobs={list?.items || []}
        panel={panel}
        total={list?.total}
        empty={
          <div className="space-y-3 py-6">
            <p>
              {dashboard && !profile
                ? "Your profile couldn’t be loaded."
                : dashboard && !roles.length
                  ? "Save a target role to see your openings."
                  : !list
                    ? "Openings couldn’t be loaded."
                    : page > 1
                      ? "There are no more openings on this page."
                      : dashboard
                        ? "No openings match your saved roles right now."
                        : "No active openings match this search."}
            </p>
            {!list && (!dashboard || !profile || roles.length > 0) && (
              <a className="mr-4 underline" href={href(page)}>
                Retry
              </a>
            )}
            <a className="underline" href="/jobs">
              Browse all openings
            </a>
          </div>
        }
      />
      {list && (page > 1 || page * list.page_size < list.total) && (
        <nav
          aria-label="Results pages"
          className="my-5 flex items-center gap-6"
        >
          {page > 1 && <Link href={href(page - 1)}>← Previous</Link>}Page {page}
          {page * list.page_size < list.total && (
            <Link href={href(page + 1)}>Next →</Link>
          )}
        </nav>
      )}
      {dashboard && profile && (
        <details className="mt-8 border-t border-border pt-4">
          <summary className="cursor-pointer">
            Match feedback and candidate evidence
          </summary>
          <PersonalizedFeed />
        </details>
      )}
    </main>
  );
}
