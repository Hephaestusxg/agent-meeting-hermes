---
name: meeting
description: Open, join, leave and read back online meetings (Google Meet, Zoom, Teams, Slack huddle, WhatsApp link) through the `meeting` CLI — the host-side helper for agent-meeting's local HTTP API. Use when the user asks to start a meeting, join a call link, hang up, check whether the bot is in a call, or read the minutes of a past meeting.
argument-hint: "open | join <url> | leave | status | notes <id> | list"
allowed-tools: Bash Read
---

Drive agent-meeting from the shell with the `meeting` command. It is a thin
wrapper over the app's local HTTP API (`127.0.0.1`, bearer token read from
`~/.vibeconferencing/local-tokens/<port>.token`). No GUI needed, nothing to
configure: the command finds the running bot by itself.

This skill is for **call control and minutes**. Once the bot is in a call and you
need to *listen and speak* (wait_for_speech, speak, whiteboard…), use the
`vibeconferencing` MCP tools and the bundled `join-call` / `call` skills — if
`mcp_servers.vibeconferencing` is registered in `~/.hermes/config.yaml`.

## When to use

- "开个会" / "start a meeting" / "make a Meet link"  → `meeting open`
- The user pastes a call link ("join this: https://zoom.us/j/…")  → `meeting join <url>`
- "leave the call" / "hang up" / "小安退出会议"  → `meeting leave`
- "are you in a meeting?" / "what's the room?"  → `meeting status`
- "what did we decide in the last meeting?" / "send me the minutes"  → `meeting list`, then `meeting notes <id>`

Don't use it to say things in a call or to read the live conversation turn by turn.

## Step 0: Check the bot is up

Run `meeting status`. It prints `callStatus` (`idle`, `joining`, `in-call`, …) and
the current `roomId`.

- `cannot reach http://127.0.0.1:<port>` → the Agent Meeting app is not running.
  Ask the user to start it; don't retry in a loop.
- `401 unauthorized` → the token file is stale or missing. Ask the user to restart
  the app, or pass `VIBECONF_TOKEN`.
- Several bots running (ports 7865, 7871, …)? The newest *live* token wins. Pin one
  with `--port 7871` or `VIBECONF_BASE_URL=http://127.0.0.1:7871`; `meeting list --bots`
  shows who is where.

## Subcommands

### `meeting open [--no-browser]`

Creates a fresh Google Meet, sends the bot into it, and opens the link in the user's
browser (`--no-browser` when the user is not at this machine). Prints the `room` and
the `url` — **give the url to the user**, that is how they join.

```
$ meeting open
meeting created
room: abc-defg-hij
url: https://meet.google.com/abc-defg-hij
```

Google Meet only; the bot must be signed in to vibeconferencing.com. On failure the
CLI shows the API's `code`/`detail` (exit 1).

### `meeting join <url|meet-code>`

Joins an existing call. Accepts a Meet URL, a bare Meet code (`abc-defg-hij`), or a
Zoom / Teams / Slack huddle / WhatsApp call link. Re-joining the room the bot is
already in is a harmless no-op (`already in call`). The bot waits to be admitted;
tell the user to admit it.

```
$ meeting join https://meet.google.com/abc-defg-hij
joining
room: abc-defg-hij
```

### `meeting leave [room]`

Hangs up. The room defaults to the bot's current one; `meeting leave` while idle
says `not in a call`.

### `meeting status`

Prints `callStatus`, `roomId`, `callId`, `currentMeetUrl`, `mode`, bot names and port.
`--json` gives the raw API response.

### `meeting list [--query Q] [--limit N]`

Lists archived meetings, tab-separated: `id title platform startedAt actions`.
`--query` searches titles, notes, action items, participants and transcripts.
`meeting list --bots` lists running bot instances instead (port, bot name, profile,
call status, room).

### `meeting notes <id> [--format markdown|json|vtt|srt] [--live]`

Prints the minutes of an archived meeting (default markdown: notes, action items,
transcript). `<id>` comes from `meeting list`. If the id is not archived but looks
like a room id of a call in progress, it falls back to that room's live transcript;
`--live` forces the live transcript.

## Conventions

- Exit codes: `0` ok · `1` request failed · `2` usage error · `3` app unreachable.
- `--json` on any subcommand prints the raw API response — use it when you need a
  field the summary doesn't show.
- After `open` or `join`, confirm with `meeting status` a few seconds later: the bot
  may still be in the lobby (`callStatus` not yet `in-call`).
- Summarize minutes for the user instead of pasting the whole transcript; quote the
  action items.
- Never print or log the token file's contents.
