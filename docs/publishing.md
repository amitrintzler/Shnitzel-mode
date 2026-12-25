# Releasing and publishing Shnitzel

How a change becomes a release that anyone can install, and how to list Shnitzel in the public directories. This repository is its own marketplace: `.claude-plugin/marketplace.json` (Claude Code), `.agents/plugins/marketplace.json` (Codex) and `.cursor-plugin/marketplace.json` (Cursor) list the plugin under the marketplace name `shnitzel-mode`, so the install is `claude plugin marketplace add amitrintzler/shnitzel-mode` and `claude plugin install shnitzel-mode@shnitzel-mode`.

## Versions

Semver, on the version in the plugin's `plugin.json`:

- **Major:** an install or upgrade needs a manual step, or a published command, file location or default changes incompatibly.
- **Minor:** a new engine pin (upstream pstack or port update), a new skill, command or runtime, or a change in what loads into a session.
- **Patch:** fixes that change nothing in how Shnitzel is installed or used. Docs alone are not released.

Claude Code keeps users on their copy until the version changes, so every release bumps it. The release workflow does this on its own, as below.

## The release cycle

Releases are automatic. Every push to main runs `.github/workflows/release.yml`, which asks `bin/release.py plan` whether the merged changes ship:

- **Released:** anything an install gets, meaning `plugins/` (skills, hooks, commands, agents, rules, scripts), `bin/`, `lib/`, `config/` (including the upstream lock), `patches/`, `schedules/`, `install.sh` and the marketplace files.
- **Not released:** `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `CAPABILITIES.md`, `NOTICE.md`, `LICENSE`, the plugin's README, `docs/`, `tests/`, `evals/` and `.github/`. A merge that touches only these changes nothing a user gets, so the workflow stops after the decision.

When something ships, the workflow:

1. **Picks the version.** It reads the commit subjects since the last `shnitzel-mode--v*` tag, using [Conventional Commits](https://www.conventionalcommits.org): a `!` after the type (`feat!:`, `fix(hooks)!:`) or `BREAKING CHANGE` in a body is **major**; `feat:` or a changed `config/upstream-lock.json` is **minor**; anything else is **patch**. A merge that already raised the version itself (with `bin/release.py bump X.Y.Z` and a written CHANGELOG section) is released as that version instead.
2. **Writes the release.** `bin/release.py auto` runs the same rewrite as `bump` (the three plugin manifests, both versioned marketplace files and the version lines and release tags in `README.md`, `CAPABILITIES.md`, `docs/architecture.md`, `docs/mac-setup.md`, `docs/codex.md`, `docs/cursor.md` and the `docs/cloud-sessions.md` setup script) and writes the CHANGELOG section from the commit subjects, the new engine pin when the lock changed, and the shipping files that changed.
3. **Checks it.** `bin/release.py check`, `bin/publish-check.sh`, the behavior contracts and strict plugin validation. If any fails, nothing is pushed or published.
4. **Publishes it.** It pushes the `chore(release): Shnitzel X.Y.Z` commit to main, pushes the annotated tag `shnitzel-mode--vX.Y.Z`, and creates the GitHub Release `Shnitzel X.Y.Z` with the CHANGELOG section as notes and three assets: the source archive, the plugin folder as a zip (loadable with `claude --plugin-url`) and their SHA-256 sums.

The workflow pushes with the repository's own token, so its commit and tag do not start another run. Runs queue rather than overlap. If main has moved on by the time a run pushes, the push fails and the next merge releases everything since the last tag.

So the work of a release is the commit message. Write `feat:` for a new skill, command, runtime or behaviour, `fix:` for a correction, and mark an incompatible change with `!`. When the release deserves hand-written notes (an upstream pull with token impact, a migration), raise the version in the PR with `bin/release.py bump X.Y.Z` and write the section; the workflow then releases it as it is.

Before merging, the same checks run locally:

```bash
bin/release.py check
bin/release.py plan        # what a merge of this branch's commits would release, measured from the last tag
bash bin/publish-check.sh
python3 -m unittest discover -s tests -v
claude plugin validate --strict ./plugins/shnitzel-mode
claude plugin validate .
```

CI runs them on every push and pull request.

**Dry run.** Every push to a branch other than main runs the release workflow as a dry run, with the last main commit standing in for the last release, so its summary says what merging the branch would release. **release > Run workflow** with `dry_run` does the same on demand; on any branch but main a run is always dry. A dry run plans, bumps, checks, tags locally and builds the assets, then keeps them as a run artifact; it pushes and publishes nothing. `pretend_release_at` treats an earlier commit as the last release, to exercise the automatic bump before there is one.

**By hand.** A maintainer can still push a tag with `claude plugin tag --push` from `plugins/shnitzel-mode`; the workflow then releases that tag if it is on main and has no release yet. The **Run workflow** button on the release workflow re-runs the decision for main, for example after a failed run.

**After a release**, install it the way a stranger would, on a machine with no checkout:

```bash
claude plugin marketplace add amitrintzler/shnitzel-mode
claude plugin install shnitzel-mode@shnitzel-mode
```

Run `/setup-shnitzel-mode`, confirm the bootstrap reports `fetched`, the engine builds and `bin/doctor.py` finds it. Existing users get it with `claude plugin update shnitzel-mode@shnitzel-mode`, or by themselves if they turned on auto-update for this marketplace.

The tag matters beyond the GitHub Release: `scripts/bootstrap.sh` fetches the distribution at exactly `shnitzel-mode--v<plugin version>`, and the cloud setup script clones that tag, so a version on main without its tag cannot be set up from a marketplace install. Never reuse a version or move a tag; fix a bad release with the next one.

## From an upstream update to a release

1. The upstream workflow (four times a day, and on a merged pipeline fix) does steps 2 and 3 on its own and commits the new lock straight to main, which releases it; it opens a PR only when main refuses the push or `UPSTREAM_ADOPT` is `pr`. See [upstream updates](upstream-sync.md#the-upstream-workflow). By hand: `bin/upstream-check.sh --check` compares the latest pstack and port releases with `config/upstream-lock.json`.
2. To take an update, run `bin/upstream-check.sh --build` (and `--apply` to activate it locally). It builds a separate candidate from pristine sources and refuses to activate on a conflict, an undeclared fork, a denylist violation, a broken link or a generator error. [Upstream updates](upstream-sync.md) has the details.
3. Commit the new lock in a PR. Merging it is a minor release on its own, with the new engine pin in the generated notes. For the fuller entry earlier releases had (the upstream changes that arrive, overlap with Shnitzel's own skills, token impact), run `bin/release.py bump X.Y.Z` in the PR and write the section by hand.

## Public directories

Your own marketplace (this repository) is published as soon as it is public; there is no submission. The directories below are optional and each needs the maintainer.

- **Anthropic's directory** (claude.ai, Cowork, and Claude Code through account sync): submit from the developer portal at claude.ai/directory/manage, which needs a paid claude.ai plan. Run the plugin pre-submission checklist on claude.com first; the portal applies rules that `claude plugin validate` does not. Each version is reviewed before it is published. Only some components load on claude.ai and in Cowork; Shnitzel's scripts, hooks and managed instruction block are for Claude Code. Add a square PNG icon, 512 to 2048 px, at `plugins/shnitzel-mode/.claude-plugin/icon.png` before the first submission, because the directory takes the icon once. Anthropic's official marketplace takes no open submissions.
- **OpenAI** (ChatGPT and Codex directory): plugins with lifecycle hooks are not eligible. The hooks live only in the Claude Code manifest (`.claude-plugin/plugin.json`); the Codex manifest lists skills only.
- **Cursor:** the plugin carries `.cursor-plugin/plugin.json` and the root `.cursor-plugin/marketplace.json`. The official Cursor Marketplace lists manually reviewed plugins; Teams and Enterprise admins can import this repository. Confirm the current submission route before submitting, because Cursor has changed it.

Before listing widely, tell Lauren Tan and Michael Denyer: Shnitzel turns off pstack's automatic session hook, and their users will meet that behaviour. Keep the description an overlay on pstack, never official pstack; NOTICE.md carries the attribution and must ship unchanged.
