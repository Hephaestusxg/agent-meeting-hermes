#!/usr/bin/env bash
# Install the `meeting` CLI for Hermes: copies meeting.sh to ~/.local/bin/meeting.
#
#   bash hosts/hermes/install.sh [--with-skill] [--bin-dir DIR]
#
#   --with-skill   also copy meeting/SKILL.md to ~/.hermes/skills/agent-meeting/meeting/SKILL.md
#   --bin-dir DIR  install somewhere other than ~/.local/bin
#
# It never edits ~/.hermes/config.yaml. It only checks whether
# mcp_servers.vibeconferencing is registered there and tells you what to do if not.

set -e

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
WITH_SKILL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-skill) WITH_SKILL=1 ;;
    --bin-dir) BIN_DIR="${2:?--bin-dir needs a directory}"; shift ;;
    --bin-dir=*) BIN_DIR="${1#*=}" ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "install.sh: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

SRC="$HERE/bin/meeting"
[[ -f "$SRC" ]] || SRC="$HERE/meeting.sh"
[[ -f "$SRC" ]] || { echo "install.sh: $SRC not found" >&2; exit 1; }

mkdir -p "$BIN_DIR"
cp "$SRC" "$BIN_DIR/meeting"
chmod 755 "$BIN_DIR/meeting"
echo "installed: $BIN_DIR/meeting"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "note: $BIN_DIR is not on your PATH — add it to your shell profile." ;;
esac

if [[ $WITH_SKILL -eq 1 ]]; then
  SKILL_DIR="${HOME}/.hermes/skills/agent-meeting/meeting"
  mkdir -p "$SKILL_DIR"
  SKILL_SRC="$HERE/skills/meeting/SKILL.md"
  [[ -f "$SKILL_SRC" ]] || SKILL_SRC="$HERE/meeting/SKILL.md"
  cp "$SKILL_SRC" "$SKILL_DIR/SKILL.md"
  echo "installed: $SKILL_DIR/SKILL.md"
fi

# Read-only check of ~/.hermes/config.yaml (or $HERMES_CONFIG).
CONFIG="${HERMES_CONFIG:-$HOME/.hermes/config.yaml}"
if [[ -f "$CONFIG" ]] && awk '
    /^mcp_servers:[[:space:]]*(#.*)?$/ { in_block = 1; next }
    in_block && /^[^[:space:]#]/ { in_block = 0 }
    in_block && /^[[:space:]]+vibeconferencing:[[:space:]]*(#.*)?$/ { found = 1 }
    END { exit found ? 0 : 1 }
  ' "$CONFIG"; then
  echo "ok: mcp_servers.vibeconferencing is registered in $CONFIG"
else
  echo "hint: mcp_servers.vibeconferencing was not found in $CONFIG."
  echo "      The meeting CLI works without it (plain HTTP), but live in-call tools (speak, listen)"
  echo "      need the MCP server: see docs/hermes.md (Quick setup, or 'hermes mcp add vibeconferencing ...')."
fi

echo "try: meeting status"
