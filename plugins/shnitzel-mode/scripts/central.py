#!/usr/bin/env python3
"""Shnitzel central: send every session's usage ledger and turn traces to one place you choose.

  central.py status                 where data goes, what waits to be sent, the last error
  central.py setup [--url URL]      store Langfuse keys on this computer (read from stdin or a prompt)
  central.py flush                  send what waits in the outbox now
  central.py backfill [--days N]    queue this computer's existing ledger and traces (default 30 days)
  central.py off | on               stop or resume sending from this computer
  central.py setup-git URL          also push to a git repository you own (no cloud service)
  central.py cost [...] | trace [...]   shnitzel-cost / shnitzel-trace over every session in that repository

The usage hook (usage.py) queues each new model call and tool span here and starts a background
flush, so a turn never waits on the network. Data leaves as OpenTelemetry traces (OTLP/HTTP JSON):
one trace per turn, a generation per model call with its tokens and estimated USD, a span per tool
call with its duration and success. Labels and counts only, exactly what the local ledger holds:
never prompts, code, tool input or output, file contents or reasoning.

Where it goes, first match wins:
  SHNITZEL_CENTRAL=off or ~/.agents/shnitzel/central/off   nothing is sent
  SHNITZEL_OTLP_TRACES_URL (+ SHNITZEL_OTLP_HEADERS k=v,k=v) any OTLP/HTTP traces endpoint
  LANGFUSE_PUBLIC_KEY + LANGFUSE_SECRET_KEY (+ LANGFUSE_BASE_URL) in the environment
  ~/.agents/shnitzel/central/langfuse.env written by `setup`  (mode 600)
  ~/.agents/shnitzel/central/proxy-auth written by cloud-setup.sh: the URL only; a cloud
     environment's network secret adds the Authorization header on the way out
Nothing configured means nothing is sent and nothing is queued.

A git repository is a second, independent destination for people who want no cloud service:
  SHNITZEL_CENTRAL_GIT=<url or path> (+ SHNITZEL_CENTRAL_GIT_BRANCH, default main), or
  ~/.agents/shnitzel/central/git-remote written by `setup-git` or cloud-setup.sh
Each flush appends this computer's new records to usage/<YYYY-MM>/<where>-<session>.jsonl, commits and
pushes with the git credentials this computer already has. One file per session, so sessions never
edit the same file. `cost` and `trace` pull it and run the usual reports over all of them.
"""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import getpass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

try:
    import fcntl
except ImportError:
    fcntl = None

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
LANGFUSE_DEFAULT = 'https://cloud.langfuse.com'
LANGFUSE_PATH = '/api/public/otel/v1/traces'
BATCH = 400            # records per request
OUTBOX_CAP = 50000     # records kept while the endpoint is unreachable; oldest dropped first
TIMEOUT = 8


def _usage():
    spec = importlib.util.spec_from_file_location('shnitzel_usage_c', HERE / 'usage.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def home():
    return Path(os.environ.get('SHNITZEL_STATE') or Path.home() / '.agents/shnitzel') / 'central'


def version():
    try:
        return json.loads((PLUGIN / '.claude-plugin/plugin.json').read_text())['version']
    except (OSError, ValueError, KeyError):
        return 'unknown'


def where():
    """Which kind of machine this is, for filtering in the central view. No host name."""
    if os.environ.get('CLAUDE_CODE_REMOTE'):
        return 'cloud'
    return {'Darwin': 'mac', 'Linux': 'linux', 'Windows': 'windows'}.get(platform.system(), 'other')


def read_env_file(path):
    values = {}
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return values


def config(env=None):
    """Return {'url', 'headers', 'kind', 'source'} or None when nothing is set up or sending is off."""
    env = os.environ if env is None else env
    base = home()
    if off(env):
        return None
    if env.get('SHNITZEL_OTLP_TRACES_URL'):
        headers = {}
        for part in str(env.get('SHNITZEL_OTLP_HEADERS', '')).split(','):
            if '=' in part:
                key, value = part.split('=', 1)
                headers[key.strip()] = value.strip()
        return {'url': env['SHNITZEL_OTLP_TRACES_URL'], 'headers': headers, 'kind': 'otlp', 'source': 'environment'}
    keys, source = env, 'environment'
    if not (env.get('LANGFUSE_PUBLIC_KEY') and env.get('LANGFUSE_SECRET_KEY')):
        keys, source = read_env_file(base / 'langfuse.env'), 'langfuse.env'
    if keys.get('LANGFUSE_PUBLIC_KEY') and keys.get('LANGFUSE_SECRET_KEY'):
        url = (keys.get('LANGFUSE_BASE_URL') or keys.get('LANGFUSE_HOST') or env.get('LANGFUSE_BASE_URL')
               or LANGFUSE_DEFAULT).rstrip('/')
        token = base64.b64encode(f"{keys['LANGFUSE_PUBLIC_KEY']}:{keys['LANGFUSE_SECRET_KEY']}".encode()).decode()
        return {'url': url + LANGFUSE_PATH, 'kind': 'langfuse', 'source': source,
                'headers': {'Authorization': 'Basic ' + token, 'x-langfuse-ingestion-version': '4'}}
    try:
        url = (base / 'proxy-auth').read_text().strip().rstrip('/')
    except OSError:
        url = ''
    if url.startswith('https://'):
        full = url if url.endswith('/v1/traces') else url + LANGFUSE_PATH
        return {'url': full, 'kind': 'langfuse', 'source': 'proxy-auth (network secret adds the key)',
                'headers': {'x-langfuse-ingestion-version': '4'}}
    return None


def off(env=None):
    env = os.environ if env is None else env
    return str(env.get('SHNITZEL_CENTRAL', '')).lower() in ('off', '0', 'false') or (home() / 'off').exists()


def git_config(env=None):
    """Return {'url', 'branch', 'source'} for the git destination, or None."""
    env = os.environ if env is None else env
    if off(env):
        return None
    if env.get('SHNITZEL_CENTRAL_GIT'):
        return {'url': env['SHNITZEL_CENTRAL_GIT'], 'branch': env.get('SHNITZEL_CENTRAL_GIT_BRANCH') or 'main',
                'source': 'environment'}
    try:
        lines = [line.strip() for line in (home() / 'git-remote').read_text().splitlines() if line.strip()]
    except OSError:
        return None
    if not lines:
        return None
    return {'url': lines[0], 'branch': lines[1] if len(lines) > 1 else 'main', 'source': 'git-remote'}


# ---------- OTLP building ----------

def _hex(seed, size):
    return hashlib.sha256(seed.encode()).hexdigest()[:size]


def _nanos(stamp):
    try:
        moment = datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
    except ValueError:
        moment = datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp() * 1e9)


def _attr(key, value):
    if isinstance(value, bool):
        return {'key': key, 'value': {'boolValue': value}}
    if isinstance(value, int):
        return {'key': key, 'value': {'intValue': str(value)}}
    if isinstance(value, float):
        return {'key': key, 'value': {'doubleValue': value}}
    if isinstance(value, (list, tuple)):
        return {'key': key, 'value': {'arrayValue': {'values': [{'stringValue': str(v)} for v in value]}}}
    return {'key': key, 'value': {'stringValue': str(value)}}


def _trace_attrs(row, origin, release):
    session = str(row.get('session_id') or 'unknown')
    feature = row.get('feature') or 'unattributed'
    tier = row.get('tier') or 'not stated'
    attrs = {'session.id': session, 'langfuse.session.id': session,
             'langfuse.trace.name': f'turn: {feature}', 'langfuse.release': release,
             'langfuse.environment': origin,
             'langfuse.trace.tags': ['runtime:claude_code', f'where:{origin}', f'tier:{tier}', f'feature:{feature}'],
             'langfuse.trace.metadata.runtime': 'claude_code',
             'langfuse.trace.metadata.feature': feature, 'langfuse.trace.metadata.tier': tier,
             'langfuse.trace.metadata.where': origin,
             'shnitzel.feature': feature, 'shnitzel.tier': tier, 'shnitzel.where': origin}
    return attrs


def _trace_id(row):
    turn = row.get('turn_id') or ('day:' + str(row.get('at', ''))[:10])
    return _hex(f"{row.get('session_id')}|{turn}", 32)


def to_spans(records, pricing, price, origin, release):
    """Turn ledger events and tool spans into OTLP spans. Ids are derived from the records,
    so sending the same record twice updates one observation instead of adding another."""
    spans = []
    for record in records:
        row, kind = record.get('row') or {}, record.get('kind')
        attrs = _trace_attrs(row, origin, release)
        if kind == 'event':
            end = _nanos(row.get('at'))
            usage = {'input': row.get('uncached_input_tokens', 0), 'output': row.get('output_tokens', 0),
                     'input_cache_read': row.get('cache_read_tokens', 0),
                     'input_cache_creation': row.get('cache_write_5m_tokens', 0) + row.get('cache_write_1h_tokens', 0)}
            attrs.update({'langfuse.observation.type': 'generation',
                          'langfuse.observation.model.name': row.get('model', ''),
                          'gen_ai.request.model': row.get('model', ''), 'gen_ai.system': 'anthropic',
                          'gen_ai.usage.input_tokens': row.get('input_tokens', 0),
                          'gen_ai.usage.output_tokens': row.get('output_tokens', 0),
                          'langfuse.observation.usage_details': json.dumps(usage),
                          'langfuse.observation.metadata.subagent': bool(row.get('subagent')),
                          'langfuse.observation.metadata.playbook': row.get('playbook') or 'none',
                          'langfuse.observation.metadata.repo': row.get('repo') or 'not recorded',
                          'shnitzel.subagent': bool(row.get('subagent'))})
            cost = price(row, pricing) if pricing else None
            if cost is not None:
                attrs['langfuse.observation.cost_details'] = json.dumps({'total': round(cost, 6)})
                attrs['shnitzel.usd_estimate'] = round(cost, 6)
            if row.get('stop_reason'):
                attrs['langfuse.observation.metadata.stop_reason'] = row['stop_reason']
            name = 'model ' + str(row.get('model', ''))
            span_id = _hex('event|' + str(row.get('event_id')), 16)
            start, ok = end, True
        elif kind == 'span':
            end = _nanos(row.get('at'))
            start = end - int(row.get('duration_ms') or 0) * 1_000_000
            ok = bool(row.get('ok', True))
            attrs.update({'langfuse.observation.type': 'tool', 'shnitzel.tool': row.get('tool', ''),
                          'shnitzel.ok': ok, 'shnitzel.subagent': bool(row.get('subagent'))})
            if not ok:
                attrs['langfuse.observation.level'] = 'ERROR'
            name = 'tool ' + str(row.get('tool', ''))
            span_id = _hex(f"span|{row.get('session_id')}|{row.get('turn_id')}|{row.get('tool')}|{row.get('at')}", 16)
        else:
            continue
        spans.append({'traceId': _trace_id(row), 'spanId': span_id, 'name': name, 'kind': 1,
                      'startTimeUnixNano': str(start), 'endTimeUnixNano': str(end),
                      'attributes': [_attr(k, v) for k, v in attrs.items()],
                      'status': {'code': 1 if ok else 2}})
    return spans


def payload(spans, origin, release):
    resource = [_attr('service.name', 'shnitzel-mode'), _attr('service.version', release),
                _attr('deployment.environment', origin)]
    return {'resourceSpans': [{'resource': {'attributes': resource},
                               'scopeSpans': [{'scope': {'name': 'shnitzel-mode', 'version': release},
                                               'spans': spans}]}]}


# ---------- outbox ----------

def _append(path, events, spans):
    with path.open('a') as out:
        for row in events:
            out.write(json.dumps({'kind': 'event', 'row': row}, separators=(',', ':')) + '\n')
        for row in spans:
            out.write(json.dumps({'kind': 'span', 'row': row}, separators=(',', ':')) + '\n')


def enqueue(events, spans):
    """Called by the usage hook. Queues only for the destinations that are set up; never raises."""
    try:
        targets = [name for name, cfg in (('outbox.jsonl', config()), ('git-outbox.jsonl', git_config())) if cfg]
        if not targets or not (events or spans):
            return False
        base = home()
        base.mkdir(parents=True, exist_ok=True)
        for name in targets:
            _append(base / name, events, spans)
        return True
    except Exception:
        return False


def flush_in_background():
    try:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'flush', '--quiet'],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
    except Exception:
        pass


def _state(update=None):
    path = home() / 'state.json'
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {}
    if update:
        state.update(update)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(path)
    return state


def send(cfg, body):
    data = json.dumps(body, separators=(',', ':')).encode()
    request = urllib.request.Request(cfg['url'], data=data, method='POST',
                                     headers={'Content-Type': 'application/json', **cfg['headers']})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.status


def _take(outbox):
    lines = outbox.read_text().splitlines() if outbox.is_file() else []
    dropped = max(0, len(lines) - OUTBOX_CAP)
    records = []
    for line in lines[dropped:]:
        try:
            records.append(json.loads(line))
        except ValueError:
            pass
    return records, len(lines), dropped


def _keep(outbox, records, sent, read):
    """Rewrite the outbox with what was not sent plus whatever arrived while we sent."""
    latest = outbox.read_text().splitlines() if outbox.is_file() else []
    rest = [json.dumps(r, separators=(',', ':')) for r in records[sent:]] + latest[read:]
    tmp = outbox.with_suffix('.tmp')
    tmp.write_text(''.join(line + '\n' for line in rest))
    tmp.replace(outbox)
    return len(rest)


def _flush_otlp(cfg, quiet):
    outbox = home() / 'outbox.jsonl'
    if cfg is None or not outbox.is_file():
        return 0
    records, read, dropped = _take(outbox)
    usage = _usage()
    try:
        pricing = json.loads(usage.PRICING.read_text())
    except (OSError, ValueError):
        pricing = None
    origin, release = where(), version()
    sent, error = 0, None
    for start in range(0, len(records), BATCH):
        chunk = records[start:start + BATCH]
        try:
            send(cfg, payload(to_spans(chunk, pricing, usage.price, origin, release), origin, release))
        except urllib.error.HTTPError as exc:
            error = f'HTTP {exc.code}'
            break
        except Exception as exc:
            error = type(exc).__name__ + (': ' + str(getattr(exc, 'reason', '')) if getattr(exc, 'reason', None) else '')
            break
        sent += len(chunk)
    waiting = _keep(outbox, records, sent, read)
    now = datetime.now(timezone.utc).isoformat()
    update = {'last_attempt_at': now, 'destination': cfg['url'], 'kind': cfg['kind'], 'last_error': error}
    if sent:
        update.update({'last_sent_at': now, 'sent_total': _state().get('sent_total', 0) + sent})
    if dropped:
        update['dropped_total'] = _state().get('dropped_total', 0) + dropped
    _state(update)
    if not quiet:
        print(f'{cfg["kind"]}: sent {sent}, waiting {waiting}' + (f', error: {error}' if error else ''))
    return 1 if error else 0


# ---------- git destination ----------

def _git(repo, *args, timeout=120):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    env.setdefault('GIT_SSH_COMMAND', 'ssh -o BatchMode=yes')
    result = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True,
                            timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    return result


def _git_tip(gcfg):
    """Bring the local clone to the remote branch tip (or an empty branch), with nothing of ours on top."""
    repo = home() / 'git-repo'
    if not (repo / '.git').is_dir():
        shutil.rmtree(repo, ignore_errors=True)
        repo.parent.mkdir(parents=True, exist_ok=True)
        made = subprocess.run(['git', 'init', '-q', str(repo)], capture_output=True, text=True)
        if made.returncode:
            raise RuntimeError('git init failed')
    _git(repo, 'remote', 'remove', 'origin')
    _git(repo, 'remote', 'add', 'origin', gcfg['url'])
    branch = gcfg['branch']
    heads = _git(repo, 'ls-remote', '--heads', 'origin', branch)
    if heads.returncode:
        raise RuntimeError('cannot reach ' + gcfg['url'] + ': ' + (heads.stderr.strip().splitlines() or ['unknown'])[-1][:200])
    _git(repo, 'clean', '-fdq')
    if heads.stdout.strip():
        fetched = _git(repo, 'fetch', '-q', '--no-tags', 'origin', branch)
        if fetched.returncode:
            raise RuntimeError('fetch failed: ' + (fetched.stderr.strip().splitlines() or ['unknown'])[-1][:200])
        _git(repo, 'checkout', '-q', '-f', '-B', branch, 'FETCH_HEAD')
        _git(repo, 'reset', '-q', '--hard', 'FETCH_HEAD')
    else:  # a new, empty repository or branch: start it
        _git(repo, 'symbolic-ref', 'HEAD', 'refs/heads/' + branch)
        _git(repo, 'update-ref', '-d', 'refs/heads/' + branch)
        _git(repo, 'read-tree', '--empty')
    _git(repo, 'clean', '-fdq')
    return repo


def _safe(value):
    return re.sub(r'[^A-Za-z0-9._-]', '_', str(value or 'unknown'))[:80]


def _write_records(repo, records, origin):
    files = {}
    for record in records:
        row = record.get('row') or {}
        month = _safe(str(row.get('at', ''))[:7] or 'unknown')
        path = repo / 'usage' / month / f"{origin}-{_safe(row.get('session_id'))}.jsonl"
        files.setdefault(path, []).append(json.dumps(record, separators=(',', ':')))
    for path, lines in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a') as out:
            out.write(''.join(line + '\n' for line in lines))


def _flush_git(gcfg, quiet):
    outbox = home() / 'git-outbox.jsonl'
    if gcfg is None or not outbox.is_file():
        return 0
    records, read, dropped = _take(outbox)
    origin = where()
    sent, error = 0, None
    if records:
        error = 'push rejected three times'
        try:
            for _ in range(3):
                repo = _git_tip(gcfg)
                _write_records(repo, records, origin)
                _git(repo, 'add', 'usage')
                ident = []
                if not _git(repo, 'config', 'user.email').stdout.strip():
                    ident = ['-c', 'user.name=Shnitzel usage', '-c', 'user.email=shnitzel-usage@localhost']
                committed = _git(repo, *ident, 'commit', '-q', '--no-verify', '-m',
                                 f'usage: {len(records)} records from {origin}')
                if committed.returncode:
                    raise RuntimeError('commit failed: ' + (committed.stderr or committed.stdout).strip()[:200])
                pushed = _git(repo, 'push', '-q', 'origin', 'HEAD:refs/heads/' + gcfg['branch'])
                if pushed.returncode == 0:
                    sent, error = len(records), None
                    break
                text = pushed.stderr.lower()
                if not any(word in text for word in ('rejected', 'fetch first', 'non-fast-forward', 'stale info')):
                    error = 'push failed: ' + (pushed.stderr.strip().splitlines() or ['unknown'])[-1][:200]
                    break
        except Exception as exc:
            error = type(exc).__name__ + ': ' + str(exc)[:200]
    waiting = _keep(outbox, records, sent, read)
    now = datetime.now(timezone.utc).isoformat()
    update = {'git_last_attempt_at': now, 'git_destination': gcfg['url'], 'git_last_error': error}
    if sent:
        update.update({'git_last_sent_at': now, 'git_sent_total': _state().get('git_sent_total', 0) + sent})
    if dropped:
        update['git_dropped_total'] = _state().get('git_dropped_total', 0) + dropped
    _state(update)
    if not quiet:
        print(f'git: sent {sent}, waiting {waiting}' + (f', error: {error}' if error else ''))
    return 1 if error else 0


def flush(quiet=False):
    cfg, gcfg = config(), git_config()
    if cfg is None and gcfg is None:
        return 0
    base = home()
    base.mkdir(parents=True, exist_ok=True)
    with (base / '.lock').open('a') as lock:
        if fcntl:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return 0  # another flush is running
        return max(_flush_otlp(cfg, quiet), _flush_git(gcfg, quiet))


# ---------- commands ----------

def _waiting(name):
    path = home() / name
    return len(path.read_text().splitlines()) if path.is_file() else 0


def cmd_status(_):
    cfg, gcfg = config(), git_config()
    state = _state()
    print(json.dumps({'sending': bool(cfg or gcfg), 'where': where(), 'content_sent': 'counts and labels only',
                      'otlp': cfg and {'destination': cfg['url'], 'kind': cfg['kind'], 'configured_by': cfg['source'],
                                       'waiting': _waiting('outbox.jsonl'), 'sent_total': state.get('sent_total', 0),
                                       'last_sent_at': state.get('last_sent_at'), 'last_error': state.get('last_error'),
                                       'dropped_total': state.get('dropped_total', 0)},
                      'git': gcfg and {'destination': gcfg['url'], 'branch': gcfg['branch'],
                                       'configured_by': gcfg['source'], 'waiting': _waiting('git-outbox.jsonl'),
                                       'sent_total': state.get('git_sent_total', 0),
                                       'last_sent_at': state.get('git_last_sent_at'),
                                       'last_error': state.get('git_last_error')}}, indent=2))
    return 0


def cmd_setup_git(args):
    base = home()
    base.mkdir(parents=True, exist_ok=True)
    (base / 'git-remote').write_text(args.url.strip() + '\n' + (args.branch or 'main') + '\n')
    print(f'New turns are pushed to {args.url} ({args.branch or "main"}) with this computer\'s git credentials; '
          'run `backfill` to send earlier ones.')
    return 0


def _gather(repo, target):
    """Turn usage/<month>/<where>-<session>.jsonl files into a state folder the usual reports read."""
    usage_dir = target / 'usage'
    usage_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted((repo / 'usage').glob('*/*.jsonl')):
        for line in path.read_text().splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            row = dict(record.get('row') or {})
            row.setdefault('where', path.stem.split('-', 1)[0])
            month = _safe(str(row.get('at', ''))[:7] or 'unknown')
            name = 'ledger' if record.get('kind') == 'event' else 'trace' if record.get('kind') == 'span' else None
            if name:
                with (usage_dir / f'{name}-{month}.jsonl').open('a') as out:
                    out.write(json.dumps(row, separators=(',', ':')) + '\n')
                count += 1
    return count


def cmd_view(args):
    if args.repo:
        repo = Path(args.repo).expanduser()
    else:
        gcfg = git_config()
        if gcfg is None:
            print('No git destination is set up; see `setup-git`, or pass --repo PATH to a clone.', file=sys.stderr)
            return 2
        try:
            repo = _git_tip(gcfg)
        except Exception as exc:
            print(f'Could not read {gcfg["url"]}: {exc}', file=sys.stderr)
            return 1
    with tempfile.TemporaryDirectory() as temp:
        if not _gather(repo, Path(temp)):
            print('No usage records in that repository yet.')
            return 0
        old = os.environ.get('SHNITZEL_STATE')
        os.environ['SHNITZEL_STATE'] = temp
        try:
            if args.action == 'cost':
                return _usage().main(['report', *args.rest]) or 0
            spec = importlib.util.spec_from_file_location('shnitzel_trace_c', HERE / 'trace.py')
            trace = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(trace)
            return trace.main(args.rest or ['turns']) or 0
        finally:
            if old is None:
                os.environ.pop('SHNITZEL_STATE', None)
            else:
                os.environ['SHNITZEL_STATE'] = old


def cmd_setup(args):
    base = home()
    base.mkdir(parents=True, exist_ok=True)
    if sys.stdin.isatty():
        public = input('Langfuse public key (pk-lf-...): ').strip()
        secret = getpass.getpass('Langfuse secret key (sk-lf-...): ').strip()
    else:
        lines = [line.strip() for line in sys.stdin.read().splitlines() if line.strip()]
        public, secret = (lines + ['', ''])[:2]
    if not (public.startswith('pk-lf-') and secret.startswith('sk-lf-')):
        print('Expected a pk-lf-... public key and an sk-lf-... secret key; nothing saved.', file=sys.stderr)
        return 2
    path = base / 'langfuse.env'
    old = os.umask(0o077)
    try:
        path.write_text(f'LANGFUSE_PUBLIC_KEY={public}\nLANGFUSE_SECRET_KEY={secret}\n'
                        f'LANGFUSE_BASE_URL={(args.url or LANGFUSE_DEFAULT).rstrip("/")}\n')
    finally:
        os.umask(old)
    path.chmod(0o600)
    print(f'Saved to {path} (readable by you only). New turns are sent from now on; '
          'run `backfill` to send earlier ones.')
    return 0


def cmd_backfill(args):
    if config() is None and git_config() is None:
        print('Nothing is set up to receive data; see `setup`.', file=sys.stderr)
        return 2
    usage = _usage()
    base = usage.state_dir()
    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).isoformat() if args.days else ''
    events = [r for r in usage.load(base, since or None)]
    spans = []
    for path in sorted(base.glob('trace-*.jsonl')):
        for line in path.read_text().splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if str(row.get('at', '')) >= since:
                spans.append(row)
    enqueue(events, spans)
    print(f'queued {len(events)} model calls and {len(spans)} tool spans')
    return flush()


def cmd_switch(args):
    base = home()
    base.mkdir(parents=True, exist_ok=True)
    if args.action == 'off':
        (base / 'off').touch()
        print('Sending is off on this computer. The local ledger keeps recording.')
    else:
        (base / 'off').unlink(missing_ok=True)
        print('Sending is on.' if config() else 'Sending is allowed, but no destination is set up yet; see `setup`.')
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('cost', 'trace'):  # everything after goes to shnitzel-cost / shnitzel-trace
        rest, repo = argv[1:], None
        if '--repo' in rest:
            at = rest.index('--repo')
            repo, rest = (rest[at + 1] if at + 1 < len(rest) else ''), rest[:at] + rest[at + 2:]
        return cmd_view(argparse.Namespace(action=argv[0], repo=repo, rest=rest))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('status')
    setup = sub.add_parser('setup')
    setup.add_argument('--url', help=f'Langfuse base URL (default {LANGFUSE_DEFAULT}; US: https://us.cloud.langfuse.com)')
    fl = sub.add_parser('flush')
    fl.add_argument('--quiet', action='store_true')
    bf = sub.add_parser('backfill')
    bf.add_argument('--days', type=int, default=30, help='0 for everything')
    sub.add_parser('off')
    sub.add_parser('on')
    sg = sub.add_parser('setup-git')
    sg.add_argument('url', help='a git repository you can push to, for example https://github.com/you/shnitzel-data.git')
    sg.add_argument('--branch', default='main')
    for name in ('cost', 'trace'):
        sub.add_parser(name, help=f'shnitzel-{name} over the git repository; [--repo PATH] and its own options')
    args = parser.parse_args(argv)
    if args.action == 'setup-git':
        return cmd_setup_git(args)

    if args.action == 'status':
        return cmd_status(args)
    if args.action == 'setup':
        return cmd_setup(args)
    if args.action == 'flush':
        return flush(args.quiet)
    if args.action == 'backfill':
        return cmd_backfill(args)
    return cmd_switch(args)


if __name__ == '__main__':
    raise SystemExit(main())
