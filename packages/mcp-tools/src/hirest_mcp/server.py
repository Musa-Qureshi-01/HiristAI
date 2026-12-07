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

    return mcp

