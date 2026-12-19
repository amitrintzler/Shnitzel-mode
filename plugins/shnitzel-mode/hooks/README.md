# Hooks

All of Shnitzel's Claude Code hooks are declared in `.claude-plugin/plugin.json`, so a marketplace install gets them with nothing to switch on. Codex, Cursor, Gemini CLI and local runtimes ignore them; `install.sh` writes the same routing instruction into their always-on rules file instead.

- **Usage (Stop, SubagentStop):** `scripts/usage.py hook` records token counts per feature. It injects nothing into the conversation and costs no tokens. Turn it off with `touch ~/.agents/shnitzel/usage.off`.
- **Routing (SessionStart on start, resume, clear and compact):** `scripts/routing.py` prints `session-start-context.md`, about 135 tokens, so engineering requests go through the Shnitzel router. It prints nothing when `~/.claude/CLAUDE.md` already carries the Shnitzel block (a checkout install puts it there, so the two never double up). Turn it off with `touch ~/.agents/shnitzel/routing.off` or `SHNITZEL_ROUTING=off`.
- **Trace sink (SessionStart):** `scripts/trace.py sink ensure` starts the local OpenTelemetry sink only after `shnitzel-trace otel on`; otherwise it does nothing.

pstack, installed beside Shnitzel as its dependency, has its own SessionStart hook. Both run as separate plugin hooks: Claude Code shows `Loading pstack routing` and `Loading Shnitzel routing`. Shnitzel's text says that Shnitzel admission comes first, so pstack's mandate to route multi-file work through `pstack:poteto-mode` applies only when the Shnitzel router selects it or the user names poteto-mode. To drop pstack's injection entirely, set `session hook: off` in pstack's model sheet; `/setup-shnitzel-mode` offers it.
