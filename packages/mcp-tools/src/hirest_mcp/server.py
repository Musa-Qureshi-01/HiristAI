"""Internal FastMCP server built on the official modelcontextprotocol/python-sdk."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .tools import RecruitmentMCPTools


def create_mcp_server(tools: RecruitmentMCPTools) -> FastMCP:
    """Create an internal-only FastMCP server exposing the 5 authorized recruitment tools."""
    mcp = FastMCP("hirist-recruitment-tools")

    @mcp.tool()
    def search_recruitment_emails(
        clerk_id: str, query: str = "", category: str | None = None, limit: int = 20
    ) -> dict:
        """Search ingested recruitment messages for the authenticated candidate."""
        return tools.search_recruitment_emails(
            clerk_id=clerk_id, query=query, category=category, limit=limit
        )

    @mcp.tool()
    def get_recruitment_message(clerk_id: str, message_id: str) -> dict:
        """Fetch sanitized details and extracted links for one recruitment message."""
        return tools.get_recruitment_message(clerk_id=clerk_id, message_id=message_id)

    @mcp.tool()
    def get_application_responses(clerk_id: str, application_id: str) -> dict:
        """List classified employer responses linked to a candidate application."""
        return tools.get_application_responses(clerk_id=clerk_id, application_id=application_id)

    @mcp.tool()
    def list_unresolved_responses(clerk_id: str, limit: int = 20) -> dict:
        """List employer responses awaiting candidate review or application linking."""
        return tools.list_unresolved_responses(clerk_id=clerk_id, limit=limit)

    @mcp.tool()
    def get_integration_health(clerk_id: str) -> dict:
        """Inspect connected mailbox integration health without exposing tokens."""
        return tools.get_integration_health(clerk_id=clerk_id)

    @mcp.tool()
    def list_tracked_applications(clerk_id: str, stage: str | None = None, limit: int = 30) -> dict:
        """List tracked applications and recruitment stages for the candidate."""
        return tools.list_tracked_applications(clerk_id=clerk_id, stage=stage, limit=limit)

    @mcp.tool()
    def get_application_outcome(clerk_id: str, tracking_id: str) -> dict:
        """Get the current recruitment outcome stage for a tracked application."""
        return tools.get_application_outcome(clerk_id=clerk_id, tracking_id=tracking_id)

    @mcp.tool()
    def get_application_timeline(clerk_id: str, tracking_id: str) -> dict:
        """Get chronological recruitment and execution activity for a tracked application."""
        return tools.get_application_timeline(clerk_id=clerk_id, tracking_id=tracking_id)

    @mcp.tool()
    def list_upcoming_interviews(clerk_id: str) -> dict:
        """List scheduled and proposed interview rounds."""
        return tools.list_upcoming_interviews(clerk_id=clerk_id)

    @mcp.tool()
    def list_pending_assessments(clerk_id: str) -> dict:
        """List pending and in-progress employer assessments."""
        return tools.list_pending_assessments(clerk_id=clerk_id)

    @mcp.tool()
    def list_career_events(clerk_id: str) -> dict:
        """List internal career calendar events."""
        return tools.list_career_events(clerk_id=clerk_id)

    @mcp.tool()
    def get_calendar_connection_health(clerk_id: str) -> dict:
        """Check calendar connection health without exposing OAuth tokens."""
        return tools.get_calendar_connection_health(clerk_id=clerk_id)

    @mcp.tool()
    def propose_calendar_event(
        clerk_id: str, title: str, starts_at: str, ends_at: str, timezone_name: str = "UTC"
    ) -> dict:
        """Create an internal career calendar proposal (never directly writes to external calendars)."""
        return tools.propose_calendar_event(
            clerk_id=clerk_id,
            title=title,
            starts_at=starts_at,
            ends_at=ends_at,
            timezone_name=timezone_name,
        )

    @mcp.tool()
    def propose_event_reschedule(clerk_id: str, event_id: str, starts_at: str, ends_at: str) -> dict:
        """Propose a reschedule on an internal career event."""
        return tools.propose_event_reschedule(
            clerk_id=clerk_id, event_id=event_id, starts_at=starts_at, ends_at=ends_at
        )

    @mcp.tool()
    def list_unread_notifications(clerk_id: str, limit: int = 20) -> dict:
        """List unread candidate notifications."""
        return tools.list_unread_notifications(clerk_id=clerk_id, limit=limit)

    @mcp.tool()
    def get_notification_summary(clerk_id: str) -> dict:
        """Return unread count and digest preference summary."""
        return tools.get_notification_summary(clerk_id=clerk_id)

    @mcp.tool()
    def list_job_alerts(clerk_id: str) -> dict:
        """List configured job alerts for the candidate."""
        return tools.list_job_alerts(clerk_id=clerk_id)

    @mcp.tool()
    def get_job_alert_matches(clerk_id: str, alert_id: str) -> dict:
        """List matched jobs for a specific job alert."""
        return tools.get_job_alert_matches(clerk_id=clerk_id, alert_id=alert_id)

    @mcp.tool()
    def list_followups_due(clerk_id: str) -> dict:
        """List due application follow-ups."""
        return tools.list_followups_due(clerk_id=clerk_id)

    @mcp.tool()
    def get_followup_context(clerk_id: str, followup_id: str) -> dict:
        """Retrieve application context and draft status for a follow-up."""
        return tools.get_followup_context(clerk_id=clerk_id, followup_id=followup_id)

    @mcp.tool()
    def draft_application_followup(clerk_id: str, followup_id: str, extra_context: str = "") -> dict:
        """Generate a grounded follow-up draft (never sends email)."""
        return tools.draft_application_followup(
            clerk_id=clerk_id, followup_id=followup_id, extra_context=extra_context
        )

    @mcp.tool()
    def list_upcoming_deadlines(clerk_id: str) -> dict:
        """List upcoming interview and assessment deadlines."""
        return tools.list_upcoming_deadlines(clerk_id=clerk_id)

    @mcp.tool()
    def list_scheduled_reminders(clerk_id: str) -> dict:
        """List pending scheduled reminders."""
        return tools.list_scheduled_reminders(clerk_id=clerk_id)

    @mcp.tool()
    def propose_job_alert(
        clerk_id: str, name: str, target_titles: list[str] | None = None, frequency: str = "daily"
    ) -> dict:
        """Propose a validated job alert configuration without activating it."""
        return tools.propose_job_alert(
            clerk_id=clerk_id, name=name, target_titles=target_titles, frequency=frequency
        )

    @mcp.tool()
    def propose_reminder(clerk_id: str, title: str, due_at: str) -> dict:
        """Propose a reminder without persisting until confirmed."""
        return tools.propose_reminder(clerk_id=clerk_id, title=title, due_at=due_at)

    @mcp.tool()
    def get_career_overview(clerk_id: str, window: str = "30d") -> dict:
        """Get candidate career analytics overview KPIs for a window."""
        return tools.get_career_overview(clerk_id=clerk_id, window=window)

    @mcp.tool()
    def get_application_analytics(
        clerk_id: str,
        window: str = "30d",
        source: str | None = None,
        employer: str | None = None,
        role: str | None = None,
        outcome_stage: str | None = None,
    ) -> dict:
        """Get filtered application overview and funnel analytics."""
        return tools.get_application_analytics(
            clerk_id=clerk_id,
            window=window,
            source=source,
            employer=employer,
            role=role,
            outcome_stage=outcome_stage,
        )

    @mcp.tool()
    def get_application_funnel(clerk_id: str, window: str = "30d") -> dict:
        """Get distinct-application conversion funnel across hiring stages."""
        return tools.get_application_funnel(clerk_id=clerk_id, window=window)

    @mcp.tool()
    def get_response_statistics(clerk_id: str, window: str = "30d") -> dict:
        """Get employer response breakdown separating automated acknowledgements from substantive replies."""
        return tools.get_response_statistics(clerk_id=clerk_id, window=window)

    @mcp.tool()
    def get_source_performance(clerk_id: str, window: str = "30d") -> dict:
        """Get application and outcome performance grouped by job source."""
        return tools.get_source_performance(clerk_id=clerk_id, window=window)

    @mcp.tool()
    def get_resume_version_insights(clerk_id: str, window: str = "all") -> dict:
        """Get resume version effectiveness tied to submission-time resume_version_id."""
        return tools.get_resume_version_insights(clerk_id=clerk_id, window=window)

    @mcp.tool()
    def get_skill_gap_summary(clerk_id: str) -> dict:
        """Get deduplicated skill demand, candidate coverage, and missing skill gaps."""
        return tools.get_skill_gap_summary(clerk_id=clerk_id)

    @mcp.tool()
    def get_career_activity(clerk_id: str, window: str = "30d") -> dict:
        """Get time-series application, response, and interview activity."""
        return tools.get_career_activity(clerk_id=clerk_id, window=window)

    @mcp.tool()
    def get_career_insights(clerk_id: str, window: str = "30d", refresh: bool = False) -> dict:
        """Get grounded AI or deterministic career analytics summary."""
        return tools.get_career_insights(clerk_id=clerk_id, window=window, refresh=refresh)

    return mcp

