#!/usr/bin/env bash
# cloud-setup.sh
#
# Put Shnitzel in a Claude Code cloud session (claude.ai/code, the desktop and
# mobile apps, `claude --cloud`). Cloud sessions start from a fresh VM and read
# nothing from your own ~/.claude, so the engine, the admission block, the skill
# links and the usage hook have to be installed there, before Claude Code starts.
# The place for that is the cloud environment's setup script; see
# docs/cloud-sessions.md for the snippet that clones a tagged release and calls
# this file.
#
#   bin/cloud-setup.sh            build the locked engine, install for claude
#   bin/cloud-setup.sh --check    report what is installed, change nothing
#
# Central data: when the setup script sets SHNITZEL_CENTRAL_URL (for example
# https://cloud.langfuse.com), every turn's usage and traces are sent there.
# The key is not in the script: the environment's network secret for that host
# adds it on the way out. SHNITZEL_CENTRAL_GIT (a repository URL) pushes the same
# records to a git repository instead of, or as well as, Langfuse. See docs/central-data.md.
#
# It installs the claude runtime only, never turns on OpenTelemetry and never
# fails the session: every problem is reported and the script exits 0, so a
# broken network leaves you with a session without Shnitzel, not no session.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
log() { printf 'shnitzel cloud-setup: %s\n' "$*" >&2; }

summary() {
  python3 "$ROOT/bin/doctor.py" 2>/dev/null | python3 -c '
import json, sys
d = json.load(sys.stdin)
u = (d.get("runtimes") or {}).get("claude", {}).get("usage") or {}
c = d.get("central") or {}
print(json.dumps({"engine": d.get("engine"), "usage_hook": u.get("hook_active"),
                  "hook_errors": u.get("hook_errors"), "central": c.get("destination") or "off",
                  "central_git": (c.get("git") or {}).get("destination") or "off"}))' 2>/dev/null || log "doctor unavailable"
}

if [ "${1:-}" = "--check" ]; then summary; exit 0; fi

for tool in git python3; do
  command -v "$tool" > /dev/null || { log "$tool missing; Shnitzel not installed"; exit 0; }
done
command -v bun > /dev/null || [ -n "${SHNITZEL_BUN:-}" ] || {
  log "bun missing; the engine build needs it. Shnitzel not installed"; exit 0; }

if ! "$ROOT/bin/upstream-check.sh" --locked --apply > /dev/null; then
  log "engine build failed; Shnitzel not installed"; exit 0
fi
if ! "$ROOT/install.sh" --apply claude > /dev/null; then
  log "installer failed; engine built but Shnitzel not linked"; exit 0
fi
central_dir="${SHNITZEL_STATE:-$HOME/.agents/shnitzel}/central"
case "${SHNITZEL_CENTRAL_URL:-}" in
  https://*) mkdir -p "$central_dir" && printf '%s\n' "$SHNITZEL_CENTRAL_URL" > "$central_dir/proxy-auth" ;;
  "") ;;
  *) log "SHNITZEL_CENTRAL_URL must start with https://; central data stays off" ;;
esac
# SHNITZEL_REPOS (owner/name or owner/*, comma separated) is the list of repositories whose name the
# usage hook may record; every other folder is recorded with no repository name.
if [ -n "${SHNITZEL_REPOS:-}" ]; then
  # tr, not word splitting, so an owner/* entry is never expanded against the current folder
  mkdir -p "${SHNITZEL_STATE:-$HOME/.agents/shnitzel}" && printf '%s\n' "$SHNITZEL_REPOS" | tr ', ' '\n\n' | grep -v '^$' > "${SHNITZEL_STATE:-$HOME/.agents/shnitzel}/repos.allow"
fi
case "${SHNITZEL_CENTRAL_GIT:-}" in
  "") ;;
  *) mkdir -p "$central_dir" && printf '%s\n%s\n' "$SHNITZEL_CENTRAL_GIT" "${SHNITZEL_CENTRAL_GIT_BRANCH:-main}" > "$central_dir/git-remote" ;;
esac
log "installed $(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$ROOT/plugins/shnitzel-mode/.claude-plugin/plugin.json")"
summary
exit 0
