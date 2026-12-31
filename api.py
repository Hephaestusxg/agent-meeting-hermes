"""Local HTTP client for the agent-meeting desktop app.

Zero dependencies (stdlib only). Mirrors the shell `meeting` CLI:

    VIBECONF_BASE_URL / VIBECONF_PORT   pin a specific bot instance
    VIBECONF_TOKEN                      explicit bearer token
    VIBECONF_TOKEN_DIR                  token folder (default ~/.vibeconferencing/local-tokens)
    VIBECONF_SUPERVISOR_URL             app directory (default http://127.0.0.1:7864)

The app writes one `<port>.token` file per running bot instance; the newest live
one wins when nothing is pinned.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_PORT = 7865
DEFAULT_SUPERVISOR = "http://127.0.0.1:7864"
_MEET_CODE_RE = re.compile(r"^[a-z]{3}-[a-z]{4}-[a-z]{3}$")


class MeetingError(RuntimeError):
    """A user-actionable failure talking to the agent-meeting app."""

    def __init__(self, message: str, *, kind: str = "error", status: int | None = None):
        super().__init__(message)
        self.kind = kind          # unreachable | unauthorized | http | input | not_found
        self.status = status


def plugin_setting(key: str) -> str:
    """A string setting from the active profile's plugins.entries.agent-meeting.settings."""
    try:
        from hermes_cli.config import load_config_readonly
        v = load_config_readonly()
        for part in ("plugins", "entries", "agent-meeting", "settings", key):
            if not isinstance(v, dict):
                return ""
            v = v.get(part)
        return v.strip() if isinstance(v, str) else ""
    except Exception:
        return ""


# ------------------------------------------------------------------ discovery
def token_dir() -> str:
    return os.environ.get("VIBECONF_TOKEN_DIR") or os.path.expanduser("~/.vibeconferencing/local-tokens")


def token_ports() -> list[str]:
    """Ports that have a token file, newest first."""
    try:
        names = [n for n in os.listdir(token_dir()) if n.endswith(".token")]
    except OSError:
        return []
    files = []
    for n in names:
        p = os.path.join(token_dir(), n)
        try:
            files.append((os.path.getmtime(p), n[:-6]))
        except OSError:
            continue
    files.sort(reverse=True)
    return [port for _, port in files]


def read_token(port: str | None) -> str | None:
    env = os.environ.get("VIBECONF_TOKEN")
    if env:
        return env
    if not port:
        return None
    try:
        with open(os.path.join(token_dir(), f"{port}.token"), "r", encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def _pinned_base_url() -> str | None:
    base = os.environ.get("VIBECONF_BASE_URL") or plugin_setting("base_url")
    if base:
        return base.rstrip("/")
    port = os.environ.get("VIBECONF_PORT")
    if port:
        return f"http://127.0.0.1:{port}"
    return None


def _ping(base: str) -> bool:
    try:
        with urllib.request.urlopen(base + "/api/sync/no-room", timeout=1.0) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


def resolve_base_url() -> str:
    """Pinned URL, else newest live instance, else newest token port, else 7865."""
    pinned = _pinned_base_url()
    if pinned:
        return pinned
    ports = token_ports()
    for p in ports:
        base = f"http://127.0.0.1:{p}"
        if _ping(base):
            return base
    if ports:
        return f"http://127.0.0.1:{ports[0]}"
    return f"http://127.0.0.1:{DEFAULT_PORT}"


def _port_of(base: str) -> str | None:
    try:
        u = urllib.parse.urlparse(base)
        return str(u.port) if u.port else None
    except ValueError:
        return None


# ----------------------------------------------------------------------- http
def _request(method: str, base: str, path: str, body: dict | None = None,
             timeout: float = 30.0) -> tuple[int, Any]:
    url = base + path
    data = None
    headers = {}
    if method != "GET":
        data = json.dumps(body or {}).encode("utf-8")
        headers["Content-Type"] = "application/json"
    token = read_token(_port_of(base))
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        status = e.code
        if status == 401:
            tok = "a token was rejected (stale?)" if token else f"no token file for port {_port_of(base)}"
            raise MeetingError(f"401 unauthorized — {tok}; restart the app or set VIBECONF_TOKEN",
                               kind="unauthorized", status=401)
        try:
            err = json.loads(raw)
            why = " ".join(str(err.get(k)) for k in ("code", "error", "detail") if err.get(k))
        except Exception:
            why = raw[:200]
        raise MeetingError(f"HTTP {status} {why}".strip(), kind="http", status=status)
    except urllib.error.URLError as e:
        raise MeetingError(
            f"cannot reach {base} — is the agent-meeting app running? ({e.reason})",
            kind="unreachable")
    try:
        return status, json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return status, raw


def _call(method: str, path: str, body: dict | None = None, base: str | None = None) -> Any:
    return _request(method, base or resolve_base_url(), path, body)[1]


# ------------------------------------------------------------------- commands
def normalize_join_target(target: str) -> str:
    """Accept a full http(s) URL or a bare Google Meet code (abc-defg-hij)."""
    t = (target or "").strip()
    if not t:
        raise MeetingError("join needs a URL or a Meet code", kind="input")
    if re.match(r"^https?://", t, re.I):
        return t
    if _MEET_CODE_RE.match(t.lower()):
        return f"https://meet.google.com/{t.lower()}"
    raise MeetingError(f"not a call URL or Meet code: {target}", kind="input")


def status() -> dict:
    return _call("GET", "/api/sync/no-room")


def open_meeting(open_browser: bool = True) -> dict:
    return _call("POST", "/api/call/start", {"openBrowser": bool(open_browser), "spawnAgent": False})


def join(url: str) -> dict:
    return _call("POST", "/api/call/join", {"url": normalize_join_target(url)})


def current_room() -> str | None:
    return (status() or {}).get("roomId") or None


def leave(room: str | None = None) -> dict:
    room = room or current_room()
    if not room:
        raise MeetingError("not in a call (nothing to leave)", kind="input")
    if not re.match(r"^[a-z0-9-]+$", room):
        raise MeetingError(f"invalid room id: {room}", kind="input")
    sender = os.environ.get("VIBECONF_SENDER") or plugin_setting("sender") or "hermes"
    return _call("POST", f"/api/sync/{room}",
                 {"sender": sender, "role": "bot", "meta": {"action": "leave"}})


def list_meetings(query: str | None = None, limit: int = 25) -> dict:
    qs = f"limit={int(limit)}"
    if query:
        qs += "&q=" + urllib.parse.quote(query)
    return _call("GET", f"/api/meetings?{qs}")


def notes(meeting_id: str, fmt: str = "markdown", live: bool = False) -> dict:
    """Archived meeting minutes via export; falls back to the live room transcript."""
    if fmt not in {"markdown", "md", "json", "vtt", "srt"}:
        raise MeetingError(f"unknown format: {fmt} (markdown|json|vtt|srt)", kind="input")
    if not live:
        try:
            return _call("POST", f"/api/meetings/{urllib.parse.quote(meeting_id)}/export",
                         {"format": fmt})
        except MeetingError as e:
            not_found = e.status == 404
            if not (not_found and re.match(r"^[a-z0-9-]+$", meeting_id or "")):
                if not_found:
                    raise MeetingError(f"no archived meeting '{meeting_id}' (see meeting_list)",
                                       kind="not_found", status=404)
                raise
    if not re.match(r"^[a-z0-9-]+$", meeting_id or ""):
        raise MeetingError(f"invalid room id: {meeting_id}", kind="input")
    return _call("GET", f"/api/sync/{urllib.parse.quote(meeting_id)}")


def list_bots() -> dict:
    sup = (os.environ.get("VIBECONF_SUPERVISOR_URL") or DEFAULT_SUPERVISOR).rstrip("/")
    return _request("GET", sup, "/api/instances")[1]
