# Shnitzel on a Mac

Install Shnitzel 1.13.0 in Claude Code from a checkout, turn on tracing, and check that it pays off. About 15 minutes. These steps were written and run on Linux; nothing here has been run on macOS yet, so report anything that differs.

Use a personal Mac. A company-managed Mac can force its own OpenTelemetry destination through managed settings, which overrides the local one below (step 4 tells you if that happened).

## 1. Prerequisites

```bash
xcode-select --install            # git and python3, if not already there
brew install node jq              # Node/npm for the engine build, jq for the A/B script
curl -fsSL https://bun.sh/install | bash
claude --version                  # Claude Code, signed in
```

## 2. Install the tested engine and Shnitzel

```bash
git clone https://github.com/amitrintzler/my-stack.git ~/src/my-stack
cd ~/src/my-stack/modes/shnitzel-mode
bin/upstream-check.sh --locked --apply   # exact engine from config/upstream-lock.json
./install.sh                              # dry run: shows what it would change
./install.sh --apply claude
bin/doctor.py | jq '.runtimes.claude | {usage, trace}'
```

`--locked` matters: without it the script looks for a newer port and rewrites the lock. Start a new Claude Code session after installing. Your existing CLAUDE.md, model sheet and settings are backed up, and `./install.sh --uninstall --apply claude` puts them back.

## 3. Tracing (on already)

Nothing to turn on. The usage hook records every turn: duration, feature, playbook, effort tier, tokens, estimated USD, each tool call with its time and whether it failed, subagent calls, and how the turn ended. Counts and labels only, never prompts, code or tool output.

Work normally for a few turns, then:

```bash
bin/shnitzel-trace turns                  # the last turns, newest first
bin/shnitzel-trace rate good              # or redo / bad, right after a turn you have an opinion on
bin/shnitzel-trace learn --by tier        # per tier: median time and tokens, tool error rate, completed share, ratings
bin/shnitzel-trace learn --by feature,playbook
bin/shnitzel-cost                         # cost per feature and tier
```

Inside Claude Code, `/shnitzel-mode:shnitzel-trace turns` and `/shnitzel-mode:shnitzel-cost` do the same. Ratings are what turn this into learning: after a week, `learn` shows which tiers and playbooks end in `redo` or `bad` and what they cost.

## 4. Add Claude Code's own telemetry (optional)

```bash
bin/shnitzel-trace otel on
```

This adds seven `env` keys to `~/.claude/settings.json` (backed up to `~/.agents/shnitzel/backups` first) that send Claude Code's OpenTelemetry to `http://127.0.0.1:4328`, and starts a small sink there that writes JSON files to `~/.agents/shnitzel/otel/`. It listens only on localhost and stops after 12 idle hours; the plugin restarts it at each session start. If you already set one of those keys yourself it refuses and changes nothing. If 4328 is taken, run `SHNITZEL_OTEL_PORT=4400 bin/shnitzel-trace otel on`; the port is remembered.

Start a new session, do one turn, then:

```bash
bin/shnitzel-trace otel status            # sink running, settings set, latest files
bin/shnitzel-trace otel-report            # per effort level, source and model: request count, latency, cost
```

If `status` shows the settings set but no files arrive, managed settings are probably sending telemetry elsewhere; turn it off again. What it adds over step 3: the latency of each API request, the effort level actually sent, and Claude Code's own cost figure. Claude Code keeps prompt text and tool details out unless you set `OTEL_LOG_USER_PROMPTS` or `OTEL_LOG_TOOL_DETAILS` yourself; Shnitzel never sets them.

`bin/shnitzel-trace otel off` removes exactly those keys and stops the sink. Files already written stay.

## 5. Check the benefit

```bash
bin/shnitzel-ab.sh . 3                    # 2 small tasks x 3 runs, Shnitzel off then on
POTETO=1 bin/shnitzel-ab.sh . 3           # adds a third arm that asks for full poteto-mode
```

It uninstalls Shnitzel for the "off" arm and always reinstalls it at the end, even on Ctrl-C. It prints median tokens and USD per arm. The runs use your normal login, so they count against your plan. Three runs on two small tasks is a sanity check, not a benchmark; the only measured figure so far is 36.6% fewer tokens on one focused fixture.

## 6. Read and keep the data

Everything is under `~/.agents/shnitzel`:

| File | What it holds |
| --- | --- |
| `usage/ledger-YYYY-MM.jsonl` | one line per model call: tokens, model, feature, tier, turn |
| `usage/trace-YYYY-MM.jsonl` | one line per tool call: tool, duration, ok, turn |
| `usage/ratings.jsonl` | your good / redo / bad labels |
| `otel/*-YYYY-MM-DD.jsonl` | Claude Code's OpenTelemetry, if turned on |

`bin/shnitzel-trace export --csv > turns.csv` gives one row per turn for a spreadsheet or notebook. To stop recording, `touch ~/.agents/shnitzel/usage.off`.

## Not verified

macOS, an interactive session, a marketplace install and the sink surviving sleep were not tested. In a headless `claude -p` run on Linux, Claude Code's logs and metrics reached the sink but its trace spans did not; the per-turn traces in step 3 do not depend on them.
