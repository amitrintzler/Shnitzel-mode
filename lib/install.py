#!/usr/bin/env python3
"""Owned Shnitzel installation. Dry run unless --apply is supplied."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
BEGIN, END = '<!-- shnitzel-mode:begin -->', '<!-- shnitzel-mode:end -->'
ROLES = ['feature, refactoring', 'bug-fix', 'perf-issue', 'hillclimb', 'judgment and prose', 'strongest judgment', 'swarm workers', 'thermos reviewers', 'no-comments reviewer']
PANELS = ['arena runners', 'arena cross-judge pool', 'interrogate reviewers']
# Roles pstack retired (one-file how, why and reflect; architect panel). setup-pstack drops their lines.
# The installer removes only the lines it wrote itself (inherit-parent); a user's own value stays.
RETIRED = ['how explorer', 'how explainer', 'how critics', 'why investigators', 'why synthesizer', 'reflect tooling',
           'reflect judgment, divergent, synthesizer', 'architect runners']


CURSOR_PLUGIN = ROOT / 'plugins/shnitzel-mode'
CURSOR_RULE = CURSOR_PLUGIN / 'rules/shnitzel-mode.mdc'
USAGE_SCRIPT = CURSOR_PLUGIN / 'scripts/usage.py'
USAGE_MARK = 'shnitzel-mode/scripts/usage.py'


def usage_settings(text, add):
    """Claude Code settings.json text with Shnitzel's usage hook added or removed. Touches no other entry."""
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict) or not isinstance(data.get('hooks', {}), dict):
        raise ValueError('settings.json is not an object with a hooks object')
    hooks = data.setdefault('hooks', {})
    command = f'python3 "{USAGE_SCRIPT}" hook'
    for event in ('Stop', 'SubagentStop'):
        entries = hooks.get(event, [])
        if not isinstance(entries, list):
            raise ValueError('settings.json hooks.' + event + ' is not a list')
        ours = [e for e in entries if isinstance(e, dict) and any(
            isinstance(h, dict) and USAGE_MARK in str(h.get('command', '')) for h in e.get('hooks', []))]
        current = [h.get('command') for e in ours for h in e.get('hooks', []) if isinstance(h, dict)]
        if add and current == [command]:
            continue
        kept = [e for e in entries if e not in ours]
        if add:
            kept.append({'hooks': [{'type': 'command', 'command': command, 'timeout': 10}]})
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    if not hooks:
        data.pop('hooks')
    return json.dumps(data, indent=2) + '\n'


def admission(skill, workflows, sheet):
    """The standing Shnitzel instruction. One text for every runtime; only the references differ."""
    return ('Shnitzel admission: answer ordinary questions directly. '
            'In a chat with the user, when you take on work rather than only answer, write `Shnitzel tier: <direct|focused|standard|deep>` once on its own line before starting, so the usage report can see the choice. Leave it out of files, commits, messages you send, JSON or schema output, and any reply that a program or a one-shot run reads. '
            'For implementation show brief meaningful approaches unless the user already selected one. '
            'For a clear bounded reversible change this paragraph is sufficient: after the approach is selected, make the smallest change and verify its behavior. Do not read the full router or config for such focused work. Use no feature documents, delegates or unrequested commits. Risk overrides diff size. '
            'Honor explicit task authorization and host/repository permissions. Explicit hard caps require verified enforcement.\n'
            f'For standard/deep, uncertain or capped work read {skill}, then use relevant workflows {workflows}. Read model roles from {sheet} only when dispatching. '
            'Read only relevant references. Explicit poteto-mode selects the full upstream workflow.')


def cursor_rule():
    """The always-applied rule the Cursor plugin ships. Cursor supplies pstack natively."""
    return ('---\ndescription: Shnitzel admission, decides how much process a request gets before pstack runs\nalwaysApply: true\n---\n'
            + admission('the shnitzel-mode skill', "from Cursor's pstack plugin", '~/.cursor/rules/pstack-models.mdc') + '\n')


def block(text, body):
    replacement = BEGIN + '\n' + body.strip() + '\n' + END if body else ''
    if text.count(BEGIN) != text.count(END) or text.count(BEGIN) > 1:
        raise ValueError('malformed or duplicate Shnitzel block')
    if BEGIN in text:
        return re.sub(re.escape(BEGIN) + r'.*?' + re.escape(END), lambda _: replacement, text, flags=re.S)
    return text + ('\n' if text and not text.endswith('\n') else '') + replacement + ('\n' if replacement else '')


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def install(home, targets, apply=False, uninstall=False, engine=None, local_root=None, all_skills=False, usage=True):
    state, skills = home / '.agents/shnitzel', home / '.agents/skills'
    own_path = state / 'install-ownership.json'
    own = json.loads(own_path.read_text()) if own_path.exists() else {'version': 1, 'links': {}, 'sheets': {}}
    if own.get('version') != 1:
        raise ValueError('unsupported ownership version')
    engine = engine or state / 'engines/active'
    own['links'] = {str(Path(k) if Path(k).is_absolute() else skills / k): v for k, v in own['links'].items()}
    rules = {'claude': Path(os.environ.get('CLAUDE_CONFIG_DIR', str(home / '.claude'))) / 'CLAUDE.md',
             'codex': Path(os.environ.get('CODEX_HOME', str(home / '.codex'))) / 'AGENTS.md',
             'gemini': home / '.gemini/GEMINI.md', 'cowork': state / 'cowork/START.md',
             'local': (local_root or Path.cwd()) / 'AGENTS.md'}
    sheets = {k: p.parent / 'pstack-models.md' for k, p in rules.items()}
    sheets['local'] = (local_root or Path.cwd()) / '.agents/pstack-models.md'
    cursor_link = home / '.cursor/plugins/local/shnitzel-mode'
    writes, links, removes, warnings = {}, {}, [], []
    for target in targets:
        if target == 'cursor':
            # Cursor's own pstack plugin supplies the engine and owns pstack-models.mdc.
            # The Shnitzel plugin carries its admission as an always-applied rule.
            continue
        if target == 'claude':
            # Measured usage per feature: Claude Code's Stop and SubagentStop hooks append token counts
            # to ~/.agents/shnitzel/usage. A marketplace install gets the same hook from plugin.json.
            settings = rules['claude'].parent / 'settings.json'
            before = settings.read_text() if settings.exists() else ''
            try:
                after = usage_settings(before, usage and not uninstall)
                if (json.loads(before) if before.strip() else {}) != json.loads(after) and (before or usage and not uninstall):
                    writes[settings] = after
            except ValueError as error:
                warnings.append('usage hook not changed: ' + str(error))
        path, sheet = rules[target], sheets[target]
        before = path.read_text() if path.exists() else ''
        instruction = admission(f'{skills}/shnitzel-mode/SKILL.md', f'at {engine}/plugins/pstack', sheet)
        after = block(before, '' if uninstall else instruction)
        if before != after:
            writes[path] = after
        before = sheet.read_text() if sheet.exists() else ''
        if uninstall:
            held = own['sheets'].get(str(sheet))
            if held:
                if sha(before) != held['installed_sha256']:
                    raise ValueError('model sheet changed; preserve and remove managed hook setting manually: ' + str(sheet))
                if held['existed']:
                    writes[sheet] = held['original']
                else:
                    removes.append(sheet)
        else:
            defaults = '# pstack model configuration\n\n' + '\n'.join(r + ': inherit-parent' for r in ROLES)
            defaults += '\n' + '\n'.join(r + ': inherit-parent, inherit-parent' for r in PANELS) + '\ndefault effort: session\n'
            after = re.sub(r'^session hook:.*(?:\n|$)', '', before or defaults, flags=re.M)
            for role in RETIRED:
                after = re.sub(r'^' + re.escape(role) + r'\s*:\s*inherit-parent(?:\s*,\s*inherit-parent)*\s*(?:\n|$)', '', after, flags=re.M)
            after = after.rstrip()
            # Roles added upstream after a sheet was written fall back to their stamped
            # model (often opus). Add only the missing lines; never change a user's choice.
            missing = [r + ': inherit-parent' for r in ROLES
                       if not re.search(r'^' + re.escape(r) + r'\s*:', after, flags=re.M)]
            missing += [r + ': inherit-parent, inherit-parent' for r in PANELS
                        if not re.search(r'^' + re.escape(r) + r'\s*:', after, flags=re.M)]
            after += ''.join('\n' + line for line in missing) + '\nsession hook: off\n'
            if before != after:
                writes[sheet] = after
                if str(sheet) not in own['sheets']:
                    own['sheets'][str(sheet)] = {'existed': sheet.exists(), 'original': before}
                own['sheets'][str(sheet)]['installed_sha256'] = sha(after)
    target_keys = {('local:' + str((local_root or Path.cwd()).resolve())) if t == 'local' else t for t in targets}
    installed_targets = set(own.get('runtimes', []))
    remaining_targets = installed_targets - target_keys if uninstall else installed_targets | target_keys
    if uninstall:
        removable_roots = ([skills] if not remaining_targets else [])
        if 'claude' in targets:
            removable_roots.append(rules['claude'].parent / 'skills')
        if 'gemini' in targets:
            removable_roots.append(home / '.gemini/skills')
        if 'cursor' in targets:
            removable_roots.append(cursor_link.parent)
        for name, dest in own['links'].items():
            link = Path(name)
            if link.parent in removable_roots and link.is_symlink() and os.readlink(link) == dest:
                removes.append(link)
    elif not uninstall:
        if 'cursor' in targets:
            dest = str(CURSOR_PLUGIN)
            if cursor_link.exists() or cursor_link.is_symlink():
                owned = cursor_link.is_symlink() and own['links'].get(str(cursor_link)) == os.readlink(cursor_link)
                if not (cursor_link.is_symlink() and os.readlink(cursor_link) == dest) and not owned:
                    raise ValueError('plugin collision; refusing to replace ' + str(cursor_link))
            if not (cursor_link.is_symlink() and os.readlink(cursor_link) == dest):
                links[str(cursor_link)] = dest
            own['links'][str(cursor_link)] = dest
        # Cursor also scans ~/.agents/skills and ~/.claude/skills, so a Cursor-only
        # install links no skills there: the plugin already lists them.
        skill_targets = [t for t in targets if t != 'cursor']
        sources = list((ROOT / 'plugins/shnitzel-mode/skills').iterdir()) if skill_targets else []
        if skill_targets and (engine / 'plugins/pstack/skills').exists():
            sources += list((engine / 'plugins/pstack/skills').iterdir())
        planned_names = {}
        for source in sources:
            if not (source / 'SKILL.md').is_file():
                continue
            if not all_skills and source.name not in {'shnitzel-mode', 'setup-shnitzel-mode', 'poteto-mode'}:
                continue
            if source.name in planned_names and planned_names[source.name] != str(source):
                raise ValueError('upstream/Shnitzel skill-name collision: ' + source.name)
            planned_names[source.name] = str(source)
            locations = [skills]
            if 'claude' in remaining_targets:
                locations.append(rules['claude'].parent / 'skills')
            if 'gemini' in remaining_targets:
                locations.append(home / '.gemini/skills')
            for location in locations:
                link, dest = location / source.name, str(source)
                if link.exists() or link.is_symlink():
                    if link.is_symlink() and os.readlink(link) == dest:
                        own['links'][str(link)] = dest
                        continue
                    if not (link.is_symlink() and own['links'].get(str(link)) == os.readlink(link)):
                        raise ValueError('skill collision; refusing to replace ' + str(link))
                links[str(link)] = dest
                own['links'][str(link)] = dest
        legacy, proposal = home / '.agents/model-roles.md', state / 'legacy-model-roles-proposal.md'
        if legacy.is_file() and not proposal.exists():
            writes[proposal] = '# Legacy roles, proposal only\n\nValidate models per runtime before importing. Original retained.\n\n' + legacy.read_text()
        conf = home / '.agents/watch.conf'
        if not conf.exists():
            writes[conf] = (ROOT / 'config/watch.example.conf').read_text()
    plan = {'writes': [str(p) for p in writes], 'links': dict(links),
            'removes': [str(p) for p in removes], 'engine_available': (engine / 'plugins/pstack/skills').is_dir(),
            'applied': apply, 'model_defaults': 'inherit parent, reduced diversity until configured'}
    if warnings:
        plan['warnings'] = warnings
    if apply:
        backups = state / 'backups' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        for path, content in writes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                backups.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, backups / (sha(str(path))[:12] + '-' + path.name))
            tmp = path.with_name(path.name + '.shnitzel-tmp')
            tmp.write_text(content)
            tmp.replace(path)
        for name, dest in links.items():
            link = Path(name)
            link.parent.mkdir(parents=True, exist_ok=True)
            link.unlink(missing_ok=True)
            link.symlink_to(dest)
        for path in removes:
            path.unlink(missing_ok=True)
        if uninstall:
            for target in targets:
                if target in sheets:
                    own['sheets'].pop(str(sheets[target]), None)
            own['links'] = {n: d for n, d in own['links'].items() if Path(n).is_symlink() and os.readlink(n) == d}
        state.mkdir(parents=True, exist_ok=True)
        own['runtimes'] = sorted(remaining_targets)
        tmp = own_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(own, indent=2) + '\n')
        tmp.replace(own_path)
    return plan


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runtime', nargs='?', choices=['all', 'claude', 'codex', 'gemini', 'cowork', 'local', 'cursor'], default='all',
                   help='all = claude, codex, gemini, cowork; cursor and local are explicit')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--uninstall', action='store_true')
    p.add_argument('--home', type=Path, default=Path.home())
    p.add_argument('--engine', type=Path)
    p.add_argument('--local-root', type=Path)
    p.add_argument('--all-skills', action='store_true', help='discover every optional skill; increases standing metadata')
    p.add_argument('--no-usage-hook', action='store_true',
                   help='Claude Code: do not record per-feature token usage (removes the hook if present)')
    a = p.parse_args()
    targets = ['claude', 'codex', 'gemini', 'cowork'] if a.runtime == 'all' else [a.runtime]
    print(json.dumps(install(a.home, targets, a.apply, a.uninstall, a.engine, a.local_root, a.all_skills, not a.no_usage_hook), indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(str(error))
