Adds `plugin-catalog/agent-meeting.yaml` for **agent-meeting** (community tier, owner submission: I own the plugin repo).

## What it does

Drives the [agent-meeting](https://github.com/Hephaestusxg/agent-meeting) desktop app — a local-first meeting runtime for AI agents (Google Meet / Zoom / Teams / Slack / WhatsApp / Telegram / Twilio) — from Hermes through the app's local HTTP API:

| tool | what it does |
| --- | --- |
| `meeting_open` | create a Meet room and bring the bot in |
| `meeting_join` | join a call URL or a bare Meet code (`abc-defg-hij`) |
| `meeting_leave` | hang up (defaults to the bot's current room) |
| `meeting_status` | callStatus / roomId / mode / local server port |
| `meeting_list` | list / BM25-search archived meetings |
| `meeting_notes` | minutes of an archived meeting (markdown/json/vtt/srt), or the live transcript of a room in progress |

Ships a `meeting` skill and a `meeting` shell CLI over the same API. Once the bot is in a call, agent-meeting's own MCP server (`mcp_servers.vibeconferencing`) handles listening and speaking.

## Surfaces used

- Legacy `register(ctx)`: 6 tools, toolset `agent_meeting`; `config_schema` (`base_url`, `sender`).
- No hooks, no middleware, no Python dependencies, no `requires_env`.
- SDK migration (`hermes_sdk`) is planned before the 2027-01-31 deadline.

## Disclosure (rule 13)

- **Network**: HTTP to the app on localhost only (default `http://127.0.0.1:7865`, or a `base_url` the user sets). No external network calls.
- **Credentials**: reads the bearer token the app writes to `~/.vibeconferencing/local-tokens/<port>.token`; no API keys, no other credential stores.
- **Prerequisite**: the agent-meeting desktop app must be installed and running on the same machine; `meeting_status` reports clearly when it is unreachable.
- **Processes**: the plugin itself runs no shell commands. The optional `install.sh` (run by hand) copies the `meeting` CLI to `~/.local/bin/meeting` and the skill to `~/.hermes/skills/agent-meeting/meeting/`, and never edits `~/.hermes/config.yaml`.

## Validation at the pinned sha (`38987e4d`)

- `hermes plugins validate` (clean checkout): **15/15 checks pass**, security scan **safe**.
- `pytest tests/test_api.py` → 9 passed (throwaway HTTP server + temp token dir).
- `node --test tests/host-hermes.test.mjs` → 25 passed.
- Capabilities in the entry match `plugin.yaml` (`provides_tools`: meeting_status, meeting_open, meeting_join, meeting_leave, meeting_list, meeting_notes).
