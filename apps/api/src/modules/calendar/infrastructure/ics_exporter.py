"""RFC 5545 ICS exporter and bounded safe invitation parser using icalendar."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event


def export_career_event_ics(
    *,
    event_id: str,
    title: str,
    starts_at: datetime,
    ends_at: datetime,
    timezone_name: str = "UTC",
    all_day: bool = False,
    description: str = "",
    location: str = "",
    meeting_url: str = "",
    sequence: int = 1,
) -> bytes:
    """Serialize a HiristAI CareerEvent to a valid RFC 5545 .ics document."""
    cal = Calendar()
    cal.add("prodid", "-//HiristAI//Career Calendar//EN")
    cal.add("version", "2.0")
    cal.add("method", "PUBLISH")

    ev = Event()
    ev.add("uid", f"hirist-{event_id}@hiristai.com")
    ev.add("dtstamp", datetime.now(UTC))
    ev.add("summary", title)
    ev.add("sequence", max(0, sequence - 1))

    if all_day:
        ev.add("dtstart", starts_at.date() if isinstance(starts_at, datetime) else starts_at)
        ev.add("dtend", ends_at.date() if isinstance(ends_at, datetime) else ends_at)
    else:
        tz = ZoneInfo(timezone_name or "UTC")
        ev.add("dtstart", starts_at.astimezone(tz))
        ev.add("dtend", ends_at.astimezone(tz))

    desc_parts = [p for p in [description.strip(), f"Meeting URL: {meeting_url}" if meeting_url else ""] if p]
    if desc_parts:
        ev.add("description", "\n\n".join(desc_parts))
    if location:
        ev.add("location", location)
    if meeting_url:
        ev.add("url", meeting_url)

    cal.add_component(ev)
    return cal.to_ical()


def parse_ics_invitation_safe(raw_bytes: bytes, *, max_bytes: int = 256_000) -> list[dict]:
    """Parse an explicitly permitted ICS invitation safely without executing content."""
    if len(raw_bytes) > max_bytes:
        raise ValueError("ICS attachment exceeds maximum permitted size.")
    cal = Calendar.from_ical(raw_bytes)
    events: list[dict] = []
    for comp in cal.walk("VEVENT"):
        dtstart = comp.get("dtstart").dt if comp.get("dtstart") else None
        dtend = comp.get("dtend").dt if comp.get("dtend") else None
        is_all_day = isinstance(dtstart, date) and not isinstance(dtstart, datetime)
        events.append(
            {
                "uid": str(comp.get("uid") or ""),
                "summary": str(comp.get("summary") or "")[:255],
                "starts_at": dtstart.isoformat() if dtstart else None,
                "ends_at": dtend.isoformat() if dtend else None,
                "all_day": is_all_day,
                "location": str(comp.get("location") or "")[:255],
                "sequence": int(comp.get("sequence") or 0),
                "status": str(comp.get("status") or "CONFIRMED"),
            }
        )
    return events
