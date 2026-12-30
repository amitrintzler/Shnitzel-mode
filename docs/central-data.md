# One place for every session's data

Each computer and cloud VM keeps its own Shnitzel ledger in `~/.agents/shnitzel/usage/`. A cloud VM's ledger disappears with the VM, and your Mac's ledger never sees it. `bin/shnitzel-central` sends every Claude Code session's records to one place you choose, so one view shows the Mac and every cloud session together. There are two kinds of destination, and you can use either or both:

- **Langfuse, or any OpenTelemetry endpoint:** a hosted trace view with charts.
- **A git repository you own:** no cloud service; the same reports you run locally, over every session.

## What is sent

Exactly what the local ledger holds, and nothing more:

- one trace per turn, named after the feature (`turn: bug-fix`), with the session id, effort tier, Shnitzel version, the runtime (`claude_code`) and where it ran (`mac`, `cloud`, `linux`, `windows`; never a host name);
- one generation per model call: model, input, output, cache read and cache write tokens, and the estimated USD from [model-pricing.json](../plugins/shnitzel-mode/config/model-pricing.json);
- one span per tool call: tool name, duration and whether it succeeded.
- the repository (`owner/name`) of each call, only when it is on your approved list (see [Which repository](#which-repository)).

Never prompts, code, file paths, tool input or output, reasoning, or the name of a repository you did not approve: the ledger never stores them, so they cannot be sent. Data leaves as OpenTelemetry traces over OTLP/HTTP JSON.

## Which repository

Usage records carry a repository name only for repositories you list, so work repositories stay out. The list is empty until you add to it, and while it is empty the hook does not even ask git. For a listed repository the hook reads only the folder's `origin` remote and records `owner/name`; for any other folder it records no repository at all, locally or at any destination.

```bash
bin/shnitzel-repos add amitrintzler/shnitzel-mode   # one repository
bin/shnitzel-repos add 'amitrintzler/*'             # every repository of one owner (quote the *)
bin/shnitzel-repos remove 'amitrintzler/*'
bin/shnitzel-repos                                  # the list, and whether this folder is recorded
bin/shnitzel-cost --by repo                         # cost per repository
```

The list lives in `~/.agents/shnitzel/repos.allow`, one entry per line. In a cloud environment, set `SHNITZEL_REPOS` (comma separated) in the setup script; `bin/cloud-setup.sh` writes it to that file, and the hook also reads the variable directly. The repository comes from the session's working folder, so a session started in a parent folder that holds several repositories records none. Records written before 1.30.0, or by a computer that has not updated, carry no repository and cannot be matched to one later: the ledger never stored the folder.

## How it works

The Stop and SubagentStop usage hook writes the local ledger as before. When a destination is set up, it also appends the new records to `~/.agents/shnitzel/central/outbox.jsonl` and starts a detached `flush`, so a turn never waits on the network. A failed send keeps the records in the outbox (up to 50,000, oldest dropped first) and the next turn tries again. Ids come from the records themselves, so a record sent twice updates one observation instead of adding a second. With nothing set up, nothing is queued and nothing leaves the computer.

```bash
bin/shnitzel-central status          # destination, records waiting, last send, last error
bin/shnitzel-central flush           # send now
bin/shnitzel-central backfill        # queue and send the last 30 days already on this computer (--days 0 for all)
bin/shnitzel-central off             # stop sending from this computer; the local ledger keeps recording
bin/shnitzel-central on
bin/shnitzel-central cost --by where,feature     # shnitzel-cost over every session in the git repository
bin/shnitzel-central trace turns                 # shnitzel-trace over the same
```

`bin/doctor.py` reports the same under `central`.

## Choosing the destination

| Option | Good | Costs you |
| --- | --- | --- |
| **Langfuse Cloud (recommended)** | Built for LLM traces: sessions, per-model token and cost charts, filters by tag (`where:cloud`, `tier:Deep`, `feature:bug-fix`), no server to run. Takes OTLP directly. The free Hobby plan covers personal volume. | An account at a third party, and the data sits in their EU or US region. |
| Grafana Cloud (OTLP) | Strong dashboards and alerting; one place with any other telemetry you keep. | Cost and token views are dashboards you build yourself. |
| Self-hosted Langfuse or any OTLP collector | Data stays on infrastructure you control. | A server, a public HTTPS address and upkeep. |
| **A private git repository (built in)** | No service or account beyond the git host you already use; plain JSONL you can read with any script; `cost` and `trace` read it directly. | No charts; every machine needs permission to push to that repository. |
| A database | Queries across everything. | A password on every machine and a server to keep. Not implemented. |

Langfuse is the default here. Any other OTLP/HTTP traces endpoint works through `SHNITZEL_OTLP_TRACES_URL` and `SHNITZEL_OTLP_HEADERS` (`key=value,key=value`).

## Set it up

### 1. Langfuse project

Create a Langfuse Cloud account and a project, then in the project's settings create an API key pair: a public key `pk-lf-...` and a secret key `sk-lf-...`. Note the region: EU is `https://cloud.langfuse.com`, US is `https://us.cloud.langfuse.com`.

### 2. Each computer (Mac, Linux)

```bash
bin/shnitzel-central setup                    # asks for both keys; add --url https://us.cloud.langfuse.com for US
bin/shnitzel-central backfill                 # optional: send what this computer already recorded
```

The keys go to `~/.agents/shnitzel/central/langfuse.env`, readable by you only. `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in the environment work too and take precedence.

### 3. Each cloud environment

A cloud environment's environment variables are visible to anyone who uses the environment, so the key does not go there. It goes into a **network secret**, which the cloud proxy adds to requests on the way out; the session never sees it.

1. Build the header value on your own computer: `printf '%s' 'pk-lf-...:sk-lf-...' | base64`.
2. At claude.ai/code, edit the environment, and under network access add a secret: header `Authorization`, prefix `Basic`, the value from step 1, and allowed website `cloud.langfuse.com` (or `us.cloud.langfuse.com`). The secret also makes that host reachable.
3. In the setup script from [cloud-sessions.md](cloud-sessions.md), keep the line `export SHNITZEL_CENTRAL_URL=https://cloud.langfuse.com` (use the US address if that is your region). `cloud-setup.sh` writes it to `~/.agents/shnitzel/central/proxy-auth`; the address only, no key.

A new session in that environment then sends each turn. `cloud-setup.sh --check` prints where data goes.

## A git repository instead of a cloud service

Each flush appends this computer's new records to `usage/<YYYY-MM>/<where>-<session>.jsonl` in the repository, commits and pushes, using the git credentials the computer already has (a credential helper, SSH key or `gh auth`). One file per session, so two sessions never edit the same file; a rejected push is fetched and retried. A failed push keeps the records queued for the next turn. Files hold the same records as the local ledger: `{"kind": "event", "row": {...}}` for a model call and `{"kind": "span", "row": {...}}` for a tool call. No prompt or code is ever in them.

1. Create a **private** repository, for example `shnitzel-data`. It can be empty.
2. On each computer:
   ```bash
   bin/shnitzel-central setup-git https://github.com/<you>/shnitzel-data.git
   bin/shnitzel-central backfill      # optional: send what this computer already recorded
   ```
   `SHNITZEL_CENTRAL_GIT` (and `SHNITZEL_CENTRAL_GIT_BRANCH`, default `main`) in the environment work too.
3. In a cloud environment's setup script, add `export SHNITZEL_CENTRAL_GIT=https://github.com/<you>/shnitzel-data.git` before `cloud-setup.sh`. The push uses the cloud session's own GitHub access, so the repository has to be one the session may push to. Whether a session may push to a repository other than the one it was started on has not been checked yet.

Read it from any computer with `bin/shnitzel-central cost` and `bin/shnitzel-central trace`, which pull the repository first, or point them at a clone with `--repo PATH`. `--by where` splits the cost by Mac and cloud.

## Not covered

- Codex, Cursor, Gemini CLI and Cowork have no usage hook, so they have no ledger to send. Codex has its own OpenTelemetry settings, which are not wired up or tested here.
- Not tested against a live Langfuse project from the cloud sessions where this was built: the tests run against a local OTLP endpoint and check the request Langfuse documents (path, Basic auth, `x-langfuse-ingestion-version: 4`, generation and tool observations with usage and cost details).
