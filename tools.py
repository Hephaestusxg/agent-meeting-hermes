"""Agent-facing tools for the agent-meeting plugin.

  meeting_status   what the bot is doing right now (callStatus, roomId, mode)
  meeting_open     create a Google Meet and bring the bot in
  meeting_join     join an existing call URL (or bare Meet code)
  meeting_leave    hang up (defaults to the bot's current room)
  meeting_list     list archived meetings (searchable)
  meeting_notes    minutes of an archived meeting (markdown/json/vtt/srt)

Every handler returns a JSON string. Errors come back as {"ok": false, "error": ...}
so the agent can read the message and act on it.
"""

from __future__ import annotations

import json
from typing import Any

try:
    from . import api
except ImportError:  # pytest imports the folder as a plain module
    import api

_STR = {"type": "string"}


def _schema(name: str, description: str, properties: dict[str, Any], required=None) -> dict[str, Any]:
    params: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        params["required"] = required
    params["additionalProperties"] = False
    return {"name": name, "description": description, "parameters": params}


def _out(obj: Any, **extra: Any) -> str:
    if isinstance(obj, dict):
        payload = {"ok": True, **extra, **obj}
    else:
        payload = {"ok": True, **extra, "data": obj}
    return json.dumps(payload, ensure_ascii=False)


def _err(e: Exception) -> str:
    kind = getattr(e, "kind", "error")
    status = getattr(e, "status", None)
    return json.dumps({"ok": False, "error": str(e), "kind": kind, "status": status}, ensure_ascii=False)


MEETING_STATUS_SCHEMA = _schema(
    "meeting_status",
    "Call status of the agent-meeting bot: callStatus (idle/joining/in-call), roomId, "
    "currentMeetUrl, mode, bot name, local server port. Call this first to see whether the "
    "app is reachable and whether the bot is already in a call.",
    {},
)

MEETING_OPEN_SCHEMA = _schema(
    "meeting_open",
    "Create a Google Meet room through the agent-meeting app and bring the bot into it. "
    "Returns roomId and the join URL. Only use when the user asks to start/open a meeting.",
    {"open_browser": {"type": "boolean", "description": "Open the meeting URL in the browser too (default true)."}},
)

MEETING_JOIN_SCHEMA = _schema(
    "meeting_join",
    "Join an existing call with the agent-meeting bot. Accepts a full Meet/Zoom/Teams/Slack/"
    "WhatsApp URL or a bare Google Meet code (abc-defg-hij).",
    {"url": {"type": "string", "description": "Call URL or Google Meet code. Required."}},
    required=["url"],
)

MEETING_LEAVE_SCHEMA = _schema(
    "meeting_leave",
    "Make the agent-meeting bot leave the call in room `room` (default: the bot's current room).",
    {"room": {"type": "string", "description": "Room id. Optional — omit to leave the current call."}},
)

MEETING_LIST_SCHEMA = _schema(
    "meeting_list",
    "List archived meetings (newest first) from the local agent-meeting archive, optionally "
    "filtered by a query (BM25 keyword search).",
    {"query": {"type": "string", "description": "Optional search text (ASCII + CJK)."},
     "limit": {"type": "integer", "description": "Max meetings to return (default 25)."}},
)

MEETING_NOTES_SCHEMA = _schema(
    "meeting_notes",
    "Read the minutes of an archived meeting by id (markdown by default; json|vtt|srt also "
    "work). For a room still in progress, pass live=true to read the live transcript instead.",
    {"id": {"type": "string", "description": "Meeting id (from meeting_list) or live room id. Required."},
     "format": {"type": "string", "description": "markdown|json|vtt|srt (default markdown)."},
     "live": {"type": "boolean", "description": "Read the live room transcript (GET /api/sync/<id>)."}},
    required=["id"],
)


def handle_meeting_status(args: dict[str, Any], **_kw) -> str:
    try:
        return _out(api.status())
    except Exception as e:
        return _err(e)


def handle_meeting_open(args: dict[str, Any], **_kw) -> str:
    try:
        open_browser = args.get("open_browser", True)
        return _out(api.open_meeting(open_browser=bool(open_browser)))
    except Exception as e:
        return _err(e)


def handle_meeting_join(args: dict[str, Any], **_kw) -> str:
    try:
        return _out(api.join(str(args.get("url") or "")))
    except Exception as e:
        return _err(e)


def handle_meeting_leave(args: dict[str, Any], **_kw) -> str:
    try:
        return _out(api.leave(args.get("room") or None))
    except Exception as e:
        return _err(e)


def handle_meeting_list(args: dict[str, Any], **_kw) -> str:
    try:
        limit = int(args.get("limit") or 25)
        return _out(api.list_meetings(query=args.get("query") or None, limit=limit))
    except Exception as e:
        return _err(e)


def handle_meeting_notes(args: dict[str, Any], **_kw) -> str:
    try:
        res = api.notes(str(args.get("id") or ""),
                        fmt=str(args.get("format") or "markdown"),
                        live=bool(args.get("live")))
        if isinstance(res, dict) and "body" in res:
            return _out({"body": res.get("body")}, id=args.get("id"), format=args.get("format") or "markdown")
        return _out(res)
    except Exception as e:
        return _err(e)


TOOLS = (
    ("meeting_status", MEETING_STATUS_SCHEMA, handle_meeting_status, "📞"),
    ("meeting_open", MEETING_OPEN_SCHEMA, handle_meeting_open, "🆕"),
    ("meeting_join", MEETING_JOIN_SCHEMA, handle_meeting_join, "🔗"),
    ("meeting_leave", MEETING_LEAVE_SCHEMA, handle_meeting_leave, "👋"),
    ("meeting_list", MEETING_LIST_SCHEMA, handle_meeting_list, "🗂️"),
    ("meeting_notes", MEETING_NOTES_SCHEMA, handle_meeting_notes, "📝"),
)
