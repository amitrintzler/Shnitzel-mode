# Releasing and publishing Shnitzel

How a change becomes a release that anyone can install, and how to list Shnitzel in the public directories. This repository is its own marketplace: `.claude-plugin/marketplace.json` (Claude Code), `.agents/plugins/marketplace.json` (Codex) and `.cursor-plugin/marketplace.json` (Cursor) list the plugin under the marketplace name `shnitzel-mode`, so the install is `claude plugin marketplace add amitrintzler/shnitzel-mode` and `claude plugin install shnitzel-mode@shnitzel-mode`.

## Versions

Semver, on the version in the plugin's `plugin.json`:

- **Major:** an install or upgrade needs a manual step, or a published command, file location or default changes incompatibly.
- **Minor:** a new engine pin (upstream pstack or port update), a new skill, command or runtime, or a change in what loads into a session.
- **Patch:** fixes and docs that change nothing a session loads.

Claude Code keeps users on their copy until the version changes, so every release bumps it. Never reuse a version or move a tag.

## The release cycle

1. **Prepare the release PR.** On a branch, run `bin/release.py bump X.Y.Z`. It writes the version into the three plugin manifests, both versioned marketplace files and the version lines in `README.md`, `CAPABILITIES.md`, `docs/architecture.md`, `docs/mac-setup.md` and the `docs/cloud-sessions.md` setup script, and adds a `# X.Y.Z` heading to the CHANGELOG. Replace its placeholder with what changed, what it means for an install, the engine pin and the token impact, the way earlier entries do.
2. **Check locally.**

   ```bash
   bin/release.py check
   bash bin/publish-check.sh
   python3 -m unittest discover -s tests -v
   claude plugin validate --strict ./plugins/shnitzel-mode
   claude plugin validate .
   ```

   CI runs the same checks on every push and pull request.
3. **Merge to main** once CI is green.
4. **Tag the merge commit** from an up-to-date main. `claude plugin tag` checks that `plugin.json` and the marketplace entry agree, needs a clean tree and refuses an existing tag:

   ```bash
   git switch main && git pull
   cd plugins/shnitzel-mode
   claude plugin tag --push       # creates and pushes shnitzel-mode--vX.Y.Z
   ```

5. **The release workflow publishes.** Pushing the tag runs `.github/workflows/release.yml`. It checks that the tag matches the version everywhere and that the commit is on main, reruns the checks and validation, and creates the GitHub Release `Shnitzel X.Y.Z` with the CHANGELOG section as its notes and three assets: the source archive, the plugin folder as a zip (loadable with `claude --plugin-url`) and their SHA-256 sums. If any check fails, nothing is published; fix it in a new patch release rather than moving the tag.
6. **Install it the way a stranger would**, on a machine with no checkout:

   ```bash
   claude plugin marketplace add amitrintzler/shnitzel-mode
   claude plugin install shnitzel-mode@shnitzel-mode
   ```

   Run `/setup-shnitzel-mode`, confirm the bootstrap reports `fetched`, the engine builds and `bin/doctor.py` finds it. Existing users get it with `claude plugin update shnitzel-mode@shnitzel-mode`, or by themselves if they turned on auto-update for this marketplace.

The tag matters beyond the GitHub Release: `scripts/bootstrap.sh` fetches the distribution at exactly `shnitzel-mode--v<plugin version>`, and the cloud setup script clones that tag, so a version on main without its tag cannot be set up from a marketplace install.

## From an upstream update to a release

1. `bin/upstream-check.sh --check` compares the latest pstack and port releases with `config/upstream-lock.json`. A scheduled sync can run it daily; it only reports.
2. To take an update, run `bin/upstream-check.sh --build` (and `--apply` to activate it locally). It builds a separate candidate from pristine sources and refuses to activate on a conflict, an undeclared fork, a denylist violation, a broken link or a generator error. [Upstream updates](upstream-sync.md) has the details.
3. Commit the new lock in a release PR with a minor bump. Its CHANGELOG entry names the new port and pstack versions, the upstream changes that arrive with them, any overlap with Shnitzel's own skills and the token impact.
4. Continue from step 2 of the release cycle.

## Public directories

Your own marketplace (this repository) is published as soon as it is public; there is no submission. The directories below are optional and each needs the maintainer.

- **Anthropic's directory** (claude.ai, Cowork, and Claude Code through account sync): submit from the developer portal at claude.ai/directory/manage, which needs a paid claude.ai plan. Run the plugin pre-submission checklist on claude.com first; the portal applies rules that `claude plugin validate` does not. Each version is reviewed before it is published. Only some components load on claude.ai and in Cowork; Shnitzel's scripts, hooks and managed instruction block are for Claude Code. Add a square PNG icon, 512 to 2048 px, at `plugins/shnitzel-mode/.claude-plugin/icon.png` before the first submission, because the directory takes the icon once. Anthropic's official marketplace takes no open submissions.
- **OpenAI** (ChatGPT and Codex directory): plugins with lifecycle hooks are not eligible, so the Codex manifest keeps `hooks/hooks.json.disabled` disabled.
- **Cursor:** the plugin carries `.cursor-plugin/plugin.json` and the root `.cursor-plugin/marketplace.json`. The official Cursor Marketplace lists manually reviewed plugins; Teams and Enterprise admins can import this repository. Confirm the current submission route before submitting, because Cursor has changed it.

Before listing widely, tell Lauren Tan and Michael Denyer: Shnitzel turns off pstack's automatic session hook, and their users will meet that behaviour. Keep the description an overlay on pstack, never official pstack; NOTICE.md carries the attribution and must ship unchanged.
