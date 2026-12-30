# 1.31.0

Released automatically from the changes merged since 1.30.0:

- feat(engine): pstack-claude v1.0.4 on original pstack 0.15.51 (`2135d10`)
- feat(evals): pilot runner for plain Claude Code, pstack and Shnitzel (#19) (`7e51c32`)

Engine: pstack-claude v1.0.4 on original pstack 0.15.51.

Shipping files changed: `.claude-plugin/marketplace.json`, `config/upstream-lock.json`.

# 1.30.0

Released automatically from the changes merged since 1.29.0:

- feat(routing): ask for the tier mark on any work, kept to chat replies (#18) (`288a53f`)

Shipping files changed: `lib/install.py`, `plugins/shnitzel-mode/hooks/README.md`, `plugins/shnitzel-mode/hooks/session-start-context.md`, `plugins/shnitzel-mode/rules/shnitzel-mode.mdc`, `plugins/shnitzel-mode/scripts/routing.py`, `plugins/shnitzel-mode/skills/shnitzel-mode/SKILL.md`.

# 1.29.0

Released automatically from the changes merged since 1.28.0:

- feat(engine): pstack-claude v1.0.3 on original pstack 0.15.51 (`6f34cc8`)

Engine: pstack-claude v1.0.3 on original pstack 0.15.51.

Shipping files changed: `.claude-plugin/marketplace.json`, `config/upstream-lock.json`.

# 1.28.0

Released automatically from the changes merged since 1.27.0:

- feat(cost): name calls with no skill by what they did, price Sonnet 5.6 and Opus 5.6 (#16) (`77e7f47`)

Shipping files changed: `plugins/shnitzel-mode/config/model-pricing.json`, `plugins/shnitzel-mode/scripts/usage.py`.

# 1.27.0

Released automatically from the changes merged since 1.26.1:

- feat(engine): pstack-claude v1.0.2 on original pstack 0.15.51 (`b7419fb`)
- ci(upstream): adopt four times a day, every day, and right after a merged pipeline fix (#14) (`b672130`)

Engine: pstack-claude v1.0.2 on original pstack 0.15.51.

Shipping files changed: `.claude-plugin/marketplace.json`, `config/upstream-lock.json`.

# 1.26.1

Released automatically from the changes merged since 1.26.0:

- fix(upstream): find loadModels in port v1.0.2 and fail the build step on error (#13) (`a9e0ed8`)

Shipping files changed: `lib/sync-upstream.mjs`.

# 1.26.0

Released automatically from the changes merged since 1.25.0:

- feat(engine): pstack-claude v1.0.1 on original pstack 0.15.51 (`da9e734`)

Engine: pstack-claude v1.0.1 on original pstack 0.15.51.

Shipping files changed: `.claude-plugin/marketplace.json`, `config/upstream-lock.json`.

# 1.25.0

Released automatically from the changes merged since 1.24.0:

- feat(engine): pstack-claude v1.0.0 on original pstack 0.15.51 (`8115944`)

Engine: pstack-claude v1.0.0 on original pstack 0.15.51.

Shipping files changed: `.claude-plugin/marketplace.json`, `config/upstream-lock.json`.

# 1.24.0

Released automatically from the changes merged since 1.23.0:

- feat(cursor): install with one /add-plugin command, Cursor's validator in CI (#11) (`8bcd973`)
- ci(upstream): adopt new pstack releases on main with no manual step (`263cce8`)

Shipping files changed: `plugins/shnitzel-mode/.cursor-plugin/plugin.json`, `plugins/shnitzel-mode/skills/setup-shnitzel-mode/SKILL.md`.

# 1.23.0

Released automatically from the changes merged since 1.22.0:

- feat(gemini): install as a Gemini CLI extension in one command (`0bf0651`)

Shipping files changed: `bin/release.py`, `gemini-extension.json`, `skills`.

# 1.22.0

Released automatically from the changes merged since 1.21.0:

- feat(claude-code): one-step install, pstack comes as a plugin dependency (`2dfe403`)
- docs: move the routing animation and actor step-through here from my-stack (`37285d7`)

Shipping files changed: `.claude-plugin/marketplace.json`, `bin/upstream-sync.py`, `plugins/shnitzel-mode/.claude-plugin/plugin.json`, `plugins/shnitzel-mode/hooks/README.md`, `plugins/shnitzel-mode/hooks/hooks.json.disabled`, `plugins/shnitzel-mode/scripts/routing.py`, `plugins/shnitzel-mode/skills/setup-shnitzel-mode/SKILL.md`, `plugins/shnitzel-mode/skills/shnitzel-mode/SKILL.md`.

# 1.21.0

Released automatically from the changes merged since 1.20.0:

- feat(central): a git repository as a destination, no cloud service needed (`53644da`)
- fix(central): runtime tag without a model-like slug (`fc2d01e`)
- feat(central): tag each turn with its runtime (`67017f8`)
- feat(central): send every session's ledger and traces to one place (`655c8f8`)
- docs: keep the diagram renderer under docs so the change ships nothing (`9da0505`)
- docs: show the architecture diagrams as images for the GitHub mobile apps (`a989e4a`)

Shipping files changed: `bin/cloud-setup.sh`, `bin/doctor.py`, `bin/shnitzel-central`, `plugins/shnitzel-mode/scripts/central.py`, `plugins/shnitzel-mode/scripts/usage.py`.

# 1.20.0

Released automatically from the changes merged since 1.19.0:

- ci(release): dry-run every branch push, never publish from a branch (`15c13de`)
- feat(release): dry-run mode for the release workflow; Codex and Cursor guides (`eada724`)
- feat(engine): pull new pstack releases daily into a pull request (`9d4a084`)

Shipping files changed: `bin/release.py`, `bin/upstream-sync.py`, `lib/upstream.py`.

# 1.19.0

Shnitzel moves to its own repository, github.com/amitrintzler/shnitzel-mode. The history of `modes/shnitzel-mode` in my-stack comes with it (a `git subtree split`, so every commit since 2026-10-27 is here with its original date and message), and the repository root is now the distribution: `install.sh`, `bin/`, `lib/`, `config/upstream-lock.json`, the tests and the three marketplace files sit at the top.

What changes for an install. The marketplace is `amitrintzler/shnitzel-mode` and the plugin is `shnitzel-mode@shnitzel-mode`. `scripts/bootstrap.sh` fetches from this repository by default and keeps the tag name `shnitzel-mode--v<version>`, which `claude plugin tag` creates; a fetched copy is the whole repository, so it lands at `~/.agents/shnitzel/dist/<version>` with no `modes/shnitzel-mode` below it. The cloud setup snippet in [docs/cloud-sessions.md](docs/cloud-sessions.md) clones this repository and calls `$dist/bin/cloud-setup.sh`. A checkout is `git clone https://github.com/amitrintzler/shnitzel-mode.git`, and the installer runs from its root. The upstream playbook check now runs against this repository's root instead of the my-stack root two levels up; neither has an `.agents/playbooks` folder, so the result is the same.

CI now runs the strict plugin validation and the behavior contracts here, which my-stack's root workflow used to do. The plugin's `homepage` and `repository` point at the new repository.

A public README and a release cycle. The README says what Shnitzel is and adds over pstack, credits Lauren Tan's pstack and Michael Denyer's port, gives the install for Claude Code, a Mac checkout, cloud sessions and the other runtimes, explains cost and tracing, and states plainly that token savings against plain pstack are not measured yet. [Releasing](docs/publishing.md) sets the versioning rules and the cycle: `bin/release.py bump` writes a version everywhere it appears, `bin/release.py check` fails unless they all agree and the CHANGELOG has a written section, and `.github/workflows/release.yml` releases on its own: on every push to main, `bin/release.py plan` decides whether the merged changes ship (skills, hooks, scripts, the installer, the lock and the manifests do; docs, README, tests and CI alone do not), picks the semver bump from Conventional Commit subjects (`!` major, `feat:` or a new engine lock minor, otherwise patch), and `bin/release.py auto` bumps the version and writes the CHANGELOG section from the commits. The workflow reruns the checks, pushes the release commit and the `shnitzel-mode--v<version>` tag, and creates the GitHub Release with the CHANGELOG section as notes, the source archive, the plugin zip and SHA-256 sums. This first release is published by that workflow when this change merges, with no tag pushed by hand. It also covers how an upstream update becomes a release and what each public directory needs. The plugin's `displayName` is now `Shnitzel mode`.

Engine unchanged: pstack-claude v0.9.185 on original pstack 0.15.51; the lock is untouched. Token impact: none; nothing that loads in a session changed.

# 1.18.0

Shnitzel in Claude Code cloud sessions. A cloud session starts on a fresh VM, reads nothing from your own `~/.claude` and does not add marketplaces that a repository declares, so neither the Mac install nor a repo-level `enabledPlugins` entry reaches it. `bin/cloud-setup.sh` builds the locked engine and runs `install.sh --apply claude` there, and [docs/cloud-sessions.md](docs/cloud-sessions.md) gives the setup script to paste into each cloud environment: it clones one tagged release into the folder `scripts/bootstrap.sh` already uses for fetched copies and calls that script before Claude Code starts. The script installs the claude runtime only, leaves OpenTelemetry off and always exits 0, so a network problem gives a session without Shnitzel rather than no session. The doc also covers the claude.ai account plugin route and why it is second (no engine, and a second Stop hook on a computer that ran the installer).

Engine sources fall back to git. The cloud agent proxy refuses codeload.github.com, which `--locked --apply` used for every source tarball, so the build failed there with HTTP 403 (the last four releases were built by hand with `git fetch` and `git archive`). `snapshot()` now tries codeload first and, when that is refused, fetches the exact pinned commit with a shallow `git fetch` and reads the same tree with `git archive`; the extraction, path checks and `.complete` marker are unchanged. `SHNITZEL_GIT_BASE` overrides the git host for tests and mirrors. Measured in a cloud VM: a clean `--locked --apply` builds v0.9.185 in about 9 seconds.

Test fix: the usage report test read `bin/shnitzel-cost` with its default 30-day window over a fixture dated 2026-11-17, so it started failing on main once that date aged out; it now passes `--days 0` like the call above it.

Engine unchanged: pstack-claude v0.9.185 on original pstack 0.15.51; the lock is untouched. Token impact: none; nothing that loads in a session changed.

# 1.17.0

Engine moved to pstack-claude v0.9.185 (`9f54600`), four releases past v0.9.181, still on original pstack 0.15.51 (`aa9d1df`; the port's own pin `b87eb86` is unchanged and carries the same pstack tree). GitHub's API was unreachable from the build environment again, so tags were read with `git ls-remote` and sources taken from public clones at the locked SHAs, then built with `--locked`. The sync is clean with no resolutions and writes no files over the port; the generator, generator check, playbook check and role coverage pass (69 skills). The lock diff is the port tag and SHA only.

Upstream changes that arrive with it, all from the port: the Opening a PR playbook now covers a Claude Code cloud session, where `gh pr create` is refused, by pushing the branch and opening the PR over REST with a command added to `cloud-session-pr-reads.md`, which also records that `gh api --paginate` follows next-page links there. `watch-pr` handles the remaining `cancel-in-progress` cases (cancelled runs held pending through listing lag, re-run ordering by start time, zero-job startup failures still failing at once), and its replay recorder shares `watch-pr`'s own run ordering. The port's own CI no longer lets a later push to main cancel an earlier one. On Codex, an unattended prompt goes through Autonomous run step 2 even without `/loop`, and an active goal in an interactive Codex CLI session counts as able to wake the chat. On Pi, family names resolve to MiniMax models on the `minimax` and `minimax-cn` providers. The generator stamps an OpenCode pointer line into Recall, Reflect, setup-pstack and why.

Overlap with Shnitzel: none that needs a change. Of the five pstack skills Shnitzel names, `poteto-mode` changed only in its PR playbook, its references and its `watch-pr` scripts, and `reflect` gained one OpenCode pointer line. Shnitzel has no PR playbook of its own and does not call `watch-pr`; its PR flow goes through pstack, so the REST fallback and the cancel fixes apply to it without edits. The `models.json` change adds Pi provider tables only; no model role was added or retired, so Shnitzel's role sheet still covers every upstream role. Codex, Pi and OpenCode text changes do not touch the Claude Code path, and the SessionStart routing hook is unchanged.

Token impact: none on always-on text. The Opening a PR playbook grows by one sentence and its cloud-session reference by one paragraph, both loaded only when a PR is opened; the Codex, Pi and OpenCode references load only on those runtimes.

# 1.16.0

Engine moved to pstack-claude v0.9.181 (`e31ac79`), two releases past v0.9.179, still on original pstack 0.15.51 (`aa9d1df`, the port's own pin `b87eb86` carries the same pstack tree). v0.9.180 changed only version strings and a Homebrew note. GitHub's API was unreachable from the build environment again, so tags were read with `git ls-remote` and sources taken from public clones at the locked SHAs, then built with `--locked`. The sync is clean with no resolutions and writes no files over the port; the generator, generator check, playbook check and role coverage pass (69 skills). The lock diff is the port tag and SHA only.

Upstream changes that arrive with it, all from the port: `watch-pr` treats a check cancelled by `cancel-in-progress` as pending while its workflow, or the newer run that replaced it, is still going, instead of reading it as failed; a cancelled run with nothing after it still fails. `show-me-your-work`'s `scripts/log.sh` adds a decision log inside a git worktree to the repository's local `info/exclude`, so it stays out of `git status` without editing `.gitignore`; a log that is already tracked or ignored is left alone. OpenCode gets Recall and session-pickup history, worktree-isolated writers, read-only review and cancel rules, and a `reflect` export by the active session ID; `worktree-audit` also reads OpenCode 2 session metadata. The PowerShell session hook resets the sheet when reading it fails, Pi's Orca child launch is reworked, and the port adds TLA, CI-pin, Renovate and OpenCode smoke tests.

Overlap with Shnitzel: none that needs a change. Of the five pstack skills Shnitzel names, only `show-me-your-work` changed. `feature-flow` writes its decision trail into `04-progress.md`, which is copied from the template and committed when the feature starts, so `log.sh` sees a tracked file and leaves it alone; the new exclude applies only to scratch logs such as `decisions.tsv`. Shnitzel does not call `watch-pr` itself, and its PR flow keeps going through pstack, which now waits instead of stopping on a superseded CI run. OpenCode is not one of Shnitzel's supported runtimes. No upstream model role was added or retired, and the Claude Code path of the SessionStart routing hook is unchanged.

Token impact: none on always-on text. The `show-me-your-work` body grows by one sentence and the OpenCode reference by a few paragraphs, both loaded only when used.

# 1.15.0

Engine moved to pstack-claude v0.9.179 (`c2463a4`), two releases past v0.9.177. The port now pins original pstack 0.15.51 itself (`b87eb86`, whose pstack tree matches `aa9d1df`), so the lock records original 0.15.51 and the three-way sync writes no files over the port. GitHub's API was unreachable from the build environment again, so tags were read with `git ls-remote` and sources taken from public clones at the locked SHAs, then built with `--locked`. The sync is clean with no resolutions; the generator, generator check, playbook check and role coverage pass (69 skills).

`/no-prose` retired as an early adoption. The build marked the 1.14.0 entry `retired` because the port's own pin now carries `skills/no-prose/SKILL.md`, so the entry is deleted and `patches/upstream/early-adoptions.json` is empty; the mechanism stays for the next time. The port maps `.cursor/rules/**` to `.claude/rules/**` itself, the same rewrite Shnitzel used, and still drops `disable-model-invocation`, so the skill's description and behaviour in Claude Code are unchanged. Its body gains the port's per-runtime pointer lines (4.3 KB to 4.7 KB, loaded only when the skill runs).

Upstream changes that arrive with it. From original pstack 0.15.51: `/statechart` draws Lean 4 lemma graphs and proof trees and reports proof gaps, failed steps and custom axioms; the Eval playbook adds matched controls, repeated trials and grading-bias checks; `poteto-help` lists `/no-prose` and a `/reframe` recipe. From the port: Freehand is a skills-only runtime with its own tool mapping (a pointer line in ten skills, including the `reflect` and `show-me-your-work` that Shnitzel names); the per-runtime installer code is split into one adapter per harness under `tools/harnesses/` with stable runtime IDs; Vibe joins the runtimes whose hook honours `PSTACK_SESSION_HOOK=off`; the Codex `loop` mapping gains a wake-up verdict table; and `read-sheet.sh` now drops a CR only when an LF follows it, so a sheet whose `session hook: off` line ends in a lone CR at the end of the file, or in two CRs, no longer reads as off.

Shnitzel adaptation: `bin/doctor.py` read the project sheet with Python's universal newlines, so it reported `project_sheet_hook_off: true` in exactly those two cases while pstack's hook kept injecting its mandate. It now splits lines the way `read-sheet.sh` does, with a contract test for both cases. Shnitzel's own installer writes `session hook: off` with a plain LF, so installed sheets are unaffected. No upstream model role was added or retired; of the five pstack skills Shnitzel names, `poteto-mode`, `reflect` and `show-me-your-work` changed only in runtime pointer lines.

Token impact: none on always-on text. Ten skill bodies that load on demand gain one Freehand pointer line.

# 1.14.0

`/no-prose` from original pstack 0.15.51 (`aa9d1df`) is in the engine now, ahead of the port. The port (pstack-claude v0.9.177, still pinned to original 0.15.48) has not mapped 0.15.51, and its sync denylist stops on the skill's `.cursor/rules/**` path, so a plain bump of the original stays blocked. Instead of bumping `original_version`, Shnitzel adopts that one file early: the rest of the engine stays on original 0.15.50 (`eb55343`), and the lock says so.

How it works: `patches/upstream/early-adoptions.json` pins `skills/no-prose/SKILL.md` at `aa9d1df` by SHA-256 and carries one Shnitzel rewrite, `` `.cursor/rules/**` `` to `` `.claude/rules/**` `` (Claude Code's path-scoped rules). `lib/upstream.py` adds the file to the new side of the three-way sync, so the port's own substitutions (`.cursor/skills/` to `.claude/skills/`), skill generator and denylist still run over it. The lock records it under `early_adoptions` with a status. When the selected original reaches 0.15.51 while the port's pin has not, the entry bridges that newer copy with the same rewrite (and errors if the rewrite no longer matches); once the port's own pin carries the file, the entry retires, the port's mapping wins, and the entry can be deleted. Nothing else from 0.15.51 comes in: the Eval playbook controls, the `poteto-help` rows and the `/reframe` recipe wait for the port.

What `/no-prose` does: audits the agent-facing markdown in a repo (`AGENTS.md`, `CLAUDE.md`, rules, skills, specs), deletes claims that code already enforces, turns enforceable rules into types, lints or tests, then keeps surviving prose only if it beats a blinded ablation (3 replicates for each of 3 conditions per task). Upstream marks it user-typed only (`disable-model-invocation`), but the port's generator drops that key on every public skill so the model can start skills itself, and the same happens here. In Claude Code its 181-byte description joins the skill list like the other 68 pstack skills; the 4.3 KB body loads only when the skill runs. Its trigger is `/no-prose`, so it should rarely start unasked.

How it sits next to Shnitzel: Shnitzel trims what pstack text an agent reads per turn (Direct and Focused skip the router); `/no-prose` trims what a repository makes agents read in the first place. They do not overlap at runtime, and Shnitzel's routing does not change for it. The overlap is with the "promotion out of prose" rule in `learn` and `tune` (a lesson cited three times becomes a skill, lint or gate): those run on the lessons files, `/no-prose` on a whole docs tree, both from pstack's encode-lessons-in-structure principle. The ablation step is expensive, so run it on a repo when the docs feel bloated, not routinely, and point it at a project, not at Shnitzel's own skills.

Token impact: 181 bytes more in Claude Code's skill list (one more description); the admission text is unchanged.

Verified: 58 contract tests (six new), `bin/publish-check.sh`, `scripts/check-all.sh`, `claude plugin validate --strict`, and the full `--locked --apply` engine build in a scratch state directory. The sync is clean (95 files written, no conflicts, no denylist hits), the generator, generator check, playbook check and role coverage pass (69 skills), `no-prose` is listed in the reference inventory, and the lock the build wrote matches the committed one. Not verified: a live session that runs `/no-prose`, macOS.

# 1.13.0

Engine moved to pstack-claude v0.9.177 (`12c3120`), eight tagged releases past v0.9.162 (0.9.164 to 0.9.170 were never tagged), still on original pstack 0.15.50 (`eb55343`) merged over the port's own pin 0.15.48 (`ca782ed`). GitHub's API was unreachable from the build environment again, so tags were read with `git ls-remote` and sources taken from public clones at the locked SHAs, then built with `--locked`. The three-way sync is clean with no resolutions; the generator, generator check, playbook check and role coverage pass (68 skills).

Original pstack 0.15.51 (`aa9d1df`, `/no-prose`, eval playbook controls, a `/reframe` recipe) is held back. The sync's denylist stops on a Cursor path (`.cursor/`) in the new `no-prose` skill that the port has not mapped to Claude Code yet, and the port's own pin is still 0.15.48. It arrives once the port maps it. Until then `--check`, `--build` or `--apply` without `--locked` stop there with nothing changed; `--locked` is the install path.

Upstream changes that arrive with it: a wake-up check before Autonomous run and other unattended work on runtimes whose session cannot wake itself; `watch-pr` keeps a head pending while a first job is queued or an Actions suite is unfinished, no longer cancels a gated merge for Shipping's wake-up limit, and gains replay fixtures; `/reflect` indexes very large transcripts and answers a decision question in the request; `/figure-it-out` and `/show-me-your-work` gain long-run lessons; Vibe as a supported runtime and Pi agents in Rex tabs; `session hook: off` keeps the Antigravity, Copilot and Muse role lines; worktree audit and sheet reader fixes. The PR-review skill changes from the untagged 0.9.164-0.9.169 releases (`get-pr-comments`, `fix-ci`, `blast-radius`, `what-did-i-get-done` moved into scripts) were reverted upstream in #624, so those skills match v0.9.162 and Shnitzel's review flow is unchanged.

Shnitzel adaptations: none needed. No upstream model role was added or retired, and the Claude Code path of the SessionStart routing hook is unchanged. The two pstack skills Shnitzel names that changed (`reflect`, `show-me-your-work`) keep their names and purpose.

Token impact: none on always-on text.

# 1.12.0

Engine moved to pstack-claude v0.9.162 (abedb40) with original pstack 0.15.50 (eb55343) merged over the port's own pin 0.15.48 (ca782ed), and Claude Code turns are now traced locally for later learning. This is a jump of 27 port tags, not one at a time: GitHub's API was unreachable from the build environment, so tags were read with `git ls-remote` and sources taken from public clones at the locked SHAs. The three-way sync is clean with no resolutions; the generator, generator check and playbook check pass (68 skills).

Upstream changes that arrive with it: `/reframe`; Codex spawn schema checks for model and effort, agent lifecycle and resume checkpoints; cloud REST and pagination fallbacks for `watch-pr`, `fix-ci` and `ship-pr`; `PSTACK_SESSION_HOOK=off`; project playbooks from `~/.agents/playbooks/`; Antigravity agent routing and Pi T3/Orca hosts; gitleaks in CI; and `/statechart` Lean 4 proofs from pstack 0.15.50. The `orchestrate` playbook is gone (nothing in Shnitzel used it). Opus-first routing is capped at `xhigh` unless a sheet says otherwise; Shnitzel's highest recommended effort is `high`, so nothing conflicts.

Shnitzel adaptations:

- Retired model roles. Upstream dropped the `how`, `why` and `reflect` panel roles and the architect runners. The installer no longer adds them to model sheets, and on reinstall it removes only retired lines it wrote itself (`inherit-parent`); a value you set is kept.
- Turn traces, on by default with the usage hook. Each tool call becomes a span in `~/.agents/shnitzel/usage/trace-YYYY-MM.jsonl` (tool, duration, ok, subagent, turn); ledger events gain `turn_id`, `turn_at` and `stop_reason`. `bin/shnitzel-trace` (and `/shnitzel-mode:shnitzel-trace`) shows `turns`, `learn --by tier,feature,playbook` (median duration and tokens, tool error rate, completed share, ratings), `rate good|redo|bad`, and `export [--csv]`. No prompt, code or tool content is stored.
- Optional OpenTelemetry. `bin/shnitzel-trace otel on` adds seven `env` keys to Claude Code's `settings.json` (backed up first, refusing to overwrite a value you set) and runs a sink on `127.0.0.1:4328` that accepts OTLP/HTTP JSON, caps bodies at 8 MB, writes daily JSONL files under `~/.agents/shnitzel/otel/` and exits after 12 idle hours. The plugin's SessionStart hook restarts it only after `otel on` and prints nothing. `otel-report` groups API requests by effort, source and model with latency and Claude Code's cost. `otel off` removes exactly those keys. The installer never touches OpenTelemetry, so `install.sh --uninstall` and the A/B script leave it as you set it.
- `bin/doctor.py` reports `claude.trace`: trace files, the `otel on` marker, whether settings point at the local sink, received files, and whether prompt or tool-content logging is on.
- `bin/shnitzel-ab.sh` (Shnitzel off, on and optionally poteto-mode, median tokens and USD) is now in the repository, and [docs/mac-setup.md](docs/mac-setup.md) walks through a locked install, tracing, the A/B run and the data files on a Mac. README setup now uses `--locked`.

Token impact: none on always-on text. The new SessionStart hook outputs nothing. The new command is not model-invocable.

Verified: 52 contract tests (five new), `bin/publish-check.sh`, and a live headless Claude Code 2.1.333 run with `--plugin-dir` and OpenTelemetry pointed at the sink: one turn traced (duration, tokens, one failed Bash call, completed), OpenTelemetry logs and metrics received and reported (effort and model), and no prompt text in the OpenTelemetry files. Claude Code's own trace spans did not arrive in that headless run. Not verified: macOS, an interactive session, a marketplace install.

# 1.11.0

See what each feature costs, with nothing to set up. In Claude Code a usage hook now records the measured token counts of every model call, and `bin/shnitzel-cost` (or `/shnitzel-mode:shnitzel-cost`) shows them per feature and per effort tier with an estimated USD column.

- `scripts/usage.py hook` runs on Stop and SubagentStop. It reads only the new lines of the session transcript (a cursor per file under `~/.agents/shnitzel/usage/cursors`), takes the usage Claude Code already records, and appends one event per API call to `ledger-YYYY-MM.jsonl`: uncached input, cache reads, 5-minute and 1-hour cache writes, output, model, session, subagent or main, and the labels below. Events carry the existing ledger fields, so `bin/budget.py summary` reads them too. A message written in several transcript lines is one event with its final usage. It stores counts and short labels only, never prompts, code, tool output or reasoning, takes about 60 ms, holds a file lock so parallel subagents do not double-count, and logs only an exception type to `errors.jsonl` if anything fails. It never blocks or fails a session.
- Attribution, never guessed: a call is charged to the skill or slash command active when it was sent (`Skill` tool, `/command`, or a `Read` of a `SKILL.md`, which is how the managed CLAUDE.md block loads Shnitzel), counted once the load succeeded; a `Read` of `playbooks/<name>.md` sets the playbook; a new prompt starts a new turn. Subagents inherit the feature active when they ran. Anything unclaimed is `unattributed`. Background subagents can finish writing after their SubagentStop, so every Stop also sweeps the session's `subagents/` folder.
- Effort tier comes from one new line in the `shnitzel-mode` skill: once a tier is chosen the model writes `Shnitzel tier: <tier>`. Direct and Focused turns usually never open the skill, so they show as `not stated`. The always-on admission text is unchanged.
- `bin/shnitzel-cost [--days N] [--by feature,tier,model,playbook,subagent,session_id] [--json]`. USD comes from `config/model-pricing.json` in the plugin (API list prices dated 2026-11-03, keyed without the vendor prefix, cache prices from the listed rates or standard multipliers, fast mode and the Haiku long-prompt rate included). It is labeled an estimate and not a bill; subscriptions are not charged per token. Unpriced models keep their tokens and are marked.
- On by default: `.claude-plugin/plugin.json` declares the hook for marketplace installs, and `install.sh --apply` for `claude` adds the same hook to Claude Code's `settings.json`, touching no other entry and backing the file up first. Uninstall removes only that entry. `--no-usage-hook` skips or removes it, and `touch ~/.agents/shnitzel/usage.off` (or `SHNITZEL_USAGE=off`) stops recording for either. An unreadable `settings.json` is left alone with a warning. The routing hook stays opt-in and separate.
- `bin/doctor.py` reports under `claude.usage` whether the hook is active (installer entry or enabled plugin), opt-out, whether the ledger directory is writable, ledger files, last record and hook errors.
- Not covered: Codex, Gemini, Cowork and Cursor hand no token usage to hooks, so they stay on `bin/budget.py record`.

Token impact: the hook adds no context. The `shnitzel-mode` skill gains one sentence (about 30 tokens, read only when the skill is opened) and each Standard or Deep turn writes one short tier line. The new command is not model-invocable, so it adds no standing description.

Verified: 47 contract tests (eight new), `claude plugin validate --strict`, `bin/publish-check.sh`, and live headless Claude Code 2.1.326 runs with `--plugin-dir`: the manifest hook recorded the main session and a subagent, the installer-written `settings.json` hook (loaded with `--settings`) recorded a session, and `/shnitzel-mode:shnitzel-cost` printed the table. Not verified: an interactive session from a marketplace install, and Claude Code on macOS.

# 1.10.0

Engine moved to pstack-claude v0.9.135 (bc09365), still on original pstack 0.15.36 (c742dd6), the port's own pin and the latest upstream. The three-way sync is clean with no conflicts or resolutions, the generator, generator check and playbook check pass, and no new model role appears.

Upstream changes that arrive with it: poteto-mode's bug-fix playbook gains a focused-fix exception that skips `how`, `why` and `architect` when runtime evidence pins the cause in one subsystem and the fix changes no interface, state, security, concurrency or deployment contract, and it names when `architect` and an independent correctness reviewer are required even for a one-function fix. On Claude Code, `setup-pstack` can write a project sheet, `.claude/pstack-models.md` at the repository root, which replaces the user sheet in that repository, and pstack's session hook reads it. The worktree audit reads compressed Codex sessions, Codex session effort comes from the selected session, and Pi runs Fable 5.2 with Pi 1.5.1 as its oldest supported version. Port v0.9.136 (project playbooks also read from `~/.agents/playbooks/`) is left for the next pull.

Shnitzel adaptations:

- Effort tiers and the focused-fix exception do not fight. A Focused fix never loads pstack, so nothing is skipped twice. At Standard and Deep the exception alone decides the skip; the tier neither forces `how`, `why` and `architect` back nor waives them, and the tier's required reviewers still apply. One sentence in `references/effort.md`, which only Standard and Deep read.
- A project sheet would turn pstack's session mandate back on in its repository, because the installer's `session hook: off` lives in the user sheet. `setup-shnitzel-mode` now gives a project sheet `session hook: off` too, `references/effort.md` says the project sheet is the one to read in that repository, and `bin/doctor.py` reports a project sheet and whether its hook is off. The installer still never writes into a repository.
- Cursor is unchanged: it runs Cursor's own pstack plugin, which the port does not touch.

Token impact: none on the always-on text, and installer output for every runtime is byte-identical to 1.9.0. Standard and Deep read about 90 more tokens in `effort.md`. In pstack, `poteto-mode` grows by one line and the bug-fix playbook by about 550 tokens, read only when Standard or Deep opens it; the exception then saves whole `how`, `why` and `architect` fan-outs on qualifying fixes.

Verified: 39 contract tests (two new for the doctor), `check-all`. Not verified: a live Claude Code session with a project sheet.

# 1.9.0

Official Cursor support. Original pstack is itself a Cursor plugin, so Cursor uses Cursor's own pstack plugin as the engine: no port, no engine build, and pstack's skills keep their native Cursor tool names. Shnitzel joins as a second Cursor plugin.

- `plugins/shnitzel-mode/.cursor-plugin/plugin.json` declares the skills, `shnitzel-agent` and one always-applied rule. No commands (Cursor offers skills in its `/` menu) and no hook. The repository root and the mode folder each gain a `.cursor-plugin/marketplace.json` for team imports.
- `rules/shnitzel-mode.mdc` carries the same admission text as every managed block. Both now come from one function, `admission()` in `lib/install.py`, and a contract test fails if the shipped rule drifts. The Claude Code, Codex, Gemini and Cowork output is byte-identical to 1.8.0.
- `install.sh --apply cursor` links the plugin folder to `~/.cursor/plugins/local/shnitzel-mode` with the usual ownership rules. It is explicit, not part of `all`, writes no model sheet (pstack's setup-pstack owns `~/.cursor/rules/pstack-models.mdc`) and links nothing into `~/.agents/skills`, which Cursor also scans.
- `bin/doctor.py` reports Cursor: the `cursor-agent` binary, the plugin link, whether pstack's model rule exists, and any `shnitzel-mode` or port `poteto-mode` in `~/.agents/skills` or `~/.claude/skills` that Cursor would list beside the plugin's.
- `setup-shnitzel-mode` skips the engine build in Cursor (one sentence), and `references/runtimes.md` gains one Cursor sentence.

Token impact: none for Claude Code, Codex, Gemini or Cowork. In Cursor the always-on cost is the rule (975 bytes, roughly 220 tokens, the same text as other runtimes) plus the plugin's 30 skill descriptions, as with a Claude Code marketplace install. Direct and Focused read nothing else.

Verified: five new contract tests (37 in total), `claude plugin validate --strict`, and Cursor's own `validate-plugins.mjs` with its schemas from cursor/plugins, run by hand against both marketplaces. Not verified: a live Cursor session. Cursor's marketplace keeps pstack current on its own schedule, so in Cursor the engine is not pinned by the lock.

# 1.8.0

Engine moved to pstack-claude v0.9.133 (8074b9f), still on original pstack 0.15.36 (c742dd6), the port's own pin and the latest upstream. The three-way sync is clean with no conflicts or resolutions, the generator, generator check and playbook check pass, and `models.json` names no new role.

Upstream changes that arrive with it: `setup-pstack`'s SKILL.md now describes Claude Code only and moves other runtimes' sheet paths to `references/runtimes.md` (13.4 KB to 9.0 KB, about 1,100 fewer tokens each time setup runs). `setup-shnitzel-mode` still reads it as before, and the skill itself points other runtimes to the new reference. `deslop` compares against the branch base and reverts edits that fail checks, the session-pickup playbook verifies inherited claims before routing, `how` has a fixed simple path, and the worktree audit no longer calls a worktree safe to delete while another PR from its branch is open. Antigravity, Kimi, Grok Build, OMP and OpenCode 2 runtime support arrives too; none touches Shnitzel.

Token impact: across all 67 skill bodies the engine is 720 bytes smaller and the always-listed skill descriptions are unchanged. The Antigravity pointer adds one line (146 bytes, about 35 tokens) to 20 skills, and `poteto-mode` grows by about 100 tokens, so Standard and Deep pay slightly more when they open those skills. Direct and Focused are unchanged: they read no pstack skill and start no delegates.

# 1.7.0

Engine moved to pstack-claude v0.9.128 (79b36d9), built on original pstack 0.15.36 (c742dd6), the port's own pin. The port absorbed the Orchestrate rewrite that 1.5.0 held back, so the three-way sync is clean with no conflicts or resolutions, and the generator, generator check and playbook check pass. Upstream changes that arrive with it: Orchestrate is an agentic playbook and the orch scripts and the `preferences.md` register are gone (no Shnitzel file used them), `notes.md` records the objective, the desktop app shows `todo.md` as a checklist, the Codex prompt stubs are removed, and code shapes flagged as forwarding credentials are removed. `models.json` names no new role, so the default sheet already covers every role.

The installer now adds any role line missing from an existing `pstack-models.md` as `inherit-parent` (panels as `inherit-parent, inherit-parent`). It never changes a line the user wrote, and uninstall still restores the original sheet. This replaces the manual step from 1.5.0: an install from before 1.5.0 gains `thermos reviewers` and `no-comments reviewer` on the next `install.sh --apply`, so those reviewers stop falling back to their stamped default.

Direct and Focused tiers are unchanged: zero delegates and no full router, so the agentic Orchestrate never starts there.
# 1.6.0

Public install. A marketplace install copies only the plugin folder, so the installer, collectors, budget checker and upstream lock were missing on a fresh machine. `scripts/bootstrap.sh` now resolves the distribution: the surrounding checkout when there is one, otherwise a cached copy, otherwise the tagged release matching the plugin version, fetched into `~/.agents/shnitzel/dist`. It never builds the engine or runs the installer; setup does both with consent. Both entry skills fall back to it when they are not inside a checkout. The plugin manifest gains homepage and repository, the plugin folder gains its own README, and `docs/publishing.md` holds the release checklist.

The repository-root marketplace files had stayed at 1.4.0 through the 1.5.0 release. A new contract test now fails when any manifest or marketplace entry disagrees on the version, and CI validates every plugin and the marketplace with `claude plugin validate --strict`.

# 1.5.0

Engine moved to pstack-claude v0.9.117 (8ecae68), built on original pstack 0.15.35, the port's own pin. Clean three-way sync with no conflicts or resolutions, and the generator, generator check and playbook check pass. Original pstack 0.15.36 is not taken yet: it rewrites Orchestrate and deletes the orch scripts, which conflicts with the port's fork of `orchestrate.md`, `scripts/package.json` and the orch scripts. It comes in when the port absorbs it.

The `hld` and `feature-flow` skills now describe `interrogate` as it works since port 0.9.112: adversaries run through arena worktrees and only findings a run proves survive.

The default model sheet now carries `thermos reviewers` and `no-comments reviewer` (new roles in port 0.9.115 and 0.9.117) as `inherit-parent`. Without those lines both skills fell back to their stamped default and could spawn reviewers on a higher tier than the session. An existing sheet is left untouched; add the two lines by hand to get the same behaviour. `bin/upstream-check.sh` now refuses a candidate whose `models.json` names a role the default sheet does not cover, so the next new role is caught at sync time.

Direct and Focused tiers are unchanged: both allow zero delegates, so neither the two thermos reviewers nor the comment-sicko subagent start there. Deep's two reviewers match thermos.

`docs/acceptance.md` and `evals/acceptance.json` still record the 1.4 run on v0.9.101; they are evidence of that run, not of this engine.

# 1.4.0

Effort-aware admission, current original pstack over the released port, immutable candidate activation and rollback, owned installation, runtime-specific roles, atomic budget accounting and strict unsupported-cap rejection, collector coverage and completed-check readiness. See docs/acceptance.md for evidence and remaining runtime gaps.

# Changelog

## 1.3.0

Two defects found by a deliberate hunt through the collectors, both of the worst class for a monitoring tool, because both were silent.

**A failing pull request reported as ready to merge.** `statusCheckRollup` returns two different node types. A CheckRun carries `conclusion`; a StatusContext carries `state` and no conclusion at all. The filter read only `conclusion`, so in any repository whose CI posts commit statuses rather than checks, every failing run was invisible. Worse than a miss: with zero failures seen and an approving review, the same pull request then matched the approved-and-green rule and was reported as waiting only on your merge. The watch actively recommended merging a red build. Fixed to read whichever field is present, and `error` added to the failing set.

**A permanent false stall.** `stage_since` written as a full timestamp rather than a bare date produced an unparseable string, which fell through to a 9999 day age and reported a severity 4 stall forever. Dates are now normalised, and a genuinely unreadable date is reported as `feature_bad_date` rather than as very old, because absence of data and a real finding should never look the same.

## 1.2.0

Two documents rather than code. `docs/adoption.md` covers what compounds, what does not, what decays if neglected, the order to turn things on, the three habits that carry the whole thing, and the quarterly ritual for absorbing a new pstack release without letting the overlay drift into a fork.

`docs/architecture-review.md` is a critical review of this kit written to the harsh-review standard: prose is a request rather than a guarantee, MCP tools bypass every shell-level guard, no skill has an eval, fixtures are not reality, the severity model was tuned at a scale far below the real one, and scoping detects rather than prevents.

One bug found by that review and fixed. `bin/scope-check.sh` used `md5sum`, which does not exist on macOS, so every scope finding would have had an empty fingerprint and been suppressed permanently after its first report. Replaced with a portable hash that falls back through `md5` to `cksum`, and verified across all three branches.

## 1.1.0

Platform domains. Seventeen domain cards covering Argo CD, Kubernetes, OpenShift, Helm, Terraform, Vault, GitHub Actions, Jenkins, GitLab CI, Nexus, Artifactory, container registries, AWS, Azure, GCP, Oracle Cloud and observability. Each carries read-only commands, signals with severity, the dry run, the exact rollback, platform-specific stop rules and the real failure modes. The playbooks stay vendor-neutral and the cards carry the specifics.

Three skills where the workflow genuinely differs: `gitops`, `artifact-registry`, `cluster-upgrade`.

`bin/domain-scan.sh`, a fifth collector, probes whichever platforms are configured and feeds the same digest. Every probe is read-only and skips silently when its CLI is absent, so nothing is a hard dependency. Clouds are not polled by design.

## 1.0.0

First public release. Genericised for use by someone other than its author: identity moved out of the skill prose, absolute paths replaced with placeholders, and `bin/publish-check.sh` added so the next release cannot regress that. Licence, notice, contributing guide and a capabilities list added. CI runs the publish check, proves the collectors survive an empty config, and proves the installer dry run writes nothing.

## 0.4.0

Ten more use cases. Manager work: `team-pulse`, `one-on-one`, `exec-update`, `oncall-handover`. Platform work: `dep-sweep`, `migration`, `access-review`, `cost-review`, `slo-review`, `postmortem-actions`.

Scoping. Knowledge now has three tiers with one home each, promotion upward costs a named second instance, and `bin/scope-check.sh` reports four leak classes into the same digest. Acceptance criteria, metrics, dates, rejected alternatives, customer detail, drafts and velocity never move sideways between features.

## 0.3.0

Renamed from amit-mode. Feature lifecycle added: `feature-flow` owns idea, PRD, HLD, shipped and retro, and hands plan and build to pstack. Per-feature ledgers in the repository with a written gate at each stage, plus `bin/feature-scan.sh`. Learning layer added: repo profiles, scoped lessons, and the open-age measurement that `tune` runs on.

## 0.2.0

The watch harness. `bin/gh-collect.sh` gathers deterministically in shell with no model attached, dedupe by id plus fingerprint means only what changed is reported, and the whole thing is read-only by construction. Schedules for Cowork scheduled tasks, launchd and cron.

## 0.1.0

Core. Runtime primitive map for Claude Code, Cowork, Codex, Gemini CLI and local models. Model roles instead of vendor slugs. An always-stop list stricter than pstack's. Playbooks for platform change, pipeline fix, incident, lock-in and handoff.
