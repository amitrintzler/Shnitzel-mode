#!/usr/bin/env python3
"""Report detected capabilities without claiming runtime acceptance."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess

home = Path.home()
engine = home / '.agents/shnitzel/engines/active'
report = {'version': 1, 'acceptance_report': str(Path(__file__).resolve().parents[1] / 'docs/acceptance.md'), 'engine': str(engine.resolve()) if engine.exists() else None, 'runtimes': {}}
for runtime, binary in [('claude', 'claude'), ('codex', 'codex'), ('gemini', 'gemini'), ('cursor', 'cursor-agent'), ('local', 'lms')]:
    executable, version = shutil.which(binary), None
    if executable:
        try:
            result = subprocess.run([executable, '--version'], capture_output=True, text=True, timeout=10)
            version = result.stdout.strip()[:120]
        except (OSError, subprocess.TimeoutExpired):
            pass
    report['runtimes'][runtime] = {'binary': executable, 'version': version, 'live_verified': False}
# Cursor: the engine is Cursor's own pstack plugin, so report what Shnitzel can see of it.
# Cursor also scans ~/.agents/skills and ~/.claude/skills; a second shnitzel-mode or a
# port-translated poteto-mode there is listed beside the plugin's copies.
plugin = home / '.cursor/plugins/local/shnitzel-mode'
report['runtimes']['cursor'].update({
    'shnitzel_plugin': str(plugin.resolve()) if plugin.exists() else None,
    'pstack_models_rule': (home / '.cursor/rules/pstack-models.mdc').is_file(),
    'also_scanned_by_cursor': [str(d / name) for d in (home / '.agents/skills', home / '.claude/skills')
                               for name in ('shnitzel-mode', 'poteto-mode') if (d / name).exists()],
})
# Claude Code: pstack's hook reads a repository's committed .claude/pstack-models.md in place of
# the user sheet. Without its own `session hook: off`, pstack's mandate returns in that repository.
try:
    top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True, timeout=10).stdout.strip()
except (OSError, subprocess.TimeoutExpired):
    top = ''
project_sheet = Path(top or Path.cwd()) / '.claude/pstack-models.md'
if project_sheet.is_file():
    # Split as pstack's read-sheet.sh does (port v0.9.178): only LF ends a line and only the one CR
    # before it is dropped, so `off` followed by a lone CR, or by two CRs, keeps pstack's mandate on.
    text = project_sheet.read_bytes().decode('utf-8', errors='replace').lstrip('﻿')
    *ended, last = text.split('\n')
    lines = [line[:-1] if line.endswith('\r') else line for line in ended] + [last]
    report['runtimes']['claude'].update({'project_sheet': str(project_sheet),
                                         'project_sheet_hook_off': 'session hook: off' in lines})
# Usage recording (Claude Code): on through the plugin's manifest hook or the installer's settings hook.
state = Path(os.environ.get('SHNITZEL_STATE') or home / '.agents/shnitzel')
usage_dir = state / 'usage'
settings_path = Path(os.environ.get('CLAUDE_CONFIG_DIR', str(home / '.claude'))) / 'settings.json'
try:
    settings = json.loads(settings_path.read_text()) if settings_path.is_file() else {}
except ValueError:
    settings = {}
settings_hooks = settings.get('hooks') if isinstance(settings, dict) and isinstance(settings.get('hooks'), dict) else {}
installer_hook = all(any('shnitzel-mode/scripts/usage.py' in str(h.get('command', '')) for e in settings_hooks.get(event, [])
                         if isinstance(e, dict) for h in e.get('hooks', []) if isinstance(h, dict))
                     for event in ('Stop', 'SubagentStop'))
plugins = settings.get('enabledPlugins') if isinstance(settings, dict) and isinstance(settings.get('enabledPlugins'), dict) else {}
plugin_enabled = any(name.split('@')[0] == 'shnitzel-mode' and on for name, on in plugins.items())
probe = usage_dir if usage_dir.exists() else next((d for d in usage_dir.parents if d.exists()), None)
ledgers = sorted(usage_dir.glob('ledger-*.jsonl')) if usage_dir.is_dir() else []
errors = usage_dir / 'errors.jsonl'
opted_out = os.environ.get('SHNITZEL_USAGE', '').lower() in ('off', '0', 'false') or (state / 'usage.off').exists()
report['runtimes']['claude']['usage'] = {
    'hook_active': (installer_hook or plugin_enabled) and not opted_out,
    'installer_hook': installer_hook, 'plugin_enabled': plugin_enabled, 'opted_out': opted_out,
    'ledger_dir': str(usage_dir), 'ledger_writable': bool(probe and os.access(probe, os.W_OK)),
    'ledger_files': len(ledgers), 'last_record_at': None,
    'hook_errors': sum(1 for _ in errors.open()) if errors.is_file() else 0}
if ledgers and ledgers[-1].stat().st_size:
    report['runtimes']['claude']['usage']['last_record_at'] = datetime.fromtimestamp(ledgers[-1].stat().st_mtime, timezone.utc).isoformat()
# Tracing: turn traces ride on the usage hook; OpenTelemetry to the local sink is opt-in (`shnitzel-trace otel on`).
traces = sorted(usage_dir.glob('trace-*.jsonl')) if usage_dir.is_dir() else []
env = settings.get('env') if isinstance(settings, dict) and isinstance(settings.get('env'), dict) else {}
otel_files = sorted((state / 'otel').glob('logs-*.jsonl')) if (state / 'otel').is_dir() else []
report['runtimes']['claude']['trace'] = {
    'turn_traces': report['runtimes']['claude']['usage']['hook_active'], 'trace_files': len(traces),
    'otel_marker': (state / 'otel.on').exists(),
    'otel_env': env.get('CLAUDE_CODE_ENABLE_TELEMETRY') == '1' and env.get('OTEL_EXPORTER_OTLP_PROTOCOL') == 'http/json'
                and str(env.get('OTEL_EXPORTER_OTLP_ENDPOINT', '')).startswith('http://127.0.0.1:'),
    'otel_log_files': len(otel_files),
    'otel_last_received_at': datetime.fromtimestamp(otel_files[-1].stat().st_mtime, timezone.utc).isoformat() if otel_files else None,
    'prompt_or_tool_content_logging': any(str(env.get(k)) == '1' for k in (
        'OTEL_LOG_USER_PROMPTS', 'OTEL_LOG_TOOL_DETAILS', 'OTEL_LOG_TOOL_CONTENT', 'OTEL_LOG_RAW_API_BODIES'))}
# Central data (central.py): where this computer sends usage and traces, if anywhere.
try:
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location('shnitzel_central_doc', Path(__file__).resolve().parents[1] / 'plugins/shnitzel-mode/scripts/central.py')
    _central = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_central)
    _cfg = _central.config()
    _outbox = _central.home() / 'outbox.jsonl'
    _cstate = _central._state()
    report['central'] = {'destination': _cfg and _cfg['url'], 'configured_by': _cfg and _cfg['source'],
                         'waiting': sum(1 for _ in _outbox.open()) if _outbox.is_file() else 0,
                         'last_sent_at': _cstate.get('last_sent_at'), 'last_error': _cstate.get('last_error')}
    _gcfg = _central.git_config()
    report['central']['git'] = _gcfg and {'destination': _gcfg['url'], 'branch': _gcfg['branch'],
                                          'waiting': _central._waiting('git-outbox.jsonl'),
                                          'last_sent_at': _cstate.get('git_last_sent_at'),
                                          'last_error': _cstate.get('git_last_error')}
except Exception as _error:
    report['central'] = {'destination': None, 'error': type(_error).__name__}
report['runtimes']['cowork'] = {'app_installed': Path('/Applications/Claude.app').exists(), 'live_verified': False}
print(json.dumps(report, indent=2))
