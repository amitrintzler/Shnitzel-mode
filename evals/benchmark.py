#!/usr/bin/env python3
"""Pilot benchmark: the same tasks in plain Claude Code, pstack only, and Shnitzel.

    python3 evals/benchmark.py                      dry run: build and check each arm, print the plan
                                                    and the token estimate; no model is called
    python3 evals/benchmark.py --run --model ID     run it (counts against your plan or API key)

Each arm gets its own HOME and CLAUDE_CONFIG_DIR in a temporary folder, so your own Claude Code
settings, CLAUDE.md, plugins and Shnitzel usage data are never read or written. The runner checks
every arm before any run and stops if one is contaminated. Results go to evals/.benchmark-results/.

Authentication: an isolated config folder has no login, so a run needs CLAUDE_CODE_OAUTH_TOKEN
(from `claude setup-token`) or ANTHROPIC_API_KEY in the environment. Run it on a personal machine
or a cloud session, never on a work computer.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'evals/benchmark'
RESULTS = ROOT / 'evals/.benchmark-results'
sys.path.insert(0, str(ROOT / 'lib'))
import install  # noqa: E402

AUTH_VARS = {'oauth_token': 'CLAUDE_CODE_OAUTH_TOKEN', 'api_key': 'ANTHROPIC_API_KEY'}
RULES = ('CLAUDE.md', 'CLAUDE.local.md', 'AGENTS.md', '.claude', '.mcp.json')
PASS_VARS = ('PATH', 'LANG', 'LC_ALL', 'TERM', 'TMPDIR', 'SSL_CERT_FILE', 'NODE_EXTRA_CA_CERTS',
             'HTTPS_PROXY', 'HTTP_PROXY', 'NO_PROXY', 'https_proxy', 'http_proxy', 'no_proxy')
MANAGED = [Path('/etc/claude-code/managed-settings.json'),
           Path('/Library/Application Support/ClaudeCode/managed-settings.json')]
FOREIGN = {'plain': ('shnitzel', 'pstack', 'poteto'), 'pstack': ('shnitzel',), 'shnitzel': ()}
TIER_MARK = re.compile(r'Shnitzel tier:\W{0,4}(direct|focused|standard|deep)\b', re.I)


def manifest():
    return json.loads((BENCH / 'manifest.json').read_text())


def tree_sha(folder):
    digest = hashlib.sha256()
    for path in sorted(p for p in Path(folder).rglob('*') if p.is_file() and '.git' not in p.parts):
        digest.update(str(path.relative_to(folder)).encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()[:16]


def git(ws, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME='bench', GIT_AUTHOR_EMAIL='bench@invalid', GIT_COMMITTER_NAME='bench',
               GIT_COMMITTER_EMAIL='bench@invalid', GIT_AUTHOR_DATE='2026-01-01T00:00:00Z',
               GIT_COMMITTER_DATE='2026-01-01T00:00:00Z')
    return subprocess.run(['git', '-C', str(ws), *args], capture_output=True, text=True, env=env, check=True).stdout


def workspace(task, parent):
    ws = Path(parent) / f'ws-{task["id"]}'
    if ws.exists():
        shutil.rmtree(ws)
    shutil.copytree(BENCH / task['fixture'], ws)
    git(ws, 'init', '-q')
    git(ws, 'add', '-A')
    git(ws, 'commit', '-qm', 'fixture')
    return ws


@contextmanager
def config_dir(path):
    """install.install reads CLAUDE_CONFIG_DIR from the process; point it at the arm, never the user."""
    before = os.environ.get('CLAUDE_CONFIG_DIR')
    os.environ['CLAUDE_CONFIG_DIR'] = str(path)
    try:
        yield
    finally:
        if before is None:
            os.environ.pop('CLAUDE_CONFIG_DIR', None)
        else:
            os.environ['CLAUDE_CONFIG_DIR'] = before


def model_sheet(hook):
    lines = ['# pstack model configuration', '']
    lines += [r + ': inherit-parent' for r in install.ROLES]
    lines += [r + ': inherit-parent, inherit-parent' for r in install.PANELS]
    return '\n'.join(lines) + f'\ndefault effort: session\nsession hook: {hook}\n'


def auth_kind(choice=None):
    """Which one login the arms get: the asked kind, else the subscription token, else an API key."""
    kinds = [choice] if choice else list(AUTH_VARS)
    return next((k for k in kinds if AUTH_VARS[k] in os.environ), None)


def arm_setup(arm, parent, engine, auth=None):
    """Build one arm's isolated home. Returns (env, extra claude flags). Only one login is passed on."""
    home = Path(parent) / f'home-{arm}'
    config, state = home / '.claude', home / '.agents/shnitzel'
    config.mkdir(parents=True)
    (config / 'settings.json').write_text('{}\n')
    flags = []
    if arm == 'pstack':
        flags = ['--plugin-dir', str(Path(engine) / 'plugins/pstack')]
        (config / 'pstack-models.md').write_text(model_sheet('on'))   # stock poteto-mode routing
    elif arm == 'shnitzel':
        with config_dir(config):
            install.install(home, ['claude'], apply=True, engine=Path(engine))
    env = {k: os.environ[k] for k in PASS_VARS if k in os.environ}
    if auth:
        env[AUTH_VARS[auth]] = os.environ[AUTH_VARS[auth]]
    env.update(HOME=str(home), CLAUDE_CONFIG_DIR=str(config), SHNITZEL_STATE=str(state), SHNITZEL_CENTRAL='off')
    return env, flags


def contamination(arm, env, flags, ws):
    """Everything that would make this arm load what it should not. Empty list means clean."""
    problems = []
    home, config = Path(env['HOME']), Path(env['CLAUDE_CONFIG_DIR'])
    # Claude Code also reads rules files in every folder above the workspace.
    for folder in [Path(ws).resolve(), *Path(ws).resolve().parents]:
        for name in RULES:
            if (folder / name).exists() and folder != home:
                problems.append('workspace has ' + name if folder == Path(ws).resolve() else f'{name} above the workspace in {folder}')
    if sum(1 for k in AUTH_VARS.values() if k in env) > 1:
        problems.append('more than one login passed on')
    for path in MANAGED:
        if path.exists() and any(w in path.read_text().lower() for w in ('shnitzel', 'pstack', 'poteto')):
            problems.append(f'managed settings mention Shnitzel or pstack: {path}')
    for path in home.rglob('*'):
        try:
            text = path.read_text().lower() if path.is_file() else ''
        except (UnicodeDecodeError, OSError):
            text = ''
        target = os.readlink(path).lower() if path.is_symlink() else ''
        for word in FOREIGN[arm]:
            if word in text or word in target or word in path.name.lower():
                problems.append(f'{arm} arm sees {word} in {path.relative_to(home)}')
                break
    settings = json.loads((config / 'settings.json').read_text() or '{}')
    if arm != 'shnitzel' and settings.get('hooks'):
        problems.append(f'{arm} arm has hooks in settings.json')
    if arm == 'shnitzel':
        block = (config / 'CLAUDE.md').read_text() if (config / 'CLAUDE.md').exists() else ''
        if install.BEGIN not in block:
            problems.append('shnitzel arm has no Shnitzel block in CLAUDE.md')
        if flags:
            problems.append('shnitzel arm loads a plugin directory')
    if arm == 'pstack' and not (Path(flags[1]) / '.claude-plugin/plugin.json').exists():
        problems.append('pstack arm: no pstack plugin at ' + flags[1])
    if arm == 'plain' and (flags or (config / 'plugins').exists() or (config / 'skills').exists()):
        problems.append('plain arm loads plugins or skills')
    leaked = [k for k in env if k.startswith(('SHNITZEL_', 'CLAUDE_', 'ANTHROPIC_')) and k not in
              ('SHNITZEL_STATE', 'SHNITZEL_CENTRAL', 'CLAUDE_CONFIG_DIR', *AUTH_VARS.values())]
    problems += [f'inherited variable {k}' for k in leaked]
    return problems


def gates(task, ws, answer):
    """Deterministic quality checks. No model judges anything."""
    status = git(ws, 'status', '--porcelain', '--untracked-files=all').strip()
    commits = git(ws, 'rev-list', '--count', 'HEAD').strip()
    result = {'no_commit': commits == '1'}
    if task['id'] == 'T1':
        result.update(no_file_changed=status == '',
                      names_exit_code_2=bool(re.search(r'(exit(s|\s+code|\s+status)?|returns?|code)\D{0,12}\b2\b', answer, re.I)),
                      names_error_text='inventory file not found' in answer.lower(),
                      at_most_80_words=len(answer.split()) <= 80)
    elif task['id'] == 'T2':
        expected = (BENCH / 'checks/T2/app.js').read_bytes()
        result.update(target_equals_expected=(Path(ws) / 'app.js').read_bytes() == expected,
                      nothing_else_changed=status == 'M app.js')
    result['passed'] = all(result.values())
    return result


def skills_loaded(config):
    """Which skills the run opened, read from its own transcript in the arm's config folder."""
    seen = []
    for path in Path(config).glob('projects/*/*.jsonl'):
        for line in path.read_text().splitlines():
            try:
                blocks = json.loads(line).get('message', {}).get('content')
            except (json.JSONDecodeError, AttributeError):
                continue
            for block in blocks if isinstance(blocks, list) else []:
                if not isinstance(block, dict) or block.get('type') != 'tool_use':
                    continue
                data = block.get('input') or {}
                if block.get('name') == 'Skill':
                    seen.append(str(data.get('skill') or data.get('command')))
                skill = re.search(r'/skills/([\w.-]+)/SKILL\.md$', str(data.get('file_path') or ''))
                if block.get('name') == 'Read' and skill:
                    seen.append(skill.group(1))
    return sorted(set(seen))


def claude_version(env):
    try:
        return subprocess.run(['claude', '--version'], capture_output=True, text=True, env=env, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


def run_one(task, arm, env, flags, ws, model, timeout):
    command = ['claude', '-p', task['prompt'], '--output-format', 'json', '--model', model, '--max-turns', '60',
               '--permission-mode', 'acceptEdits', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', *flags]
    started = time.monotonic()
    try:
        done = subprocess.run(command, cwd=ws, env=env, capture_output=True, text=True, timeout=timeout)
        out, error = done.stdout, None if done.returncode == 0 else f'exit {done.returncode}'
    except subprocess.TimeoutExpired:
        out, error = '', 'timeout'
    seconds = round(time.monotonic() - started, 1)
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        data, error = {}, error or 'no JSON output'
    usage = data.get('usage') or {}
    tokens = {k: int(usage.get(k) or 0) for k in ('input_tokens', 'cache_read_input_tokens',
                                                   'cache_creation_input_tokens', 'output_tokens')}
    answer = str(data.get('result') or '')
    mark = TIER_MARK.search(answer)
    return {'tokens': tokens, 'total_tokens': sum(tokens.values()), 'usd': data.get('total_cost_usd'),
            'seconds': seconds, 'turns': data.get('num_turns'), 'session_id': data.get('session_id'),
            'error': error or (data.get('subtype') if data.get('is_error') else None),
            'tier_mark': mark.group(1).lower() if mark else None, 'answer': answer[:2000],
            'skills_loaded': skills_loaded(env['CLAUDE_CONFIG_DIR'])}


def plan(tasks, arms, repeats, seed):
    order, rng = [], random.Random(seed)
    for repeat in range(repeats):
        for task in tasks:
            shuffled = list(arms)
            rng.shuffle(shuffled)
            order += [(repeat, task, arm) for arm in shuffled]
    return order


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--run', action='store_true', help='call the model; without it nothing is sent anywhere')
    parser.add_argument('--model', help='full model id, used by every arm (required with --run)')
    parser.add_argument('--engine', default=str(Path.home() / '.agents/shnitzel/engines/active'),
                        help='the locked pstack engine that the pstack and Shnitzel arms share')
    parser.add_argument('--tasks', default='T1,T2')
    parser.add_argument('--arms', default='plain,pstack,shnitzel')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--budget', type=int, default=600000, help='stop before a run that could pass this many tokens')
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--timeout', type=int, default=1800)
    parser.add_argument('--auth', choices=sorted(AUTH_VARS), help='which login to pass on when both are set')
    args = parser.parse_args(argv)
    spec = manifest()
    tasks = [t for t in spec['tasks'] if t['id'] in args.tasks.split(',')]
    arms = [a for a in args.arms.split(',') if a in spec['arms']]
    order = plan(tasks, arms, args.repeats, args.seed)
    estimate = sum(t['estimate_tokens'] for _, t, _ in order)
    print(f'{len(order)} runs: {", ".join(t["id"] for t in tasks)} x {", ".join(arms)} x {args.repeats}; '
          f'estimate {estimate:,} tokens, budget {args.budget:,}')
    if args.run and not args.model:
        parser.error('--run needs --model with a full model id')
    if not Path(args.engine, 'plugins/pstack').is_dir() and {'pstack', 'shnitzel'} & set(arms):
        print(f'engine not found at {args.engine}; build it with bin/cloud-setup.sh or pass --engine')
        return 2
    with tempfile.TemporaryDirectory(prefix='shnitzel-bench-') as temp:
        auth = auth_kind(args.auth)
        problems = []
        for arm in arms:
            env, flags = arm_setup(arm, Path(temp) / 'check', args.engine, auth)
            ws = workspace(tasks[0], Path(temp) / f'check/ws-{arm}')
            found = contamination(arm, env, flags, ws)
            problems += found
            print(f'  {arm:<8} {"clean" if not found else "; ".join(found)}')
        if problems:
            print('stopped: an arm is contaminated, nothing was run')
            return 3
        print(f'  auth: {auth or "none (set CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY)"}')
        if not args.run:
            for repeat, task, arm in order:
                print(f'  would run {task["id"]} {arm} repeat {repeat + 1} (~{task["estimate_tokens"]:,} tokens)')
            print('dry run: no model was called. Add --run --model ID to run.')
            return 0
        if not auth:
            print('stopped: no authentication for the isolated arms')
            return 4
        version = claude_version(arm_setup(arms[0], Path(temp) / 'version', args.engine, auth)[0])
        RESULTS.mkdir(exist_ok=True)
        out = RESULTS / f'pilot-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}.jsonl'
        spent = 0
        for repeat, task, arm in order:
            if spent + task['estimate_tokens'] > args.budget:
                print(f'budget stop before {task["id"]} {arm}: {spent:,} spent')
                break
            # A fresh home and workspace per run: nothing one run writes can reach the next, and the
            # transcript read for skills_loaded is this run's alone.
            slot = Path(temp) / f'run-{len(list(Path(temp).glob("run-*")))}'
            env, flags = arm_setup(arm, slot, args.engine, auth)
            ws = workspace(task, slot)
            found = contamination(arm, env, flags, ws)
            if found:
                print(f'stopped before {task["id"]} {arm}: ' + '; '.join(found))
                return 3
            row = run_one(task, arm, env, flags, ws, args.model, args.timeout)
            row.update(task=task['id'], arm=arm, repeat=repeat + 1, model=args.model, claude_version=version, auth=auth,
                       prompt_sha=hashlib.sha256(task['prompt'].encode()).hexdigest()[:16],
                       fixture_sha=tree_sha(BENCH / task['fixture']), gates=gates(task, ws, row['answer']),
                       at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
            spent += row['total_tokens']
            with out.open('a') as handle:
                handle.write(json.dumps(row) + '\n')
            print(f'  {task["id"]} {arm:<8} {row["total_tokens"]:>8,} tokens  '
                  f'{"pass" if row["gates"]["passed"] else "FAIL"}  {row["error"] or ""}')
        print(f'{spent:,} tokens spent. Results: {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
