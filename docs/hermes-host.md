# Hermes host: the `meeting` CLI

Lets Hermes (the personal assistant) run meetings through agent-meeting's local
HTTP API from a plain shell: open a meeting, join one, leave, check status, read
the minutes. No GUI, no kernel changes.

This is separate from [the Hermes agent backend](hermes.md), where the app
*launches* Hermes inside a call. Here Hermes is the one *calling into* the app.

Files:

| Path | What |
| --- | --- |
| `hosts/hermes/meeting.sh` | the CLI (single bash file, bash 3.2 compatible) |
| `hosts/hermes/install.sh` | copies it to `~/.local/bin/meeting` |
| `hosts/hermes/meeting/SKILL.md` | skill telling the Hermes agent when/how to use it |

## Install

```sh
bash hosts/hermes/install.sh              # → ~/.local/bin/meeting
bash hosts/hermes/install.sh --with-skill # also → ~/.hermes/skills/agent-meeting/meeting/SKILL.md
bash hosts/hermes/install.sh --bin-dir /usr/local/bin
```

`install.sh` never edits `~/.hermes/config.yaml`. It only checks whether
`mcp_servers.vibeconferencing` is registered there and prints a hint if not. The CLI
works without it (it is plain HTTP); the MCP server is only needed for live in-call
tools such as listening and speaking (see [hermes.md](hermes.md)).

Requirements: `bash`, `curl`, and `python3` or `node` (pretty-printing; without
either, raw JSON is printed). The Agent Meeting app must be running.

## How it finds the bot

| Thing | Resolution (first match wins) |
| --- | --- |
| Base URL | `--base-url` → `VIBECONF_BASE_URL` → `--port` → `VIBECONF_PORT` → newest `~/.vibeconferencing/local-tokens/<port>.token` whose bot answers → `http://127.0.0.1:7865` |
| Token | `VIBECONF_TOKEN` → `<token dir>/<port>.token` for the chosen port (dir: `VIBECONF_TOKEN_DIR`, default `~/.vibeconferencing/local-tokens`) |
| Header | `Authorization: Bearer <token>` |

Several bots on one machine (ports 7865, 7871, …) are normal; pin one with `--port`.
`meeting list --bots` shows them (it asks the app directory on `:7864`,
`VIBECONF_SUPERVISOR_URL`).

## The six subcommands

| Command | API call |
| --- | --- |
| `meeting open [--no-browser]` | `POST /api/call/start` `{"openBrowser":…,"spawnAgent":false}` |
| `meeting join <url\|meet-code>` | `POST /api/call/join` `{"url":…}` (a bare Meet code becomes a Meet URL) |
| `meeting leave [room]` | `POST /api/sync/{roomId}` `{"sender":"hermes","role":"bot","meta":{"action":"leave"}}`; the room comes from `GET /api/sync/no-room` when omitted |
| `meeting status` | `GET /api/sync/no-room` |
| `meeting list [--query Q] [--limit N]` | `GET /api/meetings?limit=&q=` (`--bots`: `GET :7864/api/instances`) |
| `meeting notes <id> [--format markdown\|json\|vtt\|srt] [--live]` | `POST /api/meetings/{id}/export`; on 404 for a room id, or with `--live`, `GET /api/sync/{roomId}` (live transcript) |

Global flags: `--json` (raw API response), `--port N`, `--base-url URL`, `-h`.
`VIBECONF_SENDER` changes the sender name used for `leave` (default `hermes`).

Exit codes: `0` ok · `1` request failed (non-2xx, 401) · `2` usage error · `3` app unreachable.

```text
$ meeting open --no-browser
meeting created
room: abc-defg-hij
url: https://meet.google.com/abc-defg-hij

$ meeting status
callStatus: in-call
roomId: abc-defg-hij
...

$ meeting list --query weekly
id	title	platform	startedAt	actions
m-1	Weekly sync	meet	2026-01-01T00:00:00Z	3

$ meeting notes m-1 > weekly.md
```

## Common errors

| Message | Meaning / fix |
| --- | --- |
| `cannot reach http://127.0.0.1:7865 — is the Agent Meeting app running?` | App not started, or the bot is on another port. Start it, or use `--port` / `VIBECONF_BASE_URL`. (exit 3) |
| `401 unauthorized and no token found for port N` | No `N.token` in the token dir. Start the app (it writes the file), or set `VIBECONF_TOKEN`. |
| `401 unauthorized — token for port N was rejected` | Stale token file from a previous run of that port. Restart the app. |
| `HTTP 502 code=… detail=…` on `open` | The website refused to create a Meet (the bot must be signed in to vibeconferencing.com). |
| `HTTP 400 code=bad-url` on `join` | The link is not a supported call link. |
| `not in a call (nothing to leave)` | `leave` with no room while the bot is idle. |
| `HTTP 404 meeting not found` on `notes` | Id is not in the archive. Take ids from `meeting list`. |
| `note: neither python3 nor node found` | Output falls back to raw JSON. |

Never print the token file. Tests use a temporary `HOME` and token dir
(`tests/host-hermes.test.mjs`) and never read `~/.vibeconferencing`.

## Known gaps (kernel not changed)

- 缺口：`/api/meetings`, `/api/meetings/{id}` and `/api/meetings/{id}/export` (used by `list` and `notes`) are served by `electron-app/main.js` behind the bearer gate but are **not documented in `docs/api/openapi.yaml`**. The CLI relies on them as the MCP tools `list_meetings` / `read_meeting` do.
- 缺口：`open` can only create Google Meet calls (`POST /api/call/start`); there is no API to create Zoom/Teams/Slack meetings. `join` accepts those platforms' links.
- 缺口：`status` shows only the coarse bot status (`/api/sync/no-room`); participants and live transcript need a room poll, which `notes --live` covers only as a snapshot (no `wait`, no cursor).
- 缺口：there is no HTTP route to list *live* rooms across instances with their archive ids; a just-finished call's archive id is only known from `meeting list`.
