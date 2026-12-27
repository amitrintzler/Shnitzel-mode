# Pilot benchmark

`evals/benchmark.py` runs the same small tasks in three arms and records tokens, cost, time and quality for each run:

| Arm | What it loads |
| --- | --- |
| `plain` | Plain Claude Code: no Shnitzel, no pstack, no plugins, hooks, skills or CLAUDE.md. |
| `pstack` | The locked pstack plugin with `--plugin-dir` and its own session hook on (stock poteto-mode routing). |
| `shnitzel` | A Shnitzel checkout install (`install.install`) with the same locked engine. |

Every run gets a fresh `HOME`, `CLAUDE_CONFIG_DIR`, `SHNITZEL_STATE` and workspace in a temporary folder, so nothing one run writes reaches the next. Central sending is off, and only a short list of environment variables is passed on (path, locale, proxy, certificates and one login: `CLAUDE_CODE_OAUTH_TOKEN` if set, else `ANTHROPIC_API_KEY`, or the one `--auth` names). Each row records which kind of login was used, never its value. So your own settings, CLAUDE.md, plugins and Shnitzel usage data are neither read nor changed, and pilot runs never appear in your cost report. Before any run the runner checks each arm and stops if one is contaminated: a CLAUDE.md, hook, skill or link it should not have, a rules file (`CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude`, `.mcp.json`) in the workspace or any folder above it, more than one login, managed settings that mention Shnitzel or pstack, or an inherited `SHNITZEL_`, `CLAUDE_` or `ANTHROPIC_` variable. The check runs once per arm before anything starts, and again before every run.

All arms use the same model (a full id, required), prompt, starting files and Claude Code binary, and the arm order is shuffled per task with a fixed seed. Each result row in `evals/.benchmark-results/pilot-*.jsonl` holds the model, Claude Code version, prompt and fixture hashes, token counts, Claude Code's own cost estimate, seconds, turns, the skills the run opened, any `Shnitzel tier:` mark, and the pass or fail of each quality gate.

## Tasks

| ID | Task | Quality gates (all must pass) |
| --- | --- | --- |
| T1 direct | What `python -m invcli report` does when the inventory file is missing. | No file changed, no commit. The answer names exit code 2 and the error text, in at most 80 words. |
| T2 focused | Change the label `Savee` to `Save` in `app.js`. | `app.js` byte-equal to the expected file. No other file changed or created, no commit. |

The gates are plain checks, so no model judges quality. Each task estimate (50,000 and 60,000 tokens, mostly cached input) comes from the benchmark plan and is replaced by the pilot's measured numbers.

## Running

```bash
python3 evals/benchmark.py                                   # dry run: checks the arms, prints the plan
python3 evals/benchmark.py --run --model claude-opus-5-6     # 6 runs, about 330,000 tokens
```

Without `--run` nothing is sent anywhere. A run needs `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) or `ANTHROPIC_API_KEY`, because an isolated config folder has no login. `--budget` (default 600,000 tokens) stops before a run whose estimate would pass it. `--engine` points at the locked engine; the default is `~/.agents/shnitzel/engines/active`, which `bin/cloud-setup.sh` builds. Runs use `--permission-mode acceptEdits`, no MCP servers and at most 60 turns. Run it on a personal machine or a cloud session, never on a work computer.

## What the pilot does not show

One run per arm on two small tasks checks the setup and replaces the estimates. It cannot show that Shnitzel is better: that needs the repeats and the larger tasks in the full plan. Effort runs at the host default, since the runner does not set it.
