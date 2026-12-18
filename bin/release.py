#!/usr/bin/env python3
"""Release helper for Shnitzel.

  bin/release.py version              print the version in plugin.json
  bin/release.py bump X.Y.Z           write X.Y.Z everywhere a release names it, add a CHANGELOG heading
  bin/release.py check [--tag TAG]    fail unless every version agrees, the CHANGELOG has a written
                                      section for it and, with --tag, TAG is shnitzel-mode--vX.Y.Z
  bin/release.py notes [X.Y.Z]        print that version's CHANGELOG section (the GitHub Release notes)

The release workflow runs `check --tag` and `notes`; a maintainer runs `bump` in the release PR.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'plugins/shnitzel-mode'
TAG_PREFIX = 'shnitzel-mode--v'
PLACEHOLDER = 'Describe this release.'
SEMVER = re.compile(r'^\d+\.\d+\.\d+$')
V = r'\d+\.\d+\.\d+'

MANIFESTS = [PLUGIN / '.claude-plugin/plugin.json', PLUGIN / '.codex-plugin/plugin.json',
             PLUGIN / '.cursor-plugin/plugin.json']
MARKETPLACES = [ROOT / '.claude-plugin/marketplace.json', ROOT / '.agents/plugins/marketplace.json']
# Each pattern has one group, the version. Every pattern must match at least once.
TEXT = {
    'README.md': [r'Current release: \*\*(' + V + r')\*\*'],
    'CAPABILITIES.md': [r'Shnitzel (' + V + r') provides'],
    'docs/architecture.md': [r'Current for Shnitzel (' + V + r')\.'],
    'docs/mac-setup.md': [r'Install Shnitzel (' + V + r') in Claude Code'],
    'docs/cloud-sessions.md': [r'ref=shnitzel-mode--v(' + V + r')\n', r'dist="\$HOME/\.agents/shnitzel/dist/(' + V + r')"',
                               r'~/\.agents/shnitzel/dist/(' + V + r')/bin/cloud-setup\.sh --check'],
}


def die(msg):
    print(f'release: {msg}', file=sys.stderr)
    sys.exit(1)


def current():
    return json.loads(MANIFESTS[0].read_text())['version']


def versions():
    found = {}
    for path in MANIFESTS:
        found[str(path.relative_to(ROOT))] = json.loads(path.read_text())['version']
    for path in MARKETPLACES:
        entry = next(p for p in json.loads(path.read_text())['plugins'] if p['name'] == 'shnitzel-mode')
        found[str(path.relative_to(ROOT))] = entry['version']
    for name, patterns in TEXT.items():
        text = (ROOT / name).read_text()
        for pattern in patterns:
            hits = re.findall(pattern, text)
            found[f'{name} /{pattern}/'] = hits[0] if len(set(hits)) == 1 else (','.join(sorted(set(hits))) or 'missing')
    return found


def section(version):
    text = (ROOT / 'CHANGELOG.md').read_text()
    match = re.search(r'^# ' + re.escape(version) + r'\n(.*?)(?=^# \d|\Z)', text, re.S | re.M)
    return match.group(1).strip() if match else None


def check(tag=None):
    version = current()
    problems = [f'{where} says {got}' for where, got in versions().items() if got != version]
    body = section(version)
    if not body or PLACEHOLDER in body:
        problems.append(f'CHANGELOG.md has no written section for {version}')
    if tag is not None and tag != TAG_PREFIX + version:
        problems.append(f'tag {tag} does not match plugin version {version} (expected {TAG_PREFIX}{version})')
    if problems:
        die(f'version {version} is not consistent:\n  ' + '\n  '.join(problems))
    print(f'release: {version} consistent' + (f', tag {tag} matches' if tag else ''))


def bump(new):
    if not SEMVER.match(new):
        die(f'{new} is not X.Y.Z')
    old = current()
    for path in MANIFESTS:
        data = json.loads(path.read_text())
        data['version'] = new
        path.write_text(json.dumps(data, indent=2) + '\n')
    for path in MARKETPLACES:
        data = json.loads(path.read_text())
        for entry in data['plugins']:
            if entry['name'] == 'shnitzel-mode':
                entry['version'] = new
        path.write_text(json.dumps(data, indent=2) + '\n')
    for name, patterns in TEXT.items():
        path = ROOT / name
        text = path.read_text()
        for pattern in patterns:
            text, count = re.subn(pattern, lambda m: m.group(0).replace(m.group(1), new), text)
            if not count:
                die(f'{name}: no match for /{pattern}/')
        path.write_text(text)
    changelog = ROOT / 'CHANGELOG.md'
    if section(new) is None:
        changelog.write_text(f'# {new}\n\n{PLACEHOLDER}\n\n' + changelog.read_text())
    print(f'release: {old} -> {new}; write the CHANGELOG section, then run bin/release.py check')


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__.strip())
        return
    cmd, rest = argv[0], argv[1:]
    if cmd == 'version':
        print(current())
    elif cmd == 'bump' and len(rest) == 1:
        bump(rest[0])
    elif cmd == 'check':
        tag = rest[1] if rest[:1] == ['--tag'] and len(rest) == 2 else None
        if rest and tag is None:
            die('usage: check [--tag TAG]')
        check(tag)
    elif cmd == 'notes':
        version = rest[0] if rest else current()
        body = section(version)
        if not body:
            die(f'no CHANGELOG section for {version}')
        print(body)
    else:
        die(f'unknown command; see {Path(__file__).name} --help')


if __name__ == '__main__':
    main(sys.argv[1:])
