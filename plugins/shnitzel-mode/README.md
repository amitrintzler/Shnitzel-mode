# shnitzel-mode

An effort-aware overlay around a current, pinned pstack engine. Ordinary questions get direct answers. Engineering requests get brief approach choices, then the smallest workflow that meets the acceptance criteria. Explicit `/poteto-mode` still runs the full upstream pstack workflow.

## Install

Claude Code:

```bash
claude plugin marketplace add amitrintzler/shnitzel-mode
claude plugin install shnitzel-mode@shnitzel-mode
```

Codex:

```bash
codex plugin marketplace add amitrintzler/shnitzel-mode
```

Cursor: install Cursor's own pstack plugin from its marketplace first. Then, from a checkout of this repository, run `./install.sh --apply cursor`, which links this folder to `~/.cursor/plugins/local/shnitzel-mode`, and reload the window. Teams and Enterprise can import the repository instead. In Cursor, admission comes from `rules/shnitzel-mode.mdc` and pstack's model choices from its own setup-pstack.

A Claude Code marketplace install needs no build: pstack comes with it as a plugin dependency, and Shnitzel's hooks give routing and usage recording from the next session. `/setup-shnitzel-mode` is optional there; it sets model roles and can turn off pstack's own session hook.

Other runtimes, and checkout installs: `/setup-shnitzel-mode` runs `scripts/bootstrap.sh`, which fetches the matching tagged release into `~/.agents/shnitzel/dist`, builds the locked pstack engine and shows the installer's dry run before it changes `CLAUDE.md`, `AGENTS.md` or `settings.json`.

Requires Python 3 and Git. Building the engine also needs Node and Bun.

## Example prompts

- `/shnitzel-mode:shnitzel-mode fix the flaky login test`
- `/shnitzel-mode:shnitzel-mode plan the migration of our cron jobs to a queue, and show me the options first`
- `/shnitzel-mode:shnitzel-cost --days 7 --by feature,tier`

## What runs and what it writes

- **SessionStart hooks:** `scripts/routing.py` adds a short routing instruction to the session, unless it is already in your `CLAUDE.md`. Turn it off with `SHNITZEL_ROUTING=off` or `touch ~/.agents/shnitzel/routing.off`. `scripts/trace.py sink ensure` does nothing unless you ran `otel on`.
- **Stop and SubagentStop hooks:** `scripts/usage.py` reads the session transcript and appends counts and labels to `~/.agents/shnitzel/usage`.
- **Only if you turn it on:** `shnitzel-trace otel on` adds telemetry settings to Claude Code's `settings.json` and runs a listener on 127.0.0.1.
- **Only if you configure a destination:** usage records are sent to it. See [Privacy](#privacy).
- Some skills read your repositories with your own `git` and `gh` credentials when you ask for them.

## Privacy

Recording is local and on by default. Nothing is sent unless a destination is configured: a git repository, Langfuse keys or an OTLP endpoint. Note that `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` already set in your environment count as configured. Full [privacy policy](https://github.com/amitrintzler/shnitzel-mode/blob/main/PRIVACY.md).

## Cost per feature

In Claude Code this plugin records the token counts of every model call, tagged with the active skill or command, playbook, stated effort tier and model, in `~/.agents/shnitzel/usage`. It stores no prompts or code and never blocks a session. Type `/shnitzel-mode:shnitzel-cost` for a table per feature and per tier with an estimated USD column (API list prices from `config/model-pricing.json`; not a bill on a subscription). `touch ~/.agents/shnitzel/usage.off` turns recording off.

## Troubleshooting

- **No routing in a session:** open a new session. Routing is skipped if `~/.agents/shnitzel/routing.off` exists, or if your `CLAUDE.md` already holds Shnitzel's block.
- **No cost recorded:** check that `python3` is on your PATH and that `~/.agents/shnitzel/usage.off` does not exist. Only Claude Code records cost.
- **Costs show `unattributed`:** no skill or command was active in that turn. This is normal for questions and small edits.
- **Two pstack copies:** if pstack is installed from another marketplace, enable only one.
- **Anything else:** open an [issue](https://github.com/amitrintzler/shnitzel-mode/issues).

## Credits

pstack and poteto-mode are Lauren Tan's work, published in cursor/plugins under MIT. The cross-runtime port is michael-denyer/pstack-claude. Shnitzel is an independent overlay, not an official pstack release, and its own admission rules decide when pstack runs; a checkout install, or setup, switches off pstack's automatic session hook. See the distribution's NOTICE.md for attribution.
