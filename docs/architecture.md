# Architecture

Current for Shnitzel 1.30.0. The engine is pinned to pstack-claude v0.9.185 (`9f54600`), whose own pin already carries original pstack 0.15.51 (`aa9d1df`, including `/no-prose`), so the three-way sync adds nothing over the port; `config/upstream-lock.json` is the record. The [1.3 review](architecture-review.md) is historical.

## In one paragraph

Shnitzel does not replace pstack. It sits in front of it. A short standing instruction decides how much process a request deserves: a direct answer, a focused edit, or a real pstack workflow. Ordinary questions and bounded edits never load pstack's router. Larger work loads the matching pstack workflow from a pinned engine, built from Lauren Tan's original pstack through Michael Denyer's cross-runtime port. Saying `/poteto-mode` by name always gets the full upstream behaviour. Around that core sit platform knowledge (domain cards, optional operational skills), read-only collectors, and an honest budget check.

## Layers

![How a request flows through the runtime, the standing instruction, the Shnitzel router and the pstack engine](diagrams/layers.png)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TB
  user([Request]) --> runtime["Runtime: Claude Code, Codex, Gemini CLI, Cursor, Cowork, local"]
  runtime --> instr["Standing instruction<br/>(Shnitzel admission, in CLAUDE.md / AGENTS.md / GEMINI.md / START.md,<br/>or the Cursor plugin rule shnitzel-mode.mdc)"]
  instr -->|question, text, status| direct[Direct: answer, no router]
  instr -->|clear, bounded, reversible change| focused[Focused: one agent, smallest change, targeted check]
  instr -->|behaviour or interface change| router["shnitzel-mode skill<br/>(effort, budget, authority rules)"]
  router --> standard[Standard: matching pstack workflow + required review]
  router --> deep[Deep: staged plan, two independent reviewers]
  standard --> engine
  deep --> engine
  runtime -->|explicit /poteto-mode| engine["Pinned pstack engine<br/>~/.agents/shnitzel/engines/active"]
  router -.->|only when relevant| extras["Domain cards (17)<br/>Optional skills (28)"]
  engine -.-> models["Per-runtime pstack-models.md<br/>(model roles, session hook: off)"]
```

</details>

| Layer | Owns | Lives in |
| --- | --- | --- |
| Runtime | Tools, files, git, subagents, model choice | The host |
| Standing instruction | Admission and the focused workflow, in about 110 words plus paths | Managed block written by `lib/install.py`; in Cursor, the plugin rule `rules/shnitzel-mode.mdc` |
| Shnitzel router | Effort tiers, approach choices, budget rules, authority | `plugins/shnitzel-mode/skills/shnitzel-mode/` |
| pstack engine | Engineering workflows, playbooks, review panels | `~/.agents/shnitzel/engines/active/plugins/pstack`; in Cursor, Cursor's own pstack plugin |
| Platform layer | Domain cards, optional skills, collectors | `skills/*/`, `domains/`, `bin/` |

## Admission and effort

The standing instruction is the only always-on routing text. It is self-sufficient for focused work, so a one-line fix does not read the router or the config. It asks for the one-line `Shnitzel tier:` mark on any work beyond an answer, in chat replies only (never in files, commits, sent messages, JSON or schema output, or output a program or one-shot run reads), so the usage report sees the choice for focused work too, which never opens the router. Keeping the mark out of such output depends on the model following that sentence: no documented hook field marks a one-shot run, and a checkout install's block is static text. Before any implementation the user sees two numbered options and a recommendation (aim 60 to 80 words, maximum 120), unless they already chose an approach.

| Tier | Delegates | Documents | pstack router | Recommended effort |
| --- | --- | --- | --- | --- |
| Direct | 0 | no | no | low |
| Focused | 0 | no | no | low |
| Standard | as the workflow requires | when needed | yes | medium |
| Deep | 2 reviewers | yes | yes | high |

Defaults come from [`config/effort-policy.json`](../config/effort-policy.json), with `runtime_overrides` for a specific runtime. Rules that hold at every tier: risk overrides diff size (auth, deletion, production, security get proper checks even for one line); about 20% of an estimated budget is reserved for verification and handoff; two failed rounds trigger a premise check; no tier removes a required correctness check; a sequential self-review is never called independent. The tier is a judgement, not a keyword classifier.

Bug fixes: a Focused fix never loads pstack. At Standard or Deep, pstack's bug-fix playbook carries its own focused-fix exception (since port v0.9.135), which skips `how`, `why` and `architect` when runtime evidence pins one subsystem and the fix changes no interface, state, security, concurrency or deployment contract. The exception alone decides that skip; the tier neither forces those steps back nor waives them, and the tier's required reviewers still apply.

## What is loaded, and when

Context is the cost, so almost everything is loaded on demand.

- **Always:** the managed standing instruction, plus the discovery metadata of linked skills.
- **Linked for discovery by the installer:** `shnitzel-mode`, `setup-shnitzel-mode` and pstack's `poteto-mode`. `--all-skills` links every Shnitzel and pstack skill and costs more standing metadata.
- **Read by path when the router needs it:** `references/effort.md`, `budgets.md`, `runtimes.md`, `scoping.md`, a single domain card, an optional skill, a pstack workflow.
- **Never preloaded:** the 67 pstack skills, the 28 optional skills, the 17 domain cards.

One difference to know about: a marketplace plugin install also registers the plugin folder with the runtime, which lists all 30 of the plugin's own skills and their 30 slash commands, regardless of the installer's three links. The three-skill surface is what a checkout install produces. The Cursor plugin lists the same 30 skills (no separate commands, since Cursor offers skills in its `/` menu) plus its one always-applied rule.

Optional skills cover recurring platform work: `gitops`, `cluster-upgrade`, `pipeline-fix`, `platform-change`, `migration`, `artifact-registry`, `cost-review`, `slo-review`, `access-review`, `dep-sweep`, `incident-drill`, `postmortem-actions`, `oncall-handover`, `watch`, `pr-inbox`, `review-reply`, `feature-flow`, `feature-track`, `prd`, `hld`, `profile-repo`, `lock-in-check`, `learn`, `handoff`, `tune`, `exec-update`, `team-pulse`, `one-on-one`. Domain cards ([`domains/README.md`](../plugins/shnitzel-mode/skills/shnitzel-mode/domains/README.md)) give each platform the same six sections, including read-only commands, the dry run and the exact rollback, so playbooks stay vendor-neutral.

## The pinned engine

Shnitzel never edits pstack content in place. It builds an engine candidate, validates it, and only then switches a symlink.

![Engine build: check, isolated candidate build and validation, then apply, lock or keep the candidate](diagrams/engine-build.png)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart LR
  check["upstream-check.sh --check<br/>compare latest vs lock"] --> build
  subgraph build ["--build (isolated candidate)"]
    snap["Pristine snapshots<br/>port tag + original pin + original latest"] --> sync["Three-way sync with the port's<br/>substitutions, forks and denylist"]
    sync --> val["Validate: conflicts, symlinks,<br/>generator + --check, playbooks,<br/>model roles covered"]
  end
  val -->|pass + --apply| active["engines/active (symlink)<br/>previous kept for --rollback"]
  val -->|pass| lock["config/upstream-lock.json<br/>exact SHAs, exclusions, checks"]
  val -->|fail| keep["Candidate kept for inspection<br/>working engine untouched"]
```

</details>

- `lib/upstream.py` drives it; `lib/sync-upstream.mjs` calls the port's own `tools/sync.mjs` and `tools/generate.mjs`, dry run first. Any denylist hit, undeclared fork, collision or binary conflict stops the build.
- `--locked --build` rebuilds the recorded revisions; `--rollback` restores the previous engine. Sources are cached under `~/.cache/shnitzel/sources`.
- The candidate is refused if pstack's `models.json` names a role Shnitzel's default model sheet does not cover, so a new reviewer role cannot silently fall back to its stamped model.
- Shnitzel's own policy (admission, effort, authority) is not a patch to pstack files. The only place original content can be patched is `patches/upstream/resolutions.json`, by exact base hash; it is empty today. `patches/upstream/early-adoptions.json` brings named original files in before the port maps them (empty today: the `/no-prose` entry from 1.14.0 retired once the port's pin carried 0.15.51); see [upstream sync](upstream-sync.md).
- Engine moves land as pull requests that change the lock, one port version at a time, each with its CHANGELOG entry. See [upstream-sync.md](upstream-sync.md).

## Install and setup

![Install sequence: marketplace plugin, setup command, bootstrap, engine build and installer](diagrams/install.png)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
sequenceDiagram
  participant U as User
  participant P as Plugin (marketplace copy)
  participant B as scripts/bootstrap.sh
  participant D as Distribution in ~/.agents/shnitzel/dist
  U->>P: claude plugin marketplace add amitrintzler/shnitzel-mode<br/>claude plugin install shnitzel-mode@shnitzel-mode
  U->>P: /setup-shnitzel-mode
  P->>B: --print (checkout? cached?)
  B->>D: on consent, clone tag shnitzel-mode--vVERSION
  U->>D: bin/upstream-check.sh --locked --build, then --locked --apply
  U->>D: ./install.sh (dry run) then ./install.sh --apply
  D-->>U: bin/doctor.py report
```

</details>

A marketplace install copies only the plugin folder. The installer, collectors, budget checker and lock live in the wider distribution, so `bootstrap.sh` finds it: the surrounding checkout, a cached copy, or the git tag matching the plugin version. That tag must exist for each release ([publishing.md](publishing.md)). Nothing is built or installed without the user's go-ahead.

`install.sh` (`lib/install.py`) writes only owned things:

- one marked block (`<!-- shnitzel-mode:begin/end -->`) in each runtime's rules file;
- symlinks for the linked skills, refusing to replace a foreign skill of the same name;
- in each runtime's `pstack-models.md`: `session hook: off`, plus any missing role as `inherit-parent`. User lines are never changed. On Claude Code a repository may commit its own `.claude/pstack-models.md`, which replaces the user sheet there (port v0.9.135). The installer never writes into a repository, so that sheet needs its own `session hook: off`; `setup-shnitzel-mode` adds it and `bin/doctor.py` reports a project sheet without it.
- an ownership record, so uninstall restores a model sheet only if it was not edited afterwards and never removes someone else's link.

Runtimes: Claude Code, Codex, Gemini CLI, Cursor, a self-contained Cowork folder (`bin/cowork-package.py`) and a local project target. See [runtimes.md](runtimes.md).

### Cursor

pstack started as a Cursor plugin, so Cursor needs no port and no engine build: Cursor's own pstack plugin is the engine, and its skills already speak Cursor's tool names. Shnitzel adds itself as a second plugin.

![In Cursor: the Shnitzel rule and skills sit beside Cursor's own pstack plugin](diagrams/cursor.png)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart LR
  subgraph cursor [Cursor]
    rule["shnitzel-mode.mdc<br/>(always applied: admission)"]
    sk["Shnitzel skills + shnitzel-agent"]
    pp["Cursor's pstack plugin<br/>(poteto-mode, setup-pstack, workflows)"]
    sheet["~/.cursor/rules/pstack-models.mdc<br/>(written by setup-pstack)"]
  end
  rule -->|standard / deep| sk --> pp
  rule -->|explicit /poteto-mode| pp
  pp -.-> sheet
```

</details>

- The plugin manifest is `plugins/shnitzel-mode/.cursor-plugin/plugin.json` (skills, agents, rules; no commands, no hooks). The repository root `.cursor-plugin/marketplace.json` lists it, for team imports.
- `install.sh --apply cursor` links the plugin folder to `~/.cursor/plugins/local/shnitzel-mode`, Cursor's local plugin directory, with the same ownership rules as skill links. It is not part of the default target set, writes no model sheet and links no skills into `~/.agents/skills`, which Cursor also scans.
- The rule text is generated from the same function as every managed block (`admission()` in `lib/install.py`); a contract test fails if the shipped rule drifts.
- Cursor's marketplace keeps pstack current on its own schedule, so in Cursor the engine is not pinned by `config/upstream-lock.json`.

## Session hook

A Claude Code marketplace install brings pstack as a plugin dependency, listed in Shnitzel's own marketplace at the port release in `config/upstream-lock.json`, so the engine it runs is the one the lock tests, with no local build. Shnitzel's SessionStart routing hook (`scripts/routing.py`, about 215 tokens on start, resume, clear and compact) gives the standing instruction; it stays silent when a checkout install already wrote it into `~/.claude/CLAUDE.md`. If pstack's own hook runs too, the injected text says Shnitzel admission comes first; `/setup-shnitzel-mode` can turn pstack's off. Shnitzel's hooks are declared in the Claude Code manifest only; the Codex and Cursor manifests ship none, which also keeps the Codex manifest eligible for OpenAI's directory ([publishing.md](publishing.md)). See [hooks/README.md](../plugins/shnitzel-mode/hooks/README.md).

## Budgets

An explicit hard token or dollar cap is checked with `bin/budget.py preflight` before any model call. Today no native runtime is recorded as enforcing a cap ([`config/budget-capabilities.json`](../config/budget-capabilities.json)), so such a request stops and offers an alternative rather than pretending. `lib/budget.py` holds a tested ledger (atomic reservations and settlement) for a host that intercepts every model call; it is infrastructure, not an installed gateway. Missing usage is reported as unknown, never zero.

## Usage and tracing

Claude Code only. The Stop and SubagentStop usage hook (`scripts/usage.py`) reads the new lines of the session transcript and writes two local files: a ledger event per model call (tokens, model, feature, playbook, tier, turn) and a span per tool call (tool, duration, ok, turn). `scripts/trace.py` joins them per turn into duration, tokens, estimated USD, tool time and errors, and the outcome from the last stop reason, and adds the user's good / redo / bad ratings, so `learn` can show what each tier and playbook costs and how it ends. Counts and labels only; no prompt, code or tool content is stored.

`otel on` is the opt-in second source: Claude Code's own OpenTelemetry, sent as OTLP/HTTP JSON to a sink bound to 127.0.0.1 that writes daily JSONL files. The plugin's SessionStart hook runs `trace.py sink ensure`, which prints nothing (no tokens) and starts the sink only after `otel on`. Prompt and tool-detail logging stay at Claude Code's redacted defaults. A managed-settings OTLP endpoint overrides the local one.

Central data is the opt-in third piece ([central-data.md](central-data.md)). When a destination is set up, the usage hook also appends its new events and spans to an outbox and starts a detached `central.py flush`, which sends them as OTLP/HTTP JSON (one trace per turn, a generation per model call with usage and cost, a span per tool call) and keeps whatever fails for the next turn. A git repository is the other destination: each flush appends to one file per session, commits and pushes, and `central.py cost` / `trace` run the usual reports over every session in it. It sends the same counts and labels the ledger holds. With no destination it does nothing.

## Collectors and the watch

Collection is deterministic shell with no mutating command: `gh-collect.sh`, `feature-scan.sh`, `scope-check.sh`, `domain-scan.sh`, merged by `digest.sh`. The model only interprets the digest (`watch`, `pr-inbox`, `review-reply`). The digest reports coverage, so a failed query never looks like a healthy empty result, and a PR is "ready" only with completed green checks and a clean merge state. Scheduled runs are read-only and draft only. See [automation.md](automation.md).

## What is verified

- CI on every push: publish check, strict plugin and marketplace validation, the contract tests (installer ownership and retired model roles, the Cursor target and rule, version agreement across manifests, budget ledger, usage hook attribution and its settings entry, turn traces, the OpenTelemetry settings and local sink, collectors, engine rollback), collectors on an empty config, and an installer dry run that must write nothing.
- Each engine move passes the port's generator, generator check and playbook check before it is locked.
- Cursor manifests also pass Cursor's own plugin validator and schemas (`validate-plugins.mjs` from cursor/plugins at a pinned commit, in CI).
- Not verified: that a model follows a skill. Cursor support has not been run in a live Cursor session. Live runtime acceptance was last recorded for 1.4 on an older engine ([acceptance.md](acceptance.md)). The only measured token figure is one focused fixture, 80,880 to 51,243 total tokens (36.6% fewer); it is not a benchmark median. A full benchmark is planned, not run.

## File map

| Path | Purpose |
| --- | --- |
| `plugins/shnitzel-mode/` | The plugin: skills, commands, agent, disabled hook, Cursor rule and manifest, `scripts/bootstrap.sh` |
| `config/` | Effort policy, upstream lock, budget capabilities, watch example |
| `lib/install.py`, `install.sh` | Owned installation and uninstall |
| `lib/upstream.py`, `lib/sync-upstream.mjs`, `bin/upstream-check.sh` | Engine build, validation, activation, rollback |
| `lib/budget.py`, `bin/budget.py` | Budget preflight and ledger |
| `plugins/shnitzel-mode/scripts/usage.py`, `bin/shnitzel-cost` | Claude Code usage hook and per-feature cost report |
| `plugins/shnitzel-mode/scripts/central.py`, `bin/shnitzel-central` | Optional central destinations: outboxes, background OTLP send to Langfuse or any OTLP endpoint, git push to a repository you own |
| `plugins/shnitzel-mode/scripts/trace.py`, `bin/shnitzel-trace` | Per-turn traces, learning summary, ratings, opt-in local OpenTelemetry sink |
| `bin/shnitzel-ab.sh` | Shnitzel off/on token comparison in headless Claude Code |
| `bin/*-collect.sh`, `bin/*-scan.sh`, `bin/digest.sh`, `lib/digest.py` | Read-only collectors |
| `bin/doctor.py`, `bin/cowork-package.py`, `bin/publish-check.sh` | Diagnostics, Cowork folder, publish gate |
| `tests/test_contracts.py` | Contract tests |
| `docs/` | This document, procedures, evidence; `article.html` is an August essay on the original design |
