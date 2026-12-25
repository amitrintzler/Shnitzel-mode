# Shnitzel in Codex

Codex gets Shnitzel in two layers. The plugin gives you the skills; the installer adds the admission block to `AGENTS.md` and points it at the locked pstack engine. Use both for the same behaviour as Claude Code.

## 1. The skills, from the marketplace

```bash
codex plugin marketplace add amitrintzler/shnitzel-mode --ref shnitzel-mode--v1.28.0
codex plugin add shnitzel-mode@shnitzel-mode
codex plugin list                  # shows shnitzel-mode and its version
```

Codex reads this repository's `.agents/plugins/marketplace.json`. `--ref` pins a tested release; leave it out to follow main. To move to a newer release later, run `codex plugin marketplace upgrade shnitzel-mode`, or add the marketplace again with the new tag.

The Codex plugin carries the skills only (`plugins/shnitzel-mode/.codex-plugin/plugin.json`). It has no hooks, because the OpenAI directory does not accept plugins with lifecycle hooks, and on its own it does not change how Codex routes a request.

## 2. Admission and the engine, from a checkout

```bash
git clone https://github.com/amitrintzler/shnitzel-mode.git ~/src/shnitzel-mode
cd ~/src/shnitzel-mode
git checkout shnitzel-mode--v1.28.0
bin/upstream-check.sh --locked --apply     # builds the exact pstack engine in config/upstream-lock.json
./install.sh codex                         # dry run: shows every change
./install.sh --apply codex
bin/doctor.py
```

`--apply codex` writes one marked block into `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), links the Shnitzel skills into `~/.agents/skills`, and writes the Codex model sheet `pstack-models.md` next to `AGENTS.md`. The block tells Codex to pick an effort tier before any pstack workflow runs. `./install.sh --uninstall --apply codex` removes exactly what it added.

You can use the checkout without the plugin: the installer's skill links are enough. Use the plugin when you want Codex's own plugin list to show and update Shnitzel.

## What works and what is not proven

- **Tested:** contract tests for the installer's Codex block and model sheet; an acceptance run on Codex 0.163.0 in an isolated toolchain (direct answer, compact approach choice, authorization risk, a focused edit). See [acceptance](acceptance.md).
- **Not yet:** the full multi-scenario comparison in a live Codex session, and the marketplace install above on a clean machine.
- **Cost tracking:** Codex hooks do not hand over token counts, so `bin/shnitzel-cost` has nothing to read. Use `bin/budget.py record` by hand.
- **Budgets:** Codex goals and continuation budgets are not exact token caps; a hard-budget request stops before execution, as in every runtime without enforcement.

[Runtime adapters](runtimes.md) has the detail for every runtime.
