#!/usr/bin/env python3
"""Release helper for Shnitzel.

  bin/release.py version              print the version in plugin.json
  bin/release.py bump X.Y.Z           write X.Y.Z everywhere a release names it, add a CHANGELOG heading
  bin/release.py check [--tag TAG]    fail unless every version agrees, the CHANGELOG has a written
                                      section for it and, with --tag, TAG is shnitzel-mode--vX.Y.Z
  bin/release.py notes [X.Y.Z]        print that version's CHANGELOG section (the GitHub Release notes)
  bin/release.py plan                 print, as JSON, whether main should be released now and as which version
  bin/release.py auto X.Y.Z SINCE     bump to X.Y.Z and write its CHANGELOG section from the commits since tag SINCE

The release workflow runs `plan` on every push to main. Changes that ship (skills, hooks, scripts, the
installer, the lock, the manifests) are released; docs, README, tests and CI changes alone are not. A merged
change that already set a higher version with a written CHANGELOG section is released as it is; otherwise
the workflow runs `auto` with a semver bump read from the commits since the last release:
a `!` after the type or `BREAKING CHANGE` is major, `feat` or a changed upstream lock is minor,
anything else is patch.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'plugins/shnitzel-mode'
TAG_PREFIX = 'shnitzel-mode--v'
PLACEHOLDER = 'Describe this release.'
SEMVER = re.compile(r'^\d+\.\d+\.\d+$')
V = r'\d+\.\d+\.\d+'

MANIFESTS = [PLUGIN / '.claude-plugin/plugin.json', PLUGIN / '.codex-plugin/plugin.json',
             PLUGIN / '.cursor-plugin/plugin.json', ROOT / 'gemini-extension.json']
MARKETPLACES = [ROOT / '.claude-plugin/marketplace.json', ROOT / '.agents/plugins/marketplace.json']
# Each pattern has one group, the version. Every pattern must match at least once.
TEXT = {
    'README.md': [r'Current release: \*\*(' + V + r')\*\*', r'shnitzel-mode--v(' + V + r')\b'],
    'docs/codex.md': [r'shnitzel-mode--v(' + V + r')\b'],
    'docs/cursor.md': [r'shnitzel-mode--v(' + V + r')\b'],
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


def bump(new, quiet=False):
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
    if not quiet:
        print(f'release: {old} -> {new}; write the CHANGELOG section, then run bin/release.py check')


# Paths that do not change what an install gets. Everything else ships.
NO_RELEASE_PREFIXES = ('docs/', 'tests/', '.github/', 'evals/')
NO_RELEASE_FILES = {'README.md', 'CHANGELOG.md', 'CONTRIBUTING.md', 'CAPABILITIES.md', 'NOTICE.md', 'LICENSE',
                    '.gitignore', 'plugins/shnitzel-mode/README.md'}
LOCK = 'config/upstream-lock.json'


def ships(path):
    return path not in NO_RELEASE_FILES and not path.startswith(NO_RELEASE_PREFIXES)


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def parse(version):
    return tuple(int(x) for x in version.split('.'))


def tags():
    found = [line[len(TAG_PREFIX):] for line in git('tag', '-l', TAG_PREFIX + '*').split()]
    return sorted((v for v in found if SEMVER.match(v)), key=parse)


def commits(since):
    raw = git('log', '--no-merges', '--format=%h%x1f%s%x1f%b%x1e', f'{TAG_PREFIX}{since}..HEAD')
    return [tuple(part.strip() for part in entry.split('\x1f')) for entry in raw.split('\x1e') if entry.strip()]


def level(since, changed):
    found = commits(since)
    if any(re.match(r'^\w+(\([^)]*\))?!:', subject) or 'BREAKING CHANGE' in body for _, subject, body in found):
        return 'major'
    if LOCK in changed or any(re.match(r'^feat(\([^)]*\))?:', subject) for _, subject, _ in found):
        return 'minor'
    return 'patch'


def next_version(version, step):
    major, minor, patch_ = parse(version)
    return {'major': f'{major + 1}.0.0', 'minor': f'{major}.{minor + 1}.0', 'patch': f'{major}.{minor}.{patch_ + 1}'}[step]


def plan():
    version = current()
    released = tags()
    result = {'current': version, 'last': released[-1] if released else None, 'release': False, 'bump': False}
    written = bool(section(version)) and PLACEHOLDER not in (section(version) or '')
    if not released:
        result.update(release=written, version=version,
                      reason='first release' if written else f'CHANGELOG has no written section for {version}')
        return result
    last = released[-1]
    if parse(version) < parse(last):
        result['reason'] = f'plugin version {version} is behind the last release {last}'
        return result
    if parse(version) > parse(last):
        result.update(release=written, version=version,
                      reason='the merged change set the version' if written
                      else f'CHANGELOG has no written section for {version}')
        return result
    changed = [path for path in git('diff', '--name-only', f'{TAG_PREFIX}{last}..HEAD').split() if path]
    shipping = [path for path in changed if ships(path)]
    if not shipping:
        result['reason'] = 'no changes that ship since ' + last + (' (docs, tests or CI only)' if changed else '')
        return result
    step = level(last, shipping)
    result.update(release=True, bump=True, version=next_version(last, step), level=step,
                  reason=f'{len(shipping)} shipping file(s) changed since {last}', files=shipping[:20])
    return result


def auto(new, since):
    found = commits(since)
    if not found:
        die(f'no commits since {TAG_PREFIX}{since}')
    changed = [path for path in git('diff', '--name-only', f'{TAG_PREFIX}{since}..HEAD').split() if ships(path)]
    bump(new, quiet=True)
    lines = [f'Released automatically from the changes merged since {since}:', '']
    lines += [f'- {subject} (`{sha}`)' for sha, subject, _ in found]
    if LOCK in changed:
        lock = json.loads((ROOT / LOCK).read_text())
        lines += ['', f"Engine: pstack-claude {lock['port']['tag']} on original pstack {lock['original_version']}."]
    lines += ['', 'Shipping files changed: ' + ', '.join(f'`{path}`' for path in changed[:15])
              + (f' and {len(changed) - 15} more' if len(changed) > 15 else '') + '.']
    changelog = ROOT / 'CHANGELOG.md'
    changelog.write_text(changelog.read_text().replace(PLACEHOLDER, '\n'.join(lines), 1))
    print(f'release: {new} written from {len(found)} commit(s) since {since}')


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
    elif cmd == 'plan':
        print(json.dumps(plan()))
    elif cmd == 'auto' and len(rest) == 2:
        auto(*rest)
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
