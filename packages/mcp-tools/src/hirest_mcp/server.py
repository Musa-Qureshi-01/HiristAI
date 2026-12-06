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

    return mcp

