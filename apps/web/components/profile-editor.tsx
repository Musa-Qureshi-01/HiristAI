"use client";

import {useUnsavedChanges} from "@/lib/use-workspace-state";
import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@clerk/nextjs";
import { Button } from "./ui/button";
import {
  arrangements,
  experiences,
  profileUrl,
  type Preferences,
  type Profile,
  type ResumeParseStatus,
} from "@/lib/profile";

const field =
  "mt-2 block w-full rounded-lg border border-border bg-background px-3 py-2.5 font-normal";
const panel = "space-y-5 rounded-xl border border-border p-5 md:p-7";
const split = (text: FormDataEntryValue | null) =>
  String(text ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
const docxType =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const parseMessages: Record<ResumeParseStatus, string> = {
  pending: "Parsing pending.",
  processing: "Parsing your resume.",
  parsed: "Resume parsed.",
  failed: "We couldn’t parse this resume. Upload a PDF with selectable text or a DOCX.",
};

async function fail(response: Response): Promise<never> {
  const data = await response.json().catch(() => null);
  throw new Error(
    data?.error?.message ?? "Your changes could not be saved. Please retry.",
  );
}

function sendFile(
  file: File,
  id: string,
  token: string,
  previous: string | undefined,
  onProgress: (progress: number) => void,
): Promise<Profile> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", profileUrl() + "/resume");
    xhr.setRequestHeader("Authorization", "Bearer " + token);
    xhr.setRequestHeader(
      "Content-Type",
      file.name.toLowerCase().endsWith(".pdf") ? "application/pdf" : docxType,
    );
    xhr.setRequestHeader("X-File-Name", encodeURIComponent(file.name));
    xhr.setRequestHeader("X-Upload-Id", id);
    if (previous) xhr.setRequestHeader("X-Previous-Resume", previous);
    xhr.responseType = "json";
    xhr.timeout = 60000;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable)
        onProgress(Math.round((100 * event.loaded) / event.total));
    };
    xhr.onerror = xhr.ontimeout = () =>
      reject(new Error("The upload was interrupted. Please retry."));
    xhr.onload = () => {
      if (
        xhr.status === 200 &&
        xhr.response?.complete === true &&
        xhr.response.resume?.id === id
      ) {
        resolve(xhr.response);
        return;
      }
      reject(
        new Error(
          xhr.response?.error?.message ?? "Upload could not be confirmed. Please retry.",
        ),
      );
    };
    xhr.send(file);
  });
}

export function ProfileEditor({
  initial,
  dashboard,
}: {
  initial: Profile;
  dashboard: boolean;
}) {
  const { getToken } = useAuth();
  const [dirty,setDirty]=useState(false);useUnsavedChanges(dirty);const [profile, setProfile] = useState(initial);
  const [editing, setEditing] = useState(!initial.preferences);
  const saved = profile.preferences;
  const [selected, setSelected] = useState<Preferences["arrangements"]>(
    saved?.arrangements ?? [],
  );
  const [attachment, setAttachment] = useState<{
    file: File;
    id: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const remote = selected.includes("Remote");
  const inPerson = selected.some((item) => item !== "Remote");
  const resumeId = profile.resume?.id;
  const parseStatus = profile.resume?.parsing?.status;
  const shouldPoll =
    dashboard && (parseStatus === "pending" || parseStatus === "processing");

  useEffect(() => {
    if (!shouldPoll || !resumeId) return;
    const controller = new AbortController();
    let timer = setTimeout(poll, 5000);

    async function poll() {
      try {
        const token = await getToken();
        if (!token || controller.signal.aborted) return;
        const response = await fetch(profileUrl(), {
          headers: { Authorization: "Bearer " + token },
          cache: "no-store",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
        });
        if (!response.ok) return;
        const updated: Profile = await response.json();
        if (controller.signal.aborted) return;
        setProfile((current) =>
          current.resume?.id === resumeId
            ? { ...current, resume: updated.resume }
            : current,
        );
      } catch {
        // Keep the last known status and check again after a connection failure.
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(poll, 5000);
      }
    }

    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [getToken, resumeId, shouldPoll]);

  async function run(action: (token: string) => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const token = await getToken();
      if (!token)
        throw new Error("Your session expired. Log in again to continue.");
      await action(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Please retry.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const preferences = {
      target_roles: split(data.get("roles")),
      experience: data.get("experience"),
      arrangements: selected,
      remote_country: remote ? data.get("country") : null,
      cities: inPerson ? split(data.get("cities")) : [],
      open_to_relocation: inPerson && data.has("relocate"),
    };
    if (
      !selected.length ||
      !preferences.target_roles.length ||
      (inPerson &&
        !preferences.cities.length &&
        !preferences.open_to_relocation)
    ) {
      setError(
        "Choose a target role and work arrangement. For hybrid or on-site work, enter cities or select relocation.",
      );
      return;
    }
    void run(async (token) => {
      const response = await fetch(profileUrl(), {
        method: "POST",
        headers: {
          Authorization: "Bearer " + token,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(preferences),
      });
      if (!response.ok) await fail(response);
      setProfile(await response.json());
      setDirty(false);setEditing(false);
      setMessage("Preferences saved.");
    });
  }

  function submitFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!attachment) return;
    const form = event.currentTarget;
    const { file, id } = attachment;
    setError("");
    setMessage("");
    if (!/\.(pdf|docx)$/i.test(file.name) || file.size > 5242880 || !file.size) {
      setError("Choose a nonempty PDF or DOCX file up to 5 MiB.");
      return;
    }
    void run(async (token) => {
      setProgress(0);
      const updated = await sendFile(file, id, token, resumeId, setProgress);
      if (!dashboard) {
        window.location.replace("/dashboard?resume=uploaded");
        return;
      }
      setProfile(updated);
      setAttachment(null);
      form.reset();
      setMessage("Your résumé was uploaded successfully.");
    });
  }

  return (
    <div className="space-y-5">
      <section className={panel}>
        <h2 className="text-xl font-semibold">Job preferences</h2>
        {editing ? (
          <form onChange={()=>setDirty(true)} onSubmit={save}>
            <fieldset disabled={busy} className="space-y-4">
              <label className="block">
                Target roles{" "}
                <span className="text-sm text-muted-foreground">
                  (separate with commas)
                </span>
                <input
                  className={field}
                  name="roles"
                  defaultValue={saved?.target_roles.join(", ")}
                  required
                />
              </label>
              <label className="block">
                Relevant experience
                <select
                  className={field}
                  name="experience"
                  required
                  defaultValue={saved?.experience ?? ""}
                >
                  <option value="" disabled>
                    Select experience
                  </option>
                  {experiences.map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <fieldset>
                <legend>Work arrangements</legend>
                <div className="mt-2 flex flex-wrap gap-4">
                  {arrangements.map((item) => (
                    <label key={item}>
                      <input
                        type="checkbox"
                        checked={selected.includes(item)}
                        onChange={(e) =>
                          setSelected((previous) =>
                            e.target.checked
                              ? [...previous, item]
                              : previous.filter((x) => x !== item),
                          )
                        }
                      />{" "}
                      {item}
                    </label>
                  ))}
                </div>
              </fieldset>
              {remote && (
                <label className="block">
                  Country you will work from
                  <input
                    name="country"
                    className={field}
                    maxLength={120}
                    defaultValue={saved?.remote_country ?? ""}
                    required
                  />
                </label>
              )}
              {inPerson && (
                <>
                  <label className="block">
                    Preferred cities (separate with commas)
                    <input
                      name="cities"
                      className={field}
                      defaultValue={saved?.cities.join(", ")}
                    />
                  </label>
                  <label className="block">
                    <input
                      name="relocate"
                      type="checkbox"
                      defaultChecked={saved?.open_to_relocation}
                    />{" "}
                    Open to relocation
                  </label>
                </>
              )}
              <Button type="submit">Save preferences</Button>
              {saved && (
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    setSelected(saved.arrangements);
                    setDirty(false);setEditing(false);
                    setError("");
                  }}
                >
                  Cancel
                </Button>
              )}
            </fieldset>
          </form>
        ) : (
          <>
            <p>
              {saved?.target_roles.join(", ")} · {saved?.experience}
            </p>
            <p>
              {[
                saved?.arrangements.join(", "),
                saved?.remote_country,
                saved?.cities.join(", "),
                saved?.open_to_relocation && "Open to relocation",
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => setEditing(true)}
            >
              Edit preferences
            </Button>
          </>
        )}
      </section>
      <section className={panel}>
        <h2 className="text-xl font-semibold">
          {profile.resume ? "Your résumé" : "Add your résumé"}
        </h2>
        {profile.resume && (
          <p className="break-all">{profile.resume.filename}</p>
        )}
        {parseStatus && <p role="status">{parseMessages[parseStatus]}</p>}
        <form onSubmit={submitFile}>
          <fieldset className="space-y-4" disabled={busy || !saved || editing}>
            <label className="block">
              Choose a PDF or DOCX, up to 5 MiB
              <input
                className={field}
                type="file"
                accept=".pdf,.docx"
                required
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  setAttachment(
                    file ? { file, id: crypto.randomUUID() } : null,
                  );
                  setError("");
                  setProgress(0);
                }}
              />
            </label>
            <Button type="submit" disabled={!attachment}>
              {profile.resume ? "Replace résumé" : "Upload résumé"}
            </Button>
            {busy && attachment && (
              <progress
                className="block"
                value={progress}
                max={100}
                aria-label="Résumé upload progress"
              />
            )}
          </fieldset>
        </form>
      </section>
      <p aria-live="polite">{message}</p>
      {error && (
        <p role="alert" className="rounded-md border border-border p-3">
          {error}
        </p>
      )}
    </div>
  );
}
