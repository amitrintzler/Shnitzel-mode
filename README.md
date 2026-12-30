# Shnitzel mode

[![check](https://github.com/amitrintzler/shnitzel-mode/actions/workflows/ci.yml/badge.svg)](https://github.com/amitrintzler/shnitzel-mode/actions/workflows/ci.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Shnitzel is an effort-aware layer for coding agents that sits on top of [pstack](https://github.com/cursor/plugins) and its poteto-mode. It decides how much process a request deserves before any of it runs. A question gets a direct answer. A small, reversible edit gets one agent and a targeted check. Only architecture, production risk or real uncertainty gets the full pstack workflow. Every turn's tokens and time are recorded on your machine, so you can see what each feature costs.

Current release: **1.31.0**, with its engine pinned to pstack-claude v1.0.4 on original pstack 0.15.51 Release notes are in the [CHANGELOG](CHANGELOG.md) and on the [Releases page](https://github.com/amitrintzler/shnitzel-mode/releases).

## Credits

pstack and poteto-mode are Lauren Tan's work, published in [cursor/plugins](https://github.com/cursor/plugins) under MIT. The cross-runtime port that Shnitzel builds on is Michael Denyer's [pstack-claude](https://github.com/michael-denyer/pstack-claude). Shnitzel is an independent overlay by Amit Rintzler, not an official pstack release. It switches off pstack's automatic session hook so that its own admission rules decide when pstack runs; explicit `/poteto-mode` still runs the full upstream workflow. [NOTICE](NOTICE.md) has the attribution.

## What it adds

- **Admission before process.** Each request gets one of four effort tiers before any workflow runs, so a question or a small edit does not pull in PRDs, HLDs or a review panel. The port's own routing hook already skips pstack for some small edits; Shnitzel makes that decision for every request, with risk counted ahead of diff size.
- **A choice of approach.** Before implementation it shows the meaningful alternatives in 120 words at most and waits for your pick, then runs the smallest workflow that meets the acceptance criteria.
- **A locked engine.** The pstack engine is built from exact upstream revisions recorded in `config/upstream-lock.json`. Updates are validated as a separate candidate before activation, and `--rollback` restores the previous engine.
- **Cost per feature.** Tokens and an estimated USD figure per skill, playbook, effort tier and model, measured on your machine.
- **Local tracing.** Every turn's duration, tool calls and failures, and how it ended, with your own good / redo / bad ratings; optional OpenTelemetry to a local sink.
- **Honest budgets.** A hard-budget request stops before execution when the runtime cannot enforce the requested unit across every call.
- **Platform-engineering skills.** 28 optional skills (cluster upgrades, incident drills, GitOps, cost reviews and more) and 17 domain cards, loaded only when relevant, plus read-only collectors for a daily watch of your repositories.

## Does it save tokens?

Not proven yet, and this README makes no savings claim. What is measured: every turn on your machine, by feature and tier (see [cost and tracing](#cost-and-tracing)). What is not: a controlled comparison against plain pstack or the port's own routing hook. `bin/shnitzel-ab.sh` runs the same tasks with Shnitzel off and on in headless Claude Code and prints median tokens and cost per arm, so you can measure it on your own work. Results will be published here when there are enough runs to mean something.

## Install

You need Python 3 and Git, plus Node/npm and [Bun](https://bun.sh) to build the engine. Claude Code is the main runtime; Codex, Cursor, Gemini CLI and a local model are supported with the limits in [runtime adapters](docs/runtimes.md).

### Claude Code, from the marketplace

```bash
claude plugin marketplace add amitrintzler/shnitzel-mode
claude plugin install shnitzel-mode@shnitzel-mode
```

That is all. The install brings pstack with it as a plugin dependency (Michael Denyer's Claude Code port, at the exact release Shnitzel is tested against), turns on Shnitzel's routing and cost recording through its hooks, and needs no build. Open a new session to use it. `/setup-shnitzel-mode` is optional: it sets your model roles and can turn pstack's own session hook off. To update later, run `claude plugin update shnitzel-mode@shnitzel-mode`, or turn on auto-update for this marketplace in `/plugin`. If you already have pstack from another marketplace, keep only one of the two enabled.

### On a Mac, from a checkout

```bash
git clone https://github.com/amitrintzler/shnitzel-mode.git ~/src/shnitzel-mode
cd ~/src/shnitzel-mode
git checkout shnitzel-mode--v1.31.0           # a tested release, not main
bin/upstream-check.sh --locked --apply        # the exact engine in config/upstream-lock.json
./install.sh                                  # dry run: shows every change
./install.sh --apply claude
bin/doctor.py
```

The [Mac guide](docs/mac-setup.md) walks through it, including tracing. The installer updates only its own marked blocks, backs up what it touches and refuses to overwrite a skill it does not own; `./install.sh --uninstall --apply claude` puts things back.

### Claude Code cloud sessions

Cloud sessions start on a fresh machine and read nothing from your `~/.claude`, so paste the setup script from [cloud sessions](docs/cloud-sessions.md) into each cloud environment once. It clones one tagged release and installs it before the session starts, and never fails the session.

### Codex

```bash
codex plugin marketplace add amitrintzler/shnitzel-mode --ref shnitzel-mode--v1.31.0
codex plugin add shnitzel-mode@shnitzel-mode
```

That gives Codex the skills. For the admission block in `AGENTS.md` and the locked engine, also run `./install.sh --apply codex` from a checkout. [Codex guide](docs/codex.md).

### Cursor

Install **pstack** from Cursor's Marketplace (Customize), then in a Cursor chat run `/add-plugin https://github.com/amitrintzler/shnitzel-mode` and install **shnitzel-mode** from the imported marketplace. Nothing to build. Cursor plugins cannot depend on each other, so pstack stays a separate one-click install; team admins can import this repository as a team marketplace and make both Required. A live Cursor session has not been tested yet. [Cursor guide](docs/cursor.md).

### Gemini CLI

```bash
gemini extensions install https://github.com/amitrintzler/shnitzel-mode --ref shnitzel-mode--v1.31.0
```

The extension brings Shnitzel's skills and its short routing instruction as a context file. pstack has no Gemini CLI build, so standard and deep work run on Shnitzel's own playbooks, and Gemini CLI has no usage hook, so cost is not recorded. Update with `gemini extensions update shnitzel-mode`. A checkout install (`./install.sh --apply gemini`) also links the locked pstack engine's skills and writes the instruction into `~/.gemini/GEMINI.md`. On Windows, git must check out symbolic links (`core.symlinks=true`), because the extension's `skills` folder is a link to `plugins/shnitzel-mode/skills`.

### Cowork, a local model

```bash
bin/cowork-package.py                                      # a self-contained Cowork folder
./install.sh --apply local --local-root /path/to/project   # a local model with an AGENTS.md
```

See [runtime adapters](docs/runtimes.md) for what is and is not verified on each.

## Choosing effort

- **Direct:** questions, text work and status, with evidence when needed.
- **Focused:** a clear, bounded, reversible change; one agent and targeted verification.
- **Standard:** the relevant pstack workflow with its required review.
- **Deep:** architecture, production risk, migration or uncertainty, with staged verification.

Risk overrides diff size, about 20% of an estimated budget is kept for verification and handoff, and two failed rounds trigger a premise check. No tier removes a required correctness check. Defaults are in [config/effort-policy.json](config/effort-policy.json).

## Cost and tracing

In Claude Code, the plugin's Stop and SubagentStop hook reads the token counts Claude Code already writes to the session transcript and appends them to `~/.agents/shnitzel/usage/`, tagged with the active skill or command, pstack playbook, effort tier and model, and the repository name only for repositories you approve with `bin/shnitzel-repos add`. It stores counts and those labels only, never prompts, code or tool output, and it never blocks a session.

```bash
bin/shnitzel-cost                      # last 30 days, per feature and per effort tier
bin/shnitzel-cost --by activity        # what the work did: shell, code change, a connector, web, chat
bin/shnitzel-repos add owner/name      # approve a repository whose name may be recorded (--by repo)
bin/shnitzel-trace turns               # recent turns: time, tokens, tool calls, how each ended
bin/shnitzel-trace rate good           # or redo / bad, to label a turn for later learning
bin/shnitzel-trace learn --by tier     # medians per tier, error rate and your ratings
bin/shnitzel-trace otel on             # opt in to Claude Code's own OpenTelemetry, to a local sink
```

A call made while no skill was loaded shows as `no skill: <activity>`, named by the tools its turn ran (only their names, from the hook's own records), so the report needs no update to the stored data and covers past records too.

Inside Claude Code, `/shnitzel-mode:shnitzel-cost` and `/shnitzel-mode:shnitzel-trace` do the same. Tokens are measured; USD is an estimate from the dated list prices in [model-pricing.json](plugins/shnitzel-mode/config/model-pricing.json) and is not a bill on a subscription. Turn recording off with `touch ~/.agents/shnitzel/usage.off`. Codex, Gemini, Cowork and Cursor hooks do not hand over token usage, so `bin/budget.py record` is the manual path there.

To see every computer and cloud session in one place, `bin/shnitzel-central setup` sends the same counts and labels to Langfuse (or any OpenTelemetry endpoint) from a background process; cloud environments use a network secret so the key never sits on the VM. With no cloud service, `bin/shnitzel-central setup-git <repo>` pushes them to a private git repository instead, one file per session, and `bin/shnitzel-central cost` reports over all of them. Nothing is sent until you set one up. See [docs/central-data.md](docs/central-data.md).

## How it is built

[Architecture](docs/architecture.md) explains the layers, what loads when, the engine lock, install and the hook in a few minutes. To see the routing, open the [animated workflow](docs/visuals/shnitzel-animation.html) or the [actor step-through](docs/visuals/shnitzel-actors.html) in a browser; both simulate routing and do not monitor live agents. The `source/` folder next to them holds the same visuals as embeddable fragments. The engine is built from pristine, exact-revision upstream sources into `~/.agents/shnitzel/engines`; a failed candidate never replaces the working engine. [Upstream updates](docs/upstream-sync.md) covers how new pstack and port releases come in.

## Releases

Releases are automatic. Every merge to main that changes what an install gets (skills, hooks, scripts, the installer, the engine lock) is released: the version is bumped from the commit messages (semver from Conventional Commits), the CHANGELOG section is written, and the `shnitzel-mode--v<version>` tag and the GitHub Release with its assets are created. Docs, README, tests and CI changes alone are not released. [Releasing](docs/publishing.md) has the full cycle, including how an upstream pstack update becomes a release.

## Contributing

Issues and pull requests are welcome. Run `bin/publish-check.sh` and `python3 -m unittest discover -s tests -v` first; CI runs both plus strict plugin validation. [CONTRIBUTING](CONTRIBUTING.md) has the house rules for skills and collectors.

## Licence

[MIT](LICENSE). The derived engine keeps upstream LICENSE and NOTICE files; see [NOTICE](NOTICE.md).
