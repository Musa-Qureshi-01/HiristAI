"use client";

import { useAuth } from "@clerk/nextjs";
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

const EVENT_TYPE_COLORS: Record<string, string> = {
  INTERVIEW: "#7c1d2e",
  ASSESSMENT_DEADLINE: "#b45309",
  PREP_BLOCK: "#1d4ed8",
  OFFER_DEADLINE: "#047857",
  FOLLOW_UP_REMINDER: "#4b5563",
};

export function CalendarWorkspace() {
  const { getToken } = useAuth();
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
    setLoading(true);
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
      if (!evRes.ok) {
        throw new Error(`Failed to load calendar events (${evRes.status})`);
      }
      const evData: CareerEventItem[] = await evRes.json();
      setEvents(evData);
      if (connRes.ok) {
        const connData: CalendarConnection[] = await connRes.json();
        setConnections(connData);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load calendar");
    } finally {
      setLoading(false);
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
          backgroundColor: EVENT_TYPE_COLORS[e.event_type] ?? "#374151",
          borderColor: EVENT_TYPE_COLORS[e.event_type] ?? "#374151",
          extendedProps: e,
        })),
    [events],
  );

  const handleDatesSet = (arg: DatesSetInfo) => {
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
    setSubmitting(true);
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
        const body = await res.text();
        throw new Error(body || `Create failed (${res.status})`);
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
        const msg = await res.text();
        throw new Error(msg || `Sync failed (${res.status})`);
      }
      setNotice("Synced event to external calendar.");
      await fetchCalendarData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "External calendar sync failed");
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-rose-900">
            TASK-09B · Career Calendar
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-stone-900">
            Interview &amp; Assessment Calendar
          </h1>
          <p className="mt-1 flex items-center gap-2 text-sm text-stone-600">
            <Globe className="h-4 w-4 text-stone-400" />
            Display timezone: <span className="font-medium text-stone-800">{localTimezone}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter event type"
            value={eventTypeFilter}
            onChange={(e) => setEventTypeFilter(e.target.value)}
            className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-800"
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
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}

      {showCreate && (
        <form
          onSubmit={handleCreateEvent}
          className="grid gap-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:grid-cols-2 lg:grid-cols-3"
        >
          <div className="sm:col-span-2 lg:col-span-1">
            <label className="block text-xs font-medium text-stone-600">Title</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="System Design Interview — Acme"
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-stone-600">Type</label>
            <select
              value={eventType}
              onChange={(e) => setEventType(e.target.value)}
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            >
              <option value="INTERVIEW">Interview</option>
              <option value="ASSESSMENT_DEADLINE">Assessment deadline</option>
              <option value="PREP_BLOCK">Prep block</option>
              <option value="OFFER_DEADLINE">Offer deadline</option>
              <option value="FOLLOW_UP_REMINDER">Follow-up reminder</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-stone-600">Starts at</label>
            <input
              required
              type="datetime-local"
              value={startsAt}
              onChange={(e) => setStartsAt(e.target.value)}
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-stone-600">Ends at</label>
            <input
              required
              type="datetime-local"
              value={endsAt}
              onChange={(e) => setEndsAt(e.target.value)}
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-stone-600">Meeting URL</label>
            <input
              value={meetingUrl}
              onChange={(e) => setMeetingUrl(e.target.value)}
              placeholder="https://meet.google.com/..."
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-stone-600">Location</label>
            <input
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Remote / Office"
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <label className="block text-xs font-medium text-stone-600">Notes</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm"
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
        <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm lg:col-span-2">
          <FullCalendar
            plugins={[dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin]}
            initialView="dayGridMonth"
            headerToolbar={{
              left: "prev,next today",
              center: "title",
              right: "dayGridMonth,timeGridWeek,timeGridDay,listWeek",
            }}
            events={fcEvents}
            editable={true}
            selectable={true}
            datesSet={handleDatesSet}
            eventClick={handleEventClick}
            eventDrop={(arg) => void handleEventDrop(arg)}
            height="auto"
          />
        </div>

        <aside className="space-y-4">
          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-stone-900">
              <CalendarIcon className="h-4 w-4 text-rose-900" />
              Event Details
            </h2>
            {selectedEvent ? (
              <div className="mt-3 space-y-3 text-sm">
                <div>
                  <span className="inline-block rounded-full bg-stone-100 px-2.5 py-0.5 text-xs font-medium text-stone-700">
                    {selectedEvent.event_type}
                  </span>
                  <h3 className="mt-1.5 font-semibold text-stone-900">{selectedEvent.title}</h3>
                  <p className="mt-1 text-xs text-stone-500">
                    {new Date(selectedEvent.starts_at).toLocaleString()} —{" "}
                    {new Date(selectedEvent.ends_at).toLocaleString()}
                  </p>
                  <p className="text-xs text-stone-500">
                    Origin TZ: {selectedEvent.original_timezone} · Status: {selectedEvent.status}
                  </p>
                </div>

                {selectedEvent.location && (
                  <p className="text-xs text-stone-700">Location: {selectedEvent.location}</p>
                )}
                {selectedEvent.meeting_url && (
                  <a
                    href={selectedEvent.meeting_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-rose-900 underline"
                  >
                    Join meeting <ExternalLink className="h-3 w-3" />
                  </a>
                )}
                {selectedEvent.description && (
                  <p className="whitespace-pre-wrap rounded-lg bg-stone-50 p-2.5 text-xs text-stone-700">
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

                <div className="border-t border-stone-200 pt-3">
                  <p className="text-xs font-semibold text-stone-700">External Calendar Sync</p>
                  {connections.length === 0 ? (
                    <p className="mt-1 text-xs text-stone-500">
                      No external calendar connected. Connect Google or Outlook Calendar in
                      Integrations, or export an .ics file above.
                    </p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {connections.map((c) => (
                        <div
                          key={c.id}
                          className="flex items-center justify-between rounded-lg border border-stone-200 px-3 py-2 text-xs"
                        >
                          <div>
                            <p className="font-medium text-stone-800">{c.provider}</p>
                            <p className="text-stone-500">{c.account_email}</p>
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
              <p className="mt-2 text-xs text-stone-500">
                Select any event on the calendar to inspect details, export an .ics invitation,
                reschedule via drag-and-drop, or sync to a connected calendar.
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-stone-900">Calendar Connections</h2>
            {connections.length === 0 ? (
              <p className="mt-2 text-xs text-stone-500">
                Internal Career Calendar is active. External Google / Outlook Calendar sync is
                optional and user-approved.
              </p>
            ) : (
              <ul className="mt-2 space-y-2 text-xs">
                {connections.map((c) => (
                  <li key={c.id} className="flex items-center justify-between text-stone-700">
                    <span>
                      {c.provider} ({c.account_email})
                    </span>
                    <span className="rounded bg-stone-100 px-2 py-0.5 text-[11px]">
                      {c.health_status}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
