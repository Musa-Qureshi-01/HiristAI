"""Calendar provider adapters (Google Calendar & Microsoft Graph Calendar)."""

from .google_calendar import (
    GOOGLE_CALENDAR_APP_SCOPE,
    GOOGLE_CALENDAR_READ_SCOPE,
    GoogleCalendarAdapter,
)
from .microsoft_calendar import (
    MICROSOFT_CALENDAR_READ_SCOPE,
    MICROSOFT_CALENDAR_WRITE_SCOPE,
    MicrosoftCalendarAdapter,
)

__all__ = [
    "GOOGLE_CALENDAR_APP_SCOPE",
    "GOOGLE_CALENDAR_READ_SCOPE",
    "MICROSOFT_CALENDAR_READ_SCOPE",
    "MICROSOFT_CALENDAR_WRITE_SCOPE",
    "GoogleCalendarAdapter",
    "MicrosoftCalendarAdapter",
]
