---
name: shnitzel-trace
description: Show recent Shnitzel turn traces, the learning summary, or rate the latest turn
disable-model-invocation: true
allowed-tools: Bash(python3:*)
---

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/trace.py" $ARGUMENTS` (the script is `scripts/trace.py` in this plugin's folder; with no arguments use `turns`) and show its output exactly as printed, in a code block, with no commentary. Subcommands: `turns [--days N]`, `learn [--by tier,feature,playbook,model]`, `rate good|redo|bad`, `otel status`, `otel-report`.
