"""pytest suite for the agent-meeting Hermes plugin (api + tools).

Uses a throwaway HTTP server and a temp token folder — never touches a real
agent-meeting instance or the user's ~/.vibeconferencing.
"""

from __future__ import annotations

import http.server
import json
import os
import threading

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest

import api  # noqa: E402
import tools  # noqa: E402


class Handler(http.server.BaseHTTPRequestHandler):
    seen_auth: list[str] = []
    routes: dict[tuple[str, str], tuple[int, dict]] = {}

    def log_message(self, *a):  # quiet
        pass

    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Handler.seen_auth.append(self.headers.get("Authorization", ""))
        key = ("GET", self.path.split("?")[0])
        code, payload = Handler.routes.get(key, (404, {"error": "not found"}))
        self._send(code, payload)

    def do_POST(self):
        Handler.seen_auth.append(self.headers.get("Authorization", ""))
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        key = ("POST", self.path.split("?")[0])
        code, payload = Handler.routes.get(key, (404, {"error": "not found"}))
        self._send(code, payload)


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    Handler.seen_auth = []
    Handler.routes = {
        ("GET", "/api/sync/no-room"): (200, {"callStatus": "idle", "roomId": None, "mode": "active"}),
        ("POST", "/api/call/start"): (200, {"roomId": "meet-abc", "url": "https://meet.google.com/abc-defg-hij"}),
        ("POST", "/api/call/join"): (200, {"roomId": "meet-abc"}),
        ("POST", "/api/sync/room-1"): (200, {"ok": True}),
        ("GET", "/api/meetings"): (200, {"meetings": [{"id": "m1", "title": "Standup"}]}),
        ("POST", "/api/meetings/m1/export"): (200, {"body": "# Standup notes"}),
        ("POST", "/api/meetings/room-1/export"): (404, {"error": "not archived"}),
        ("GET", "/api/sync/room-1"): (200, {"transcript": {"entries": [{"timestamp": "00:01", "participantName": "Ana", "text": "hi"}]}}),
    }
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    tokens = tmp_path / "tokens"
    tokens.mkdir()
    (tokens / f"{port}.token").write_text("sekret\n")
    for var in ("VIBECONF_BASE_URL", "VIBECONF_PORT", "VIBECONF_TOKEN", "VIBECONF_SENDER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("VIBECONF_TOKEN_DIR", str(tokens))
    monkeypatch.setenv("VIBECONF_BASE_URL", f"http://127.0.0.1:{port}")
    yield port, tokens
    srv.shutdown()
    srv.server_close()


def test_normalize_join_target():
    assert api.normalize_join_target("abc-defg-hij") == "https://meet.google.com/abc-defg-hij"
    assert api.normalize_join_target("https://zoom.us/j/123") == "https://zoom.us/j/123"
    with pytest.raises(api.MeetingError):
        api.normalize_join_target("hello world")


def test_token_discovery(tmp_path, monkeypatch):
    d = tmp_path / "tk"
    d.mkdir()
    old = d / "7865.token"
    new = d / "7871.token"
    old.write_text("a")
    new.write_text("b")
    os.utime(old, (1, 1))
    monkeypatch.setenv("VIBECONF_TOKEN_DIR", str(d))
    monkeypatch.delenv("VIBECONF_TOKEN", raising=False)
    assert api.token_ports() == ["7871", "7865"]
    assert api.read_token("7865") == "a"
    assert api.read_token("0000") is None


def test_pinned_base_url_wins(monkeypatch):
    monkeypatch.setenv("VIBECONF_BASE_URL", "http://127.0.0.1:9999/")
    assert api.resolve_base_url() == "http://127.0.0.1:9999"
    monkeypatch.delenv("VIBECONF_BASE_URL")
    monkeypatch.setenv("VIBECONF_PORT", "9998")
    assert api.resolve_base_url() == "http://127.0.0.1:9998"


def test_bearer_token_is_sent(fake):
    port, _ = fake
    st = api.status()
    assert st["callStatus"] == "idle"
    assert Handler.seen_auth[-1] == "Bearer sekret"


def test_open_join_leave(fake):
    open_res = api.open_meeting(open_browser=False)
    assert open_res["roomId"] == "meet-abc"
    assert api.join("abc-defg-hij")["roomId"] == "meet-abc"
    assert api.leave("room-1") == {"ok": True}


def test_leave_without_room_is_input_error(fake):
    with pytest.raises(api.MeetingError) as e:
        api.leave()
    assert e.value.kind == "input"


def test_notes_export_and_live_fallback(fake):
    res = api.notes("m1")
    assert res["body"] == "# Standup notes"
    live = api.notes("room-1")  # 404 on export -> live transcript
    assert live["transcript"]["entries"][0]["participantName"] == "Ana"


def test_tools_ok_and_error_shapes(fake):
    out = json.loads(tools.handle_meeting_status({}))
    assert out["ok"] is True and out["callStatus"] == "idle"
    out = json.loads(tools.handle_meeting_notes({"id": "m1"}))
    assert out["ok"] is True and out["body"] == "# Standup notes"
    bad = json.loads(tools.handle_meeting_join({"url": "nope"}))
    assert bad["ok"] is False and bad["kind"] == "input"


def test_unreachable_is_reported(fake):
    _, _ = fake
    api.os.environ["VIBECONF_BASE_URL"] = "http://127.0.0.1:9"  # nothing listens
    try:
        out = json.loads(tools.handle_meeting_status({}))
    finally:
        api.os.environ.pop("VIBECONF_BASE_URL", None)
    assert out["ok"] is False and out["kind"] == "unreachable"
