"use client";

import { useAuth } from "@clerk/nextjs";
import {useRef} from "react";
import Link from "next/link";
import {routes,trackerLink} from "@/config/workspaces";
import {requestMessage} from "@/lib/use-workspace-api";
import type {CalendarRef} from "@fullcalendar/react";
import classicPlugin from "@fullcalendar/react/themes/classic";
import "@fullcalendar/react/skeleton.css";
import "@fullcalendar/react/themes/classic/palette.css";
import "@fullcalendar/react/themes/classic/theme.css";
import FullCalendar from "@fullcalendar/react";
import type { DatesSetInfo, EventClickInfo, EventDropInfo } from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import interactionPlugin from "@fullcalendar/react/interaction";
import listPlugin from "@fullcalendar/react/list";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import { Calendar as CalendarIcon, Download, ExternalLink, Globe, Plus, RefreshCw, XCircle } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  calendarConnectionsUrl,
  calendarEventCancelUrl,
  calendarEventDetailUrl,
  calendarEventExportIcsUrl,
  calendarEventsUrl,
  calendarEventSyncUrl,
} from "../api/client";

export type CareerEventItem = {
  id: string;
  tracking_id: string | null;
  interview_id: string | null;
  assessment_id: string | null;
  title: string;
  event_type: string;
  starts_at: string;
  ends_at: string;
  all_day: boolean;
  original_timezone: string;
  description: string;
  location: string;
  meeting_url: string;
  status: string;
  version: number;
  sync_policy: string;
  external_sync_status: string | null;
};

type CalendarConnection = {
  id: string;
  provider: string;
  account_email: string;
  status: string;
  health_status: string;
};



export function CalendarWorkspace() {
  const { getToken } = useAuth();
  const calendar=useRef<CalendarRef>(null);
 const sequence=useRef(0);
 const [period,setPeriod]=useState("");
 const [view,setView]=useState("dayGridMonth");
 const [providersReady,setProvidersReady]=useState(false);
 const [events, setEvents] = useState<CareerEventItem[]>([]);
  const [connections, setConnections] = useState<CalendarConnection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedEvent, setSelectedEvent] = useState<CareerEventItem | null>(null);
  const [eventTypeFilter, setEventTypeFilter] = useState<string>("");
  const [range, setRange] = useState<{ start?: string; end?: string }>({});
  const [showCreate, setShowCreate] = useState(false);

  const [title, setTitle] = useState("");
  const [eventType, setEventType] = useState("INTERVIEW");
  const [startsAt, setStartsAt] = useState("");
  const [endsAt, setEndsAt] = useState("");
  const [location, setLocation] = useState("");
  const [meetingUrl, setMeetingUrl] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const localTimezone = useMemo(() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    } catch {
      return "UTC";
    }
  }, []);

  const fetchCalendarData = useCallback(async () => {
    if(!range.start||!range.end)return;
 const request=++sequence.current;setLoading(true);
    setError(null);
    try {
      const token = await getToken();
      const [evRes, connRes] = await Promise.all([
        fetch(
          calendarEventsUrl({
            start: range.start,
            end: range.end,
            event_type: eventTypeFilter || undefined,
          }),
          { headers: { Authorization: `Bearer ${token}` } },
        ),
        fetch(calendarConnectionsUrl(), {
          headers: { Authorization: `Bearer ${token}` },
        }),
      ]);
      const data:CareerEventItem[]=evRes.ok?await evRes.json():[];
 const providers:CalendarConnection[]=connRes.ok?await connRes.json():[];
 if(request!==sequence.current)return;
 setConnections(providers);setProvidersReady(connRes.ok);setEvents(data);
 if(!evRes.ok||!connRes.ok)setError(requestMessage(evRes.ok?connRes.status:evRes.status));
 }catch{if(request===sequence.current){setError(requestMessage(503));setEvents([]);setProvidersReady(false)}}finally{
 if(request===sequence.current)setLoading(false);
    }
  }, [getToken, range.start, range.end, eventTypeFilter]);

  useEffect(() => {
    void fetchCalendarData();
  }, [fetchCalendarData]);

  const fcEvents = useMemo(
    () =>
      events
        .filter((e) => e.status !== "CANCELLED")
        .map((e) => ({
          id: e.id,
          title: e.title,
          start: e.starts_at,
          end: e.ends_at,
          allDay: e.all_day,
          extendedProps: e,
        })),
    [events],
  );

  const handleDatesSet = (arg: DatesSetInfo) => {
    setPeriod(arg.view.title);setView(arg.view.type);setSelectedEvent(null);
 setRange((prev) => {
      const nextStart = arg.start.toISOString();
      const nextEnd = arg.end.toISOString();
      if (prev.start === nextStart && prev.end === nextEnd) return prev;
      return { start: nextStart, end: nextEnd };
    });
  };

  const handleEventClick = (arg: EventClickInfo) => {
    const item = arg.event.extendedProps as CareerEventItem;
    setSelectedEvent(item);
    setNotice(null);
  };

  const handleEventDrop = async (arg: EventDropInfo) => {
    const item = arg.event.extendedProps as CareerEventItem;
    const nextStart = arg.event.start?.toISOString();
    const nextEnd = arg.event.end?.toISOString() ?? nextStart;
    if (!nextStart || !nextEnd) {
      arg.revert();
      return;
    }
    try {
      const token = await getToken();
      const res = await fetch(calendarEventDetailUrl(item.id), {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          starts_at: nextStart,
          ends_at: nextEnd,
        }),
      });
      if (!res.ok) {
        arg.revert();
        setError(`Reschedule rejected (${res.status})`);
        return;
      }
      const updated: CareerEventItem = await res.json();
      setEvents((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
      if (selectedEvent?.id === updated.id) setSelectedEvent(updated);
      setNotice(`Rescheduled "${updated.title}".`);
    } catch {
      arg.revert();
      setError("Network error while rescheduling event.");
    }
  };

  const handleCreateEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !startsAt || !endsAt) return;
    if(endsAt<=startsAt){setError("End time must be after start time.");return}setSubmitting(true);
    setError(null);
    try {
      const token = await getToken();
      const res = await fetch(calendarEventsUrl(), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          title: title.trim(),
          event_type: eventType,
          starts_at: new Date(startsAt).toISOString(),
          ends_at: new Date(endsAt).toISOString(),
          all_day: false,
          original_timezone: localTimezone,
          description: description.trim(),
          location: location.trim(),
          meeting_url: meetingUrl.trim(),
          sync_policy: "INTERNAL_ONLY",
        }),
      });
      if (!res.ok) {
        throw new Error(requestMessage(res.status));
      }
      const created: CareerEventItem = await res.json();
      setEvents((prev) => [...prev, created]);
      setShowCreate(false);
      setTitle("");
      setLocation("");
      setMeetingUrl("");
      setDescription("");
      setNotice(`Created "${created.title}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create event");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelEvent = async (eventId: string) => {
    setError(null);
    try {
      const token = await getToken();
      const res = await fetch(calendarEventCancelUrl(eventId), {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`Cancel failed (${res.status})`);
      const updated: CareerEventItem = await res.json();
      setEvents((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
      setSelectedEvent(updated);
      setNotice(`Cancelled "${updated.title}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel event");
    }
  };

  const handleDownloadIcs = async (eventId: string, eventTitle: string) => {
    try {
      const token = await getToken();
      const res = await fetch(calendarEventExportIcsUrl(eventId), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`Export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${eventTitle.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "career-event"}.ics`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export .ics");
    }
  };

  const handleSyncExternal = async (eventId: string, connectionId: string) => {
    setError(null);
    try {
      const token = await getToken();
      const res = await fetch(calendarEventSyncUrl(eventId), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          connection_id: connectionId,
          calendar_id: "primary",
          approved: true,
        }),
      });
      if (!res.ok) {
        throw new Error(requestMessage(res.status));
      }
      setNotice("Synced event to external calendar.");
      await fetchCalendarData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "External calendar sync failed");
    }
  };

const upcoming=events.filter(e=>e.status!=="CANCELLED"&&e.event_type==="INTERVIEW"&&Date.parse(e.ends_at)>Date.now()).sort((a,b)=>Date.parse(a.starts_at)-Date.parse(b.starts_at));
 return <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1>Calendar</h1>
          <p className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
            <Globe className="h-4 w-4 text-muted-foreground" />
            Display timezone: <span className="font-medium text-foreground">{localTimezone}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter event type"
            value={eventTypeFilter}
            onChange={(e) => setEventTypeFilter(e.target.value)}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground"
          >
            <option value="">All event types</option>
            <option value="INTERVIEW">Interview</option>
            <option value="ASSESSMENT_DEADLINE">Assessment deadline</option>
            <option value="PREP_BLOCK">Prep block</option>
            <option value="OFFER_DEADLINE">Offer deadline</option>
            <option value="FOLLOW_UP_REMINDER">Follow-up reminder</option>
          </select>

          <Button
            variant="outline"
            size="sm"
            onClick={() => void fetchCalendarData()}
            disabled={loading}
          >
            <RefreshCw className="mr-1.5 h-4 w-4" />
            Refresh
          </Button>

          <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
            <Plus className="mr-1.5 h-4 w-4" />
            New Event
          </Button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-foreground">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}

      {showCreate && (
        <form
          onSubmit={handleCreateEvent}
          className="grid gap-4 rounded-2xl border border-border bg-surface p-5 shadow-sm sm:grid-cols-2 lg:grid-cols-3"
        >
          <div className="sm:col-span-2 lg:col-span-1">
            <label htmlFor="event-Title" className="block text-xs font-medium text-muted-foreground">Title</label><input id="event-Title"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="System Design Interview — Acme"
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="event-Type" className="block text-xs font-medium text-muted-foreground">Type</label><select id="event-Type"
              value={eventType}
              onChange={(e) => setEventType(e.target.value)}
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            >
              <option value="INTERVIEW">Interview</option>
              <option value="ASSESSMENT_DEADLINE">Assessment deadline</option>
              <option value="PREP_BLOCK">Prep block</option>
              <option value="OFFER_DEADLINE">Offer deadline</option>
              <option value="FOLLOW_UP_REMINDER">Follow-up reminder</option>
            </select>
          </div>
          <div>
            <label htmlFor="event-Starts-at" className="block text-xs font-medium text-muted-foreground">Starts at</label><input id="event-Starts-at"
              required
              type="datetime-local"
              value={startsAt}
              onChange={(e) => setStartsAt(e.target.value)}
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="event-Ends-at" className="block text-xs font-medium text-muted-foreground">Ends at</label><input id="event-Ends-at"
              required
              type="datetime-local"
              value={endsAt}
              onChange={(e) => setEndsAt(e.target.value)}
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="event-Meeting-URL" className="block text-xs font-medium text-muted-foreground">Meeting URL</label><input id="event-Meeting-URL" type="url"
              value={meetingUrl}
              onChange={(e) => setMeetingUrl(e.target.value)}
              placeholder="https://meet.google.com/..."
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="event-Location" className="block text-xs font-medium text-muted-foreground">Location</label><input id="event-Location"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Remote / Office"
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <label htmlFor="event-Notes" className="block text-xs font-medium text-muted-foreground">Notes</label><textarea id="event-Notes"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1 w-full rounded-lg border border-border px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 sm:col-span-2 lg:col-span-3">
            <Button type="button" variant="outline" size="sm" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" size="sm" disabled={submitting}>
              {submitting ? "Saving..." : "Save Event"}
            </Button>
          </div>
        </form>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm lg:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold" aria-live="polite">{period}</h2><div className="flex gap-1">
 {(["prev","today","next"] as const).map((action,i)=><Button key={action} size="sm" variant="outline" onClick={()=>calendar.current?.getApi()[action]()}>{["Previous","Today","Next"][i]}</Button>)}</div>
 <div className="flex flex-wrap gap-1">{[["dayGridMonth","Month"],["timeGridWeek","Week"],["timeGridDay","Day"],["listWeek","Agenda"]].map(([id,label])=><Button key={id} aria-pressed={view===id} size="sm" variant={view===id?"default":"outline"} onClick={()=>calendar.current?.getApi().changeView(id!)}>{label}</Button>)}</div></div>
 <div className="ws-calendar overflow-auto" aria-busy={loading}><div className={view==="timeGridWeek"?"min-w-[580px]":""}>
 <FullCalendar ref={calendar} plugins={[classicPlugin,dayGridPlugin,timeGridPlugin,listPlugin,interactionPlugin]} initialView="dayGridMonth" headerToolbar={false} events={fcEvents}
            editable={true}
            eventDurationEditable={false}
            datesSet={handleDatesSet}
            eventClick={handleEventClick}
            eventDrop={(arg) => void handleEventDrop(arg)}
            height="auto"/></div></div>
        </div>

        <aside className="space-y-4"><section className="ws-panel space-y-2 text-sm"><h2 className="font-semibold">Upcoming interviews</h2>{loading?<p role="status">Loading calendar…</p>:upcoming.length?upcoming.map(e=><button className="block text-left underline" key={e.id} onClick={()=>setSelectedEvent(e)}>{e.title} · {new Date(e.starts_at).toLocaleString()}</button>):!error&&<p>No upcoming interviews in this view.</p>}<Link className="inline-block underline" href={routes.interviews}>Schedule interviews</Link></section>
          <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-foreground">
              <CalendarIcon className="h-4 w-4 text-foreground" />
              Event Details
            </h2>
            {selectedEvent ? (
              <div className="mt-3 space-y-3 text-sm">
                <div>
                  <span className="inline-block rounded-full bg-stone-100 px-2.5 py-0.5 text-xs font-medium text-foreground">
                    {selectedEvent.event_type}
                  </span>
                  <h3 className="mt-1.5 font-semibold text-foreground">{selectedEvent.title}</h3>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {new Date(selectedEvent.starts_at).toLocaleString()} —{" "}
                    {new Date(selectedEvent.ends_at).toLocaleString()}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Origin TZ: {selectedEvent.original_timezone} · Status: {selectedEvent.status}
                  </p>
                </div>

                {selectedEvent.tracking_id&&<Link className="underline" href={trackerLink(selectedEvent.tracking_id)}>Tracked application</Link>}{selectedEvent.location && (
                  <p className="text-xs text-foreground">Location: {selectedEvent.location}</p>
                )}
                {selectedEvent.meeting_url && (
                  <a
                    href={selectedEvent.meeting_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-foreground underline"
                  >
                    Join meeting <ExternalLink className="h-3 w-3" />
                  </a>
                )}
                {selectedEvent.description && (
                  <p className="whitespace-pre-wrap rounded-lg bg-stone-50 p-2.5 text-xs text-foreground">
                    {selectedEvent.description}
                  </p>
                )}

                <div className="flex flex-wrap gap-2 pt-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void handleDownloadIcs(selectedEvent.id, selectedEvent.title)}
                  >
                    <Download className="mr-1.5 h-3.5 w-3.5" />
                    Export .ics
                  </Button>
                  {selectedEvent.status !== "CANCELLED" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void handleCancelEvent(selectedEvent.id)}
                    >
                      <XCircle className="mr-1.5 h-3.5 w-3.5" />
                      Cancel Event
                    </Button>
                  )}
                </div>

                <div className="border-t border-border pt-3">
                  <p className="text-xs font-semibold text-foreground">External Calendar Sync</p>
                  {!providersReady?<p>{loading?"Checking providers…":"Provider status unavailable"}</p>:connections.length === 0 ? (
                    <p className="mt-1 text-xs text-muted-foreground">
                      No external calendar connected. Connect Google or Outlook Calendar in
                      Integrations, or export an .ics file above.
                    </p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {connections.map((c) => (
                        <div
                          key={c.id}
                          className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-xs"
                        >
                          <div>
                            <p className="font-medium text-foreground">{c.provider}</p>
                            <p className="text-muted-foreground">{c.account_email}</p>
                          </div>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleSyncExternal(selectedEvent.id, c.id)}
                          >
                            Sync
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-muted-foreground">
                Select any event on the calendar to inspect details, export an .ics invitation,
                reschedule via drag-and-drop, or sync to a connected calendar.
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-foreground">Calendar connections</h2><Link href={routes.integrations} className="text-sm underline">Manage integrations</Link>
            {!providersReady?<p>{loading?"Checking providers…":"Provider status unavailable"}</p>:connections.length === 0 ? (
              <p className="mt-2 text-xs text-muted-foreground">
                Internal Career Calendar is active. External Google / Outlook Calendar sync is
                optional and user-approved.
              </p>
            ) : (
              <ul className="mt-2 space-y-2 text-xs">
                {connections.map((c) => (
                  <li key={c.id} className="flex items-center justify-between text-foreground">
                    <span>
                      {c.provider} ({c.account_email})
                    </span>
                    <span className="shrink-0 whitespace-nowrap rounded bg-surface-subtle px-2 py-0.5 text-xs">
                      {c.health_status}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </div>
</div>;
}
