# agent-meeting-hermes

Hermes Agent host integration for **[agent-meeting](https://github.com/Hephaestusxg/agent-meeting)** —
let Hermes (or 小安) open, join, and read back meetings through the app's local HTTP API.

This repository is the **Hermes-side fork** of the project: it holds everything Hermes
needs (a `meeting` skill, the `meeting` CLI, the installer) and stays thin — the meeting
runtime itself lives in agent-meeting. The Orca-side integration lives in
[agent-meeting-orca](https://github.com/Hephaestusxg/agent-meeting-orca).

## What you get

- `meeting open | join <url> | leave | status | notes <id> | list` — call control and minutes
  from the shell, no GUI needed. Talks to `http://127.0.0.1:7865` (bearer token from
  `~/.vibeconferencing/local-tokens/<port>.token`).
- `skills/meeting/SKILL.md` — teaches a Hermes agent when and how to use it
  ("开个会" / "open a meeting", "join this link", "send me the minutes").
- For live listening / speaking inside a call, agent-meeting's MCP server
  (`mcp_servers.vibeconferencing`, 63 tools) and its 5 bundled skills (installed by
  agent-meeting itself when the agent backend is Hermes) take over.

## Install

```sh
git clone https://github.com/Hephaestusxg/agent-meeting-hermes.git
cd agent-meeting-hermes
bash install.sh --with-skill        # copies bin/meeting -> ~/.local/bin/meeting and the skill
```

`install.sh` never edits `~/.hermes/config.yaml`; it only checks whether
`mcp_servers.vibeconferencing` is registered and tells you what to do if not
(agent-meeting → App Settings → Agent backend → Hermes Agent registers it).

## Requirements

- agent-meeting desktop app running (from source or the built app)
- Hermes Agent (`hermes` CLI) for the skill; plain shell works for the CLI alone

## Tests

```sh
node --test tests/host-hermes.test.mjs
```


## Hermes plugin (this repo is one)

`plugin.yaml` + `__init__.py` + `tools.py` + `api.py` turn this repo into a Hermes plugin
(`manifest_version: 2`, `kind: standalone`, requires Hermes >= 0.21.6, no Python deps):

| tool | what it does |
| --- | --- |
| `meeting_status` | bot callStatus / roomId / mode / port (also tells you whether the app is reachable) |
| `meeting_open` | create a Meet room and bring the bot in |
| `meeting_join` | join a call URL or bare Meet code (`abc-defg-hij`) |
| `meeting_leave` | hang up (defaults to the bot's current room) |
| `meeting_list` | list / BM25-search archived meetings |
| `meeting_notes` | minutes of an archived meeting (markdown/json/vtt/srt), or `live: true` for the live transcript |

Install: `hermes plugins install Hephaestusxg/agent-meeting-hermes` (or from a local clone).
Settings live under `plugins.entries.agent-meeting.settings` (`base_url`, `sender`); the
`VIBECONF_*` env vars keep working.

Local verification (2026-12-31):

```text
hermes plugins validate .           → ok: manifest, fields, requires_hermes, config schema,
                                      loadable, capability probe (register() ran), declared tools
python -m pytest tests/test_api.py  → 9 passed  (throwaway HTTP server + temp token dir)
node --test tests/host-hermes.test.mjs (shell CLI tests)
```

## Status / upstream

Early host adapter extracted from agent-meeting Wave K1. Next step: package as a Hermes
plugin (`plugin.yaml` + `__init__.py` + `tests/`) and propose it to the Hermes plugin
catalog (`NousResearch/hermes-agent` → `plugin-catalog/agent-meeting.yaml`).

MIT License. agent-meeting is forked from
[`wanderingstan/vibeconf-app`](https://github.com/wanderingstan/vibeconf-app) (MIT).
