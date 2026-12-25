"use client";

import {useRef} from "react";
import Link from "next/link";
import {useSearchParams} from "next/navigation";
import {workspaceLink,routes} from "@/config/workspaces";
import {changeQuery} from "@/lib/use-workspace-state";
import {MailNavigation,MailCategory} from "@/features/responses/components/mail-filters";
import {useWorkspaceApi} from "@/lib/use-workspace-api";
import {RequestNotice} from "@/components/request-notice";
import { ExternalLink, Inbox, Search } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { emailMessageDetailUrl, emailMessagesUrl } from "../api/client";

type MessageSummary = {
  id: string;
  provider: string;
  sender_email: string;
  sender_name: string;
  subject: string;
  snippet: string;
  source_web_url: string;
  received_at: string;
  category: string | null;
  confidence: number | null;
  needs_review: boolean;
  linked_application_id: string | null;
};

type MessageDetail = MessageSummary & {
  sanitized_html: string;
  body_text: string;
  extracted_links: string[];
  employer_name: string;
  requisition_id: string;
  confirmation_id: string;
  meeting_url: string;
  requested_action: string;
};

export function EmailIntelligenceWorkspace() {
  const {authFetch,problem,setProblem}=useWorkspaceApi();
  const [messages, setMessages] = useState<MessageSummary[]>([]);
  const [selected, setSelected] = useState<MessageDetail | null>(null);
  const params=useSearchParams();
 const query=params.get("q")??"",category=params.get("category")??"",message=params.get("message");
 const [loading,setLoading]=useState(true);const latest=useRef(0);
 const loadMessages = useCallback(async () => {
    const key=++latest.current;setLoading(true);setProblem("");const res = await authFetch(emailMessagesUrl({ category: category || undefined, q: query || undefined }));
    if (res.ok) {
      const data = await res.json();
      if(key===latest.current)setMessages(data.items ?? []);
    }
  if(key===latest.current)setLoading(false)}, [authFetch, category, query,setProblem]);

  useEffect(() => {
    const t=setTimeout(()=>void loadMessages(),300);return ()=>{clearTimeout(t);latest.current++}
 },[loadMessages]);
 useEffect(()=>{let current=true;setSelected(null);if(!message)return;
 void (async()=>{const res=await authFetch(emailMessageDetailUrl(encodeURIComponent(message)));if(res.ok){const data=await res.json();if(current)setSelected(data)}})();return ()=>{current=false}},[authFetch,message]);
 return (
    <div className="space-y-5">
<MailNavigation current="inbox"/><RequestNotice message={problem} dismiss={()=>setProblem("")}/>
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            Email Intelligence
          </p>
          <h1 className="mt-1 font-display text-3xl text-foreground">Recruitment Correspondence</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <input
              aria-label="Search recruitment emails"
              placeholder="Sender or subject"
              value={query}
              onChange={(e) => changeQuery({q:e.target.value,message:""},true)}
              className="rounded-lg border border-border bg-card py-1.5 pl-8 pr-3 text-xs"
            />
          </div>
          <MailCategory value={category}/>
          <Button size="sm" variant="outline" onClick={() => void loadMessages()}>
            Search
          </Button>
        </div>
      </div>

      {/* Split-pane inbox layout */}
      <div className="grid min-h-[480px] gap-4 lg:grid-cols-[360px_1fr]">
        <div className="max-h-[40vh] lg:max-h-[70vh] divide-y divide-border overflow-y-auto rounded-2xl border border-border bg-card">
          {loading?<p className="p-5" role="status">Loading messages…</p>:!messages.length&&problem?null:!messages.length&&(query||category)?<p className="p-5 text-sm">No messages match these filters.</p>:messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-8 text-center text-xs text-muted-foreground">
              <Inbox className="mb-2 h-6 w-6 text-muted-foreground/60" />
              No recruitment emails ingested yet. Connect an account in{" "}
              <Link href={routes.integrations} className="mt-1 underline text-primary">
                Integration Settings
              </Link>
              .
            </div>
          ) : (
            messages.map((m) => (
              <button
                key={m.id}
                type="button"
                aria-pressed={m.id===message} onClick={()=>changeQuery({message:m.id})}
                className={`w-full p-3.5 text-left transition hover:bg-secondary/40 ${
                  selected?.id === m.id ? "bg-secondary/60" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-semibold text-foreground">
                    {m.sender_name || m.sender_email}
                  </span>
                  {m.category && (
                    <span className="rounded bg-primary/10 px-1.5 py-0.5 text-[10px] font-medium text-primary">
                      {m.category.replaceAll("_"," ")}
                    </span>
                  )}
                </div>
                <div className="mt-0.5 truncate text-xs font-medium text-foreground">{m.subject}</div>
                <div className="mt-1 line-clamp-2 text-[11px] text-muted-foreground">{m.snippet}</div>
              </button>
            ))
          )}
        </div>

        <div className="rounded-2xl border border-border bg-card p-5">
          {!selected ? (
            <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
              Choose a message to read it and review the requested actions.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
                <div>
                  <h2 className="font-display text-xl text-foreground">{selected.subject}</h2>
                  <p className="text-xs text-muted-foreground">
                    From {selected.sender_name} &lt;{selected.sender_email}&gt; ·{" "}
                    {new Date(selected.received_at).toLocaleString()}
                  </p>
                </div>
                {selected.source_web_url && (
                  <a
                    href={selected.source_web_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg border border-border px-2.5 py-1 text-xs text-foreground hover:bg-secondary"
                  >
                    Open in Mailbox <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              {selected.linked_application_id&&<Link className="text-sm underline" href={workspaceLink("applications",{application:selected.linked_application_id})}>Open associated application</Link>}{selected.requested_action && (
                <div className="rounded-xl border border-primary/30 bg-primary/5 p-3 text-xs">
                  <strong>Action Item:</strong> {selected.requested_action}
                </div>
              )}

              <div className="whitespace-pre-wrap rounded-xl border border-border bg-background/60 p-4 text-xs leading-relaxed text-foreground">
                {selected.body_text || selected.snippet}
              </div>

              {selected.extracted_links.length > 0 && (
                <div className="space-y-1.5 text-xs">
                  <div className="font-semibold text-muted-foreground">Verified Safe Links</div>
                  <div className="flex flex-wrap gap-2">
                    {selected.extracted_links.map((link) => (
                      <a
                        key={link}
                        href={link}
                        target="_blank"
                        rel="noreferrer"
                        className="truncate max-w-xs rounded border border-border px-2 py-1 text-primary underline"
                      >
                        {link}
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

