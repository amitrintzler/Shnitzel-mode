# Shnitzel in Cursor

In Cursor, pstack comes from Cursor itself and Shnitzel adds its admission on top. You install two plugins.

## 1. pstack, from Cursor's marketplace

Open **Customize**, find **pstack** in the Marketplace and select **Install** (user scope). That is Lauren Tan's original pstack, the same upstream that `config/upstream-lock.json` records as `original_version`, not the cross-runtime port the other runtimes use. Cursor plugins cannot declare a dependency on another plugin, so pstack is a separate install; without it Shnitzel still answers directly and runs focused work, but standard and deep work have no pstack workflows to load. `setup-pstack` is optional: it writes `~/.cursor/rules/pstack-models.mdc`, and until then pstack uses its upstream default models.

## 2. Shnitzel, with one command

In a Cursor chat:

```text
/add-plugin https://github.com/amitrintzler/shnitzel-mode
```

Cursor imports this repository as a marketplace (it reads `.cursor-plugin/marketplace.json` at the root); install **shnitzel-mode** from it. The plugin brings the Shnitzel skills, the `shnitzel-agent` agent and one always-applied rule, `rules/shnitzel-mode.mdc`, which holds the same admission text as the other runtimes' managed block (a contract test keeps them identical). Nothing to build or configure. Cursor pins the import to the commit it fetched; to move to a newer release, remove the imported marketplace and run `/add-plugin` again.

**Teams and Enterprise:** an admin can import this repository as a team marketplace in Customize and mark Shnitzel, and the marketplace pstack, as **Required**; they then install for every developer with no step at all.

**From a checkout** (to pin an exact release, or for development):

```bash
git clone https://github.com/amitrintzler/shnitzel-mode.git ~/src/shnitzel-mode
cd ~/src/shnitzel-mode
git checkout shnitzel-mode--v1.23.0
./install.sh --apply cursor      # links plugins/shnitzel-mode to ~/.cursor/plugins/local/shnitzel-mode
```

Restart Cursor (or **Developer: Reload Window**). `./install.sh --uninstall --apply cursor` removes the link.

**Listing in the Cursor Marketplace** makes step 2 a search-and-install like pstack. That is a submission at cursor.com/marketplace/publish by the repository owner; every plugin is reviewed by hand.

## What works and what is not proven

- **Tested:** contract tests and Cursor's own `validate-plugins.mjs` (from cursor/plugins, run against this repository) cover the manifests and the installer.
- **Not yet:** a live Cursor session has not been run with Shnitzel, so neither `/add-plugin` on this repository nor the rule in use is verified. Treat Cursor as untested in use until one has.
- **Version drift:** Cursor's marketplace serves its current pstack, which can be newer than the release Shnitzel was checked against.
- **Duplicates:** Cursor also scans `~/.agents/skills` and `~/.claude/skills`. If another runtime's install put `shnitzel-mode` or the port's `poteto-mode` there, Cursor shows them beside the plugin's copies; `bin/doctor.py` lists them.
- **No hooks, no cost tracking:** nothing ships as a Cursor hook or MCP server, so `bin/shnitzel-cost` has no Cursor data. Use `bin/budget.py record` by hand.

[Runtime adapters](runtimes.md) has the detail for every runtime.
