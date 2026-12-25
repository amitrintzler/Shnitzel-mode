# Shnitzel mode privacy policy

Shnitzel mode is an open-source plugin by Amit Rintzler. The maintainer runs no server and receives no data from it.

## What is recorded on your computer

In Claude Code, the Stop and SubagentStop hooks read the session transcript and write to `~/.agents/shnitzel/usage`: token counts, estimated cost, model name, time and duration, tool names and whether they succeeded, session and turn ids, the skill or command, playbook and effort tier, and your own good / redo / bad ratings. Tool and command names can reveal which services you use. Prompts, replies, code, file contents, tool input and tool output are not written.

If you run `shnitzel-trace otel on`, Claude Code's own OpenTelemetry is also saved on your computer. Those files hold whatever Claude Code exports, which may include account identifiers. `shnitzel-trace otel off` stops it.

## What is sent, and when

Nothing is sent unless a destination is configured on the computer or in its environment:

- a git repository (`shnitzel-central setup-git`, or `SHNITZEL_CENTRAL_GIT`),
- Langfuse (`shnitzel-central setup`, `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`, or a cloud environment's proxy setting), or
- an OTLP endpoint (`SHNITZEL_OTLP_TRACES_URL`).

The usage records above, plus where they ran (`mac`, `cloud`, `linux`, `windows`) and the plugin version, then go to that destination under its operator's terms. Turn sending off with `SHNITZEL_CENTRAL=off` or `touch ~/.agents/shnitzel/central/off`.

## Other network use

Setup and engine builds download the tagged Shnitzel release, the pinned pstack sources and npm packages. Skills you invoke may use your own `git` and `gh` credentials to read your repositories. Your coding agent's own data handling is covered by its provider's policy.

## Keeping and deleting

Records stay until you delete them. Delete `~/.agents/shnitzel` to remove the local copy, and delete records at any destination you configured. Turn recording off with `touch ~/.agents/shnitzel/usage.off`.

## Contact

Open an issue at https://github.com/amitrintzler/shnitzel-mode/issues.
