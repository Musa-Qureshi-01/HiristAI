"use client";
import { useState, useEffect } from "react";
import { useAuth } from "@clerk/nextjs";
import { Input } from "./ui/input";
import { jobsSearchUrl } from "@/lib/jobs";

export function RoleInput({ initial }: { initial: string }) {
  const [value, setValue] = useState(initial);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [focused, setFocused] = useState(false);
  const { getToken } = useAuth();
  useEffect(() => {
    if (!focused) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const url = new URL(jobsSearchUrl());
        url.pathname += "/titles";
        url.searchParams.set("q", value);
        const token = await getToken();
        const res = await fetch(url, {
          headers: { Authorization: "Bearer " + token },
          signal: controller.signal,
        });
        if (res.ok) {
          const titles: string[] = await res.json();
          if (!controller.signal.aborted) setSuggestions(titles);
        }
      } catch {
        /* Free text remains available. */
      }
    }, 180);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [value, focused, getToken]);
  return (
    <label>
      Role
      <Input
        name="role"
        maxLength={200}
        value={value}
        list="catalog-titles"
        placeholder="Job title"
        onFocus={() => setFocused(true)}
        onChange={(e) => setValue(e.target.value)}
      />
      <datalist id="catalog-titles">
        {suggestions.map((s) => (
          <option key={s} value={s} />
        ))}
      </datalist>
    </label>
  );
}
