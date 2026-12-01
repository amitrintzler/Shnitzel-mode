#!/usr/bin/env python3
"""Shnitzel trace: per-turn traces from the usage hook, a learning summary, ratings, and optional local OpenTelemetry.

  trace.py turns [--days N] [--limit N] [--json]     recent turns: feature, tier, duration, tokens, tools, outcome
  trace.py learn [--days N] [--by tier,feature,...]  what each tier, feature or playbook costs and how it ends
  trace.py rate good|redo|bad [--turn ID]            mark the latest turn (or one turn) for later learning
  trace.py export [--days N] [--csv]                 one row per turn, for a notebook or a spreadsheet
  trace.py otel on|off|status                        Claude Code OpenTelemetry to a local file sink (opt-in)
  trace.py otel-report [--days N]                    API latency, effort and cost from the OpenTelemetry files
  trace.py sink run|start|stop|status|ensure         the local OTLP/HTTP JSON sink on 127.0.0.1

Everything stays under ~/.agents/shnitzel. Nothing is sent anywhere. Turn traces come from the Claude Code
transcript the usage hook already reads, so they work without OpenTelemetry. The OpenTelemetry option adds what
only Claude Code itself knows: request latency, the effort level actually sent, and its own cost estimate.
"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('shnitzel_usage', HERE / 'usage.py')
usage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(usage)

def _saved_port():
    # `otel on` records its port in the marker, so the SessionStart sink and `otel off` agree with settings.json.
    try:
        text = (usage.state_dir().parent / 'otel.on').read_text().strip()
    except OSError:
        return ''
    return text if text.isdigit() else ''


PORT = int(os.environ.get('SHNITZEL_OTEL_PORT') or _saved_port() or 4328)
SINK_MARK = 'shnitzel-mode/scripts/trace.py'
# What `otel on` adds to Claude Code's settings.json "env". Prompts, responses, tool input and tool output
# stay redacted (Claude Code's defaults); OTEL_LOG_TOOL_DETAILS is left off because it logs Bash commands.
OTEL_ENV = {
    'CLAUDE_CODE_ENABLE_TELEMETRY': '1',
    'CLAUDE_CODE_ENHANCED_TELEMETRY_BETA': '1',
    'OTEL_METRICS_EXPORTER': 'otlp',
    'OTEL_LOGS_EXPORTER': 'otlp',
    'OTEL_TRACES_EXPORTER': 'otlp',
    'OTEL_EXPORTER_OTLP_PROTOCOL': 'http/json',
    'OTEL_EXPORTER_OTLP_ENDPOINT': f'http://127.0.0.1:{PORT}',
}
MAX_BODY = 8 * 1024 * 1024
IDLE_EXIT_SECONDS = 12 * 3600


def base():
    return usage.state_dir().parent


def since_iso(days):
    return None if not days else (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def read_jsonl(paths, since=None):
    for path in paths:
        try:
            stream = path.open()
        except OSError:
            continue
        with stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and (not since or str(row.get('at', '')) >= since):
                    yield row


# ---------------------------------------------------------------- turns

def ratings():
    out = {}
    for row in read_jsonl([base() / 'usage/ratings.jsonl']):
        if row.get('turn_id'):
            out[row['turn_id']] = row.get('rating')
    return out


def turns(days=30):
    """One row per turn, built from the ledger (model calls) and trace files (tool spans)."""
    since = since_iso(days)
    table = json.loads(usage.PRICING.read_text())
    calls = usage.load(usage.state_dir(), since)
    spans = list(read_jsonl(sorted(usage.state_dir().glob('trace-*.jsonl')), since))
    rated = ratings()
    rows = {}
    for call in calls:
        key = call.get('turn_id') or 'session:' + str(call.get('session_id'))
        row = rows.setdefault(key, {'turn_id': call.get('turn_id'), 'session_id': call.get('session_id'),
                                    'started_at': call.get('turn_at'), 'ended_at': None, 'feature': None,
                                    'tier': None, 'playbook': None, 'models': set(), 'calls': 0,
                                    'subagent_calls': 0, 'total_tokens': 0, 'output_tokens': 0,
                                    'usd_estimate': 0.0, 'tool_calls': 0, 'tool_errors': 0, 'tool_ms': 0,
                                    'tools': {}, 'stop_reason': None, '_last_main': ''})
        at = str(call.get('at') or '')
        row['started_at'] = row['started_at'] or at
        row['ended_at'] = max(row['ended_at'] or at, at)
        row['calls'] += 1
        row['subagent_calls'] += 1 if call.get('subagent') else 0
        row['total_tokens'] += call.get('total_tokens', 0)
        row['output_tokens'] += call.get('output_tokens', 0)
        row['usd_estimate'] += usage.price(call, table) or 0.0
        row['models'].add(usage.model_key(call.get('model')))
        if call.get('feature') and call['feature'] != 'unattributed' and not row['feature']:
            row['feature'] = call['feature']
        row['tier'] = row['tier'] or call.get('tier')
        row['playbook'] = row['playbook'] or call.get('playbook')
        if not call.get('subagent') and at >= row['_last_main']:
            row['_last_main'], row['stop_reason'] = at, call.get('stop_reason')
    for span in spans:
        row = rows.get(span.get('turn_id'))
        if not row:
            continue
        row['tool_calls'] += 1
        row['tool_errors'] += 0 if span.get('ok') else 1
        row['tool_ms'] += span.get('duration_ms') or 0
        row['tools'][span.get('tool')] = row['tools'].get(span.get('tool'), 0) + 1
        row['ended_at'] = max(row['ended_at'] or '', str(span.get('at') or ''))
    out = []
    for row in rows.values():
        row.pop('_last_main')
        row['models'] = sorted(m for m in row['models'] if m)
        row['feature'] = row['feature'] or 'unattributed'
        row['tier'] = row['tier'] or 'not stated'
        ms = usage_elapsed(row['started_at'], row['ended_at'])
        row['duration_s'] = None if ms is None else round(ms / 1000, 1)
        row['outcome'] = {'end_turn': 'completed', 'max_tokens': 'truncated', 'refusal': 'refused',
                          'tool_use': 'stopped mid-tool', None: 'unknown'}.get(row['stop_reason'], row['stop_reason'])
        row['rating'] = rated.get(row['turn_id'])
        row['usd_estimate'] = round(row['usd_estimate'], 4)
        out.append(row)
    return sorted(out, key=lambda r: str(r['started_at']))


def usage_elapsed(start, end):
    return usage.elapsed_ms(start, end) if start and end else None


def short(value, width):
    value = str(value)
    return value if len(value) <= width else value[:width - 1] + '~'


def cmd_turns(args):
    rows = turns(args.days)[-args.limit:]
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    if not rows:
        print('No traced turns yet. They fill in after the next Claude Code turn with the usage hook on.')
        return 0
    head = f"{'started (UTC)':16}  {'feature':22}  {'tier':10}  {'secs':>6}  {'tokens':>7}  {'USD':>6}  {'tools':>5}  {'err':>3}  outcome"
    print(head)
    for r in rows:
        print(f"{str(r['started_at'])[:16].replace('T', ' '):16}  {short(r['feature'], 22):22}  {r['tier']:10}  "
              f"{'' if r['duration_s'] is None else r['duration_s']:>6}  {usage.compact(r['total_tokens']):>7}  "
              f"{usage.usd_text(r['usd_estimate']):>6}  {r['tool_calls']:>5}  {r['tool_errors']:>3}  "
              f"{r['outcome']}{'  [' + r['rating'] + ']' if r['rating'] else ''}")
    print("\nRate a turn with `shnitzel-trace rate good|redo|bad` (latest turn) so `learn` can tell what paid off.")
    return 0


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def learn(rows, key):
    groups = {}
    for r in rows:
        name = r.get(key) if key != 'model' else (','.join(r['models']) or 'none')
        groups.setdefault(str(name or 'none'), []).append(r)
    out = {}
    for name, items in groups.items():
        rated = [r['rating'] for r in items if r['rating']]
        out[name] = {'turns': len(items),
                     'median_seconds': median([r['duration_s'] for r in items]),
                     'median_tokens': median([r['total_tokens'] for r in items]),
                     'usd_estimate': round(sum(r['usd_estimate'] for r in items), 4),
                     'subagent_share': round(sum(r['subagent_calls'] for r in items) / max(1, sum(r['calls'] for r in items)), 2),
                     'tool_error_rate': round(sum(r['tool_errors'] for r in items) / max(1, sum(r['tool_calls'] for r in items)), 3),
                     'completed_share': round(sum(r['outcome'] == 'completed' for r in items) / len(items), 2),
                     'rated': len(rated), 'good': rated.count('good'), 'redo': rated.count('redo'), 'bad': rated.count('bad')}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]['usd_estimate']))


def cmd_learn(args):
    rows = turns(args.days)
    result = {key: learn(rows, key) for key in args.by}
    if args.json:
        print(json.dumps({'turns': len(rows), 'days': args.days, 'groups': result}, indent=2))
        return 0
    if not rows:
        print('No traced turns yet.')
        return 0
    print(f'Shnitzel learning summary, last {args.days} days: {len(rows)} turns. USD is an API-price estimate.')
    for key, groups in result.items():
        print(f"\n{key:22}  {'turns':>5}  {'med s':>6}  {'med tok':>7}  {'USD':>7}  {'sub%':>4}  {'err%':>4}  {'done%':>5}  good/redo/bad")
        for name, g in groups.items():
            fmt = lambda v: '' if v is None else (f'{v:.0f}' if isinstance(v, float) else str(v))
            print(f"{short(name, 22):22}  {g['turns']:>5}  {fmt(g['median_seconds']):>6}  "
                  f"{usage.compact(int(g['median_tokens'] or 0)):>7}  {usage.usd_text(g['usd_estimate']):>7}  "
                  f"{g['subagent_share'] * 100:>4.0f}  {g['tool_error_rate'] * 100:>4.0f}  {g['completed_share'] * 100:>5.0f}  "
                  f"{g['good']}/{g['redo']}/{g['bad']}")
    print('\nRead it as: a tier or playbook that costs more but is rated redo/bad as often as a cheaper one is not paying off.')
    return 0


def cmd_rate(args):
    rows = turns(0)
    traced = [r['turn_id'] for r in rows if r['turn_id']]
    target = args.turn or (traced[-1] if traced else None)
    if not target:
        print('No traced turn to rate yet.')
        return 1
    if not any(r['turn_id'] == target for r in rows):
        print('Unknown turn id: ' + target)
        return 1
    path = base() / 'usage/ratings.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as out:
        out.write(json.dumps({'at': usage.now(), 'turn_id': target, 'rating': args.rating}) + '\n')
    print(f'Rated turn {target}: {args.rating}')
    return 0


def cmd_export(args):
    rows = turns(args.days)
    if not args.csv:
        for r in rows:
            print(json.dumps(r, separators=(',', ':')))
        return 0
    fields = ['turn_id', 'session_id', 'started_at', 'ended_at', 'duration_s', 'feature', 'tier', 'playbook',
              'models', 'calls', 'subagent_calls', 'total_tokens', 'output_tokens', 'usd_estimate', 'tool_calls',
              'tool_errors', 'tool_ms', 'stop_reason', 'outcome', 'rating']
    writer = csv.DictWriter(sys.stdout, fieldnames=fields, extrasaction='ignore')
    writer.writeheader()
    for r in rows:
        writer.writerow({**r, 'models': ' '.join(r['models'])})
    return 0


# ---------------------------------------------------------------- OpenTelemetry settings

def settings_path():
    return Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'settings.json'


def otel_settings(text, add, sink_command):
    """settings.json text with Shnitzel's OpenTelemetry env and sink hook added or removed. Touches no other entry.
    Never overwrites an env value the user set differently; raises ValueError naming it instead."""
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict) or not isinstance(data.get('env', {}), dict) or not isinstance(data.get('hooks', {}), dict):
        raise ValueError('settings.json is not an object with env and hooks objects')
    env, hooks = data.setdefault('env', {}), data.setdefault('hooks', {})
    if add:
        clash = sorted(k for k, v in OTEL_ENV.items() if k in env and str(env[k]) != v)
        if clash:
            raise ValueError('already set to other values, left unchanged: ' + ', '.join(clash))
        env.update(OTEL_ENV)
    else:
        for key, value in OTEL_ENV.items():
            if str(env.get(key)) == value:
                env.pop(key)
    entries = hooks.get('SessionStart', [])
    if not isinstance(entries, list):
        raise ValueError('settings.json hooks.SessionStart is not a list')
    kept = [e for e in entries if not (isinstance(e, dict) and any(
        isinstance(h, dict) and SINK_MARK in str(h.get('command', '')) for h in e.get('hooks', [])))]
    if add and sink_command:
        kept.append({'hooks': [{'type': 'command', 'command': sink_command, 'timeout': 5}]})
    if kept:
        hooks['SessionStart'] = kept
    else:
        hooks.pop('SessionStart', None)
    for key in ('env', 'hooks'):
        if not data[key]:
            data.pop(key)
    return json.dumps(data, indent=2) + '\n'


def marker():
    return base() / 'otel.on'


def write_settings(add):
    path = settings_path()
    before = path.read_text() if path.exists() else ''
    # A marketplace install starts the sink from plugin.json; its cache path changes with each version.
    command = None if '/plugins/cache/' in str(HERE) else f'python3 "{HERE / "trace.py"}" sink ensure'
    after = otel_settings(before, add, command)
    if before == after:
        return False
    if path.exists():
        backup = base() / 'backups' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup / 'settings.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.shnitzel-tmp')
    tmp.write_text(after)
    tmp.replace(path)
    return True


def cmd_otel(args):
    if args.state == 'status':
        path = settings_path()
        try:
            env = json.loads(path.read_text()).get('env', {}) if path.exists() else {}
        except ValueError:
            env = {}
        print(json.dumps({'marker': marker().exists(), 'settings': str(path),
                          'settings_env_set': all(str(env.get(k)) == v for k, v in OTEL_ENV.items()),
                          'sink': sink_status(), 'files': [str(p) for p in sorted(otel_dir().glob('*.jsonl'))][-6:]}, indent=2))
        return 0
    if args.state == 'on':
        try:
            changed = write_settings(True)
        except ValueError as error:
            print('OpenTelemetry not turned on: ' + str(error))
            return 1
        marker().parent.mkdir(parents=True, exist_ok=True)
        marker().write_text(str(PORT))
        sink_start()
        print(('Updated ' if changed else 'Already set in ') + str(settings_path()) +
              f'. Sink on 127.0.0.1:{PORT} writes to {otel_dir()}. Start a new Claude Code session to begin exporting.')
        return 0
    try:
        write_settings(False)
    except ValueError as error:
        print('settings.json left unchanged: ' + str(error))
    marker().unlink(missing_ok=True)
    sink_stop()
    print('OpenTelemetry export off. Existing files under ' + str(otel_dir()) + ' are kept.')
    return 0


# ---------------------------------------------------------------- local OTLP/HTTP JSON sink

def otel_dir():
    return base() / 'otel'


def pid_file():
    return otel_dir() / 'sink.pid'


def port_open(port=PORT):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.3):
            return True
    except OSError:
        return False


def sink_status():
    pid = pid_file().read_text().strip() if pid_file().exists() else None
    return {'listening': port_open(), 'port': PORT, 'pid': pid}


class Sink(BaseHTTPRequestHandler):
    last = [time.time()]

    def log_message(self, *args):
        pass

    def do_POST(self):
        Sink.last[0] = time.time()
        signal_name = self.path.rstrip('/').rsplit('/', 1)[-1]
        if signal_name not in ('logs', 'metrics', 'traces'):
            return self.reply(404)
        if 'json' not in (self.headers.get('Content-Type') or ''):
            # Claude Code must use OTEL_EXPORTER_OTLP_PROTOCOL=http/json for this sink.
            return self.reply(415)
        length = int(self.headers.get('Content-Length') or 0)
        if length <= 0 or length > MAX_BODY:
            return self.reply(413)
        body = self.rfile.read(length)
        try:
            payload = json.loads(body)
        except ValueError:
            return self.reply(400)
        day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        with (otel_dir() / f'{signal_name}-{day}.jsonl').open('a') as out:
            out.write(json.dumps({'received_at': usage.now(), 'body': payload}, separators=(',', ':')) + '\n')
        self.reply(200, b'{}')

    def reply(self, code, body=b''):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def sink_run():
    otel_dir().mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Sink)
    pid_file().write_text(str(os.getpid()))

    def idle():
        while True:
            time.sleep(60)
            if time.time() - Sink.last[0] > IDLE_EXIT_SECONDS:
                server.shutdown()
                return
    threading.Thread(target=idle, daemon=True).start()
    try:
        server.serve_forever()
    finally:
        pid_file().unlink(missing_ok=True)


def sink_start():
    if port_open():
        return False
    otel_dir().mkdir(parents=True, exist_ok=True)
    with (otel_dir() / 'sink.log').open('a') as log:
        subprocess.Popen([sys.executable, str(HERE / 'trace.py'), 'sink', 'run'], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, start_new_session=True, close_fds=True)
    return True


def sink_stop():
    if pid_file().exists():
        try:
            os.kill(int(pid_file().read_text().strip()), signal.SIGTERM)
        except (ValueError, OSError):
            pass
        pid_file().unlink(missing_ok=True)


def cmd_sink(args):
    if args.action == 'run':
        sink_run()
    elif args.action == 'ensure':
        # SessionStart hook: cheap no-op unless `otel on` was run. Never fails the session.
        try:
            if marker().exists():
                sink_start()
        except Exception:
            pass
    elif args.action == 'start':
        print('started' if sink_start() else 'already listening on 127.0.0.1:' + str(PORT))
    elif args.action == 'stop':
        sink_stop()
        print('stopped')
    else:
        print(json.dumps(sink_status(), indent=2))
    return 0


def attributes(items):
    out = {}
    for item in items or []:
        value = item.get('value') or {}
        for kind in ('stringValue', 'intValue', 'doubleValue', 'boolValue'):
            if kind in value:
                out[item.get('key')] = value[kind]
    return out


def otel_records(days):
    since = since_iso(days)
    for row in read_jsonl(sorted(otel_dir().glob('logs-*.jsonl'))):
        if since and str(row.get('received_at', '')) < since:
            continue
        for resource in (row.get('body') or {}).get('resourceLogs', []):
            for scope in resource.get('scopeLogs', []):
                for record in scope.get('logRecords', []):
                    yield attributes(record.get('attributes'))


def cmd_otel_report(args):
    groups = {}
    count = 0
    for attrs in otel_records(args.days):
        if attrs.get('event.name') != 'api_request':
            continue
        count += 1
        key = (str(attrs.get('effort') or 'none'), str(attrs.get('query_source') or '?'), usage.model_key(attrs.get('model')))
        g = groups.setdefault(key, {'requests': 0, 'ms': [], 'cost_usd': 0.0, 'output_tokens': 0})
        g['requests'] += 1
        try:
            g['ms'].append(float(attrs.get('duration_ms')))
            g['cost_usd'] += float(attrs.get('cost_usd') or 0)
            g['output_tokens'] += int(attrs.get('output_tokens') or 0)
        except (TypeError, ValueError):
            pass
    if args.json:
        print(json.dumps({f'{e}|{s}|{m}': {**g, 'ms': None, 'median_ms': median(g['ms'])}
                          for (e, s, m), g in groups.items()}, indent=2))
        return 0
    if not count:
        print(f'No OpenTelemetry api_request events under {otel_dir()}. Run `shnitzel-trace otel on`, '
              'start a new Claude Code session, and check `shnitzel-trace otel status`.')
        return 0
    print(f'Claude Code OpenTelemetry, last {args.days} days: {count} API requests (cost is Claude Code\'s own estimate).')
    print(f"{'effort':7}  {'source':24}  {'model':16}  {'reqs':>5}  {'med ms':>7}  {'out tok':>7}  {'USD':>7}")
    for (effort, source, model), g in sorted(groups.items(), key=lambda kv: -kv[1]['cost_usd']):
        print(f"{effort:7}  {short(source, 24):24}  {short(model, 16):16}  {g['requests']:>5}  "
              f"{median(g['ms']) or 0:>7.0f}  {usage.compact(g['output_tokens']):>7}  {usage.usd_text(g['cost_usd']):>7}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='shnitzel-trace', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('turns')
    p.add_argument('--days', type=int, default=7)
    p.add_argument('--limit', type=int, default=20)
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('learn')
    p.add_argument('--days', type=int, default=30)
    p.add_argument('--by', default='tier,feature,playbook', type=lambda s: [x for x in s.split(',') if x])
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('rate')
    p.add_argument('rating', choices=['good', 'redo', 'bad'])
    p.add_argument('--turn')
    p = sub.add_parser('export')
    p.add_argument('--days', type=int, default=0)
    p.add_argument('--csv', action='store_true')
    p = sub.add_parser('otel')
    p.add_argument('state', choices=['on', 'off', 'status'])
    p = sub.add_parser('otel-report')
    p.add_argument('--days', type=int, default=7)
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('sink')
    p.add_argument('action', choices=['run', 'start', 'stop', 'status', 'ensure'])
    args = parser.parse_args(argv)
    if getattr(args, 'by', None):
        bad = set(args.by) - {'tier', 'feature', 'playbook', 'model'}
        if bad:
            parser.error('unknown --by: ' + ', '.join(sorted(bad)))
    return {'turns': cmd_turns, 'learn': cmd_learn, 'rate': cmd_rate, 'export': cmd_export, 'otel': cmd_otel,
            'otel-report': cmd_otel_report, 'sink': cmd_sink}[args.command](args) or 0


if __name__ == '__main__':
    raise SystemExit(main())
