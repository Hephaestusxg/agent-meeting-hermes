"""agent-meeting plugin — drive the agent-meeting desktop app from Hermes.

Registers six tools (meeting_status / open / join / leave / list / notes) that talk to
the app's local HTTP API (127.0.0.1:7865, bearer token from
~/.vibeconferencing/local-tokens). The shell `meeting` CLI and the meeting skill in
skills/meeting/SKILL.md wrap the same API; once the bot is in a call, agent-meeting's
own MCP server (mcp_servers.vibeconferencing) handles listening and speaking.
"""

from __future__ import annotations

import logging

try:
    from .tools import TOOLS
except ImportError:  # imported as a top-level module (pytest / ad-hoc)
    from tools import TOOLS

logger = logging.getLogger(__name__)


def register(ctx) -> None:
    """Register tools (called once by the Hermes plugin loader)."""
    for name, schema, handler, emoji in TOOLS:
        ctx.register_tool(name=name, toolset="agent_meeting", schema=schema, handler=handler,
                          emoji=emoji)
    logger.info("agent-meeting plugin: registered %d tools", len(TOOLS))
