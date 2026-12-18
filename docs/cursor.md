# Shnitzel in Cursor

In Cursor, pstack comes from Cursor itself and Shnitzel adds its admission on top. You install two plugins.

## 1. pstack, from Cursor's marketplace

Install Cursor's own **pstack** plugin from the Cursor marketplace. That is original pstack, the same upstream that `config/upstream-lock.json` records as `original_version`, not the cross-runtime port the other runtimes use. Run its `setup-pstack` once: it writes `~/.cursor/rules/pstack-models.mdc`. Until it does, pstack uses its upstream default models.

## 2. Shnitzel, from a checkout

```bash
git clone https://github.com/amitrintzler/shnitzel-mode.git ~/src/shnitzel-mode
cd ~/src/shnitzel-mode
git checkout shnitzel-mode--v1.21.0
./install.sh cursor              # dry run
./install.sh --apply cursor
bin/doctor.py
```

`--apply cursor` links `plugins/shnitzel-mode` to `~/.cursor/plugins/local/shnitzel-mode`. Restart Cursor. The plugin brings the Shnitzel skills, the `shnitzel-agent` agent and one always-applied rule, `rules/shnitzel-mode.mdc`, which holds the same admission text as the other runtimes' managed block (a contract test keeps them identical). No engine build is needed for Cursor. `./install.sh --uninstall --apply cursor` removes the link.

**Teams and Enterprise:** an admin can import this repository as a team marketplace; its root `.cursor-plugin/marketplace.json` lists the plugin.

## What works and what is not proven

- **Tested:** contract tests and Cursor's plugin validator cover the manifests and the installer.
- **Not yet:** a live Cursor session has not been run with Shnitzel. Treat Cursor as untested in use until one has.
- **Version drift:** Cursor's marketplace serves its current pstack, which can be newer than the release Shnitzel was checked against.
- **Duplicates:** Cursor also scans `~/.agents/skills` and `~/.claude/skills`. If another runtime's install put `shnitzel-mode` or the port's `poteto-mode` there, Cursor shows them beside the plugin's copies; `bin/doctor.py` lists them.
- **No hooks, no cost tracking:** nothing ships as a Cursor hook or MCP server, so `bin/shnitzel-cost` has no Cursor data. Use `bin/budget.py record` by hand.

[Runtime adapters](runtimes.md) has the detail for every runtime.
