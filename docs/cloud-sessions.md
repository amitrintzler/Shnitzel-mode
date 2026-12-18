# Shnitzel in Claude Code cloud sessions

A cloud session (claude.ai/code, the desktop and mobile apps, `claude --cloud`, cloud scheduled tasks) starts on a fresh VM. It reads the repository's own `CLAUDE.md`, `.claude/skills/` and single-repository hooks, but nothing from your `~/.claude`, and it does not add marketplaces that a repository lists in `.claude/settings.json`, because that needs the workspace trust dialog the session never shows. So a Mac install does not follow you to the cloud, and a repo-level `enabledPlugins` entry does nothing there.

The reliable place is the cloud environment's **setup script**. It runs before Claude Code starts, so the admission block in `~/.claude/CLAUDE.md`, the skill links and the usage hook are all in place for the first turn, in every repository that uses that environment. Environments are cached, so the build runs once per cached image, not on every session.

## Set it up (once per environment)

At claude.ai/code, open the environment menu, edit each cloud environment you use (for example `Default` and a per-repository one), and paste this as its setup script:

```bash
#!/bin/bash
# Shnitzel mode in every cloud session that uses this environment.
ref=shnitzel-mode--v1.18.0
dist="$HOME/.agents/shnitzel/dist/1.18.0"
if [ ! -f "$dist/modes/shnitzel-mode/install.sh" ]; then
  rm -rf "$dist"
  git clone -q --depth 1 --branch "$ref" https://github.com/amitrintzler/my-stack.git "$dist" || exit 0
fi
"$dist/modes/shnitzel-mode/bin/cloud-setup.sh" || true
```

It clones one tagged release (so a session never picks up an untested `main`), builds the engine recorded in `config/upstream-lock.json`, and runs `install.sh --apply claude`. It never fails the session: on any error it logs a `shnitzel cloud-setup:` line and the session starts without Shnitzel. The clone lands where `scripts/bootstrap.sh` looks for a fetched distribution, so a marketplace install of the plugin finds the same copy. The setup script is visible to anyone who uses the environment; it holds no secret.

Network: the default "Trusted" access level allows github.com. The cloud agent proxy may refuse codeload.github.com; the engine build then fetches the exact pinned commits with `git fetch` instead (1.18.0 and later).

To move to a new release, change the two version strings and start a new session.

## Check it in a session

Ask Claude to run:

```bash
~/.agents/shnitzel/dist/1.18.0/modes/shnitzel-mode/bin/cloud-setup.sh --check
```

It prints the active engine and whether the usage hook is on. `bin/shnitzel-cost` and `bin/shnitzel-trace turns` from the same folder show the turns of that session. The ledger lives on the cloud VM and disappears with it; it does not reach your Mac's ledger.

## Other routes, and why they are second

- **Plugin on your claude.ai account.** Add the `amitrintzler/my-stack` marketplace at claude.ai/customize/plugins and turn on `shnitzel-mode`. Every cloud session then gets the plugin's skills and hooks without a setup script, but not the engine: the plugin's `shnitzel-mode` skill tells the model to run `setup-shnitzel-mode` first, which is a build inside your session's time. The same plugin also syncs to terminal sessions on any computer signed in to that account, as `shnitzel-mode@synced`. On a computer that already ran `install.sh --apply claude`, that is a second Stop hook and a second copy of the skills; the usage hook's cursor and lock keep the ledger mostly free of duplicates, but turn one of them off there (`claude plugin disable shnitzel-mode@synced`, or reinstall with `--no-usage-hook`).
- **A SessionStart hook in each repository.** It runs after Claude Code has started, so the first session on a fresh VM misses `~/.claude/CLAUDE.md`, and threads in a Claude project skip repository hooks. Use it only for an environment you cannot edit.
