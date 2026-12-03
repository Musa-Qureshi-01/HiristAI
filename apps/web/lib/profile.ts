export const experiences = [
  "Fresher / first job",
  "Under 1 year",
  "1 to under 3 years",
  "3 to under 5 years",
  "5 or more years",
] as const;
export const arrangements = ["Remote", "Hybrid", "On-site"] as const;
export type Preferences = {
  target_roles: string[];
  experience: (typeof experiences)[number];
  arrangements: (typeof arrangements)[number][];
  remote_country: string | null;
  cities: string[];
  open_to_relocation: boolean;
};
export type ResumeParseStatus = "pending" | "processing" | "parsed" | "failed";

export type Profile = {
  preferences: Preferences | null;
  complete: boolean;
  resume: {
    id: string;
    filename: string;
    parsing: { status: ResumeParseStatus } | null;
  } | null;
};

export function profileUrl() {
  return new URL("/api/v1/users/profile", process.env.NEXT_PUBLIC_GATEWAY_URL)
    .href;
}
