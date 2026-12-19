#!/usr/bin/env python3
"""Take a new upstream pstack release into config/upstream-lock.json, for the daily upstream workflow.

  bin/upstream-sync.py check   print JSON: whether a new port release or original pstack version is out
  bin/upstream-sync.py apply [--force]  build and validate the newest engine in a throwaway state dir, record the
                               lock and update the README engine line; prints the same JSON

A new port tag or a new original pstack version counts as an update. New commits to original pstack
that keep its version are left for the next release, so the workflow proposes one PR per real release.
Exit codes: 0 with "update": true or false; nonzero when a lookup or the build fails.
"""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
import upstream  # noqa: E402

LOCK = ROOT / 'config/upstream-lock.json'
README = ROOT / 'README.md'
ENGINE_LINE = re.compile(r'engine pinned to pstack-claude v[\w.\-]+ on original pstack [\w.\-]+')


def original_version(sha):
    data = upstream.api(upstream.ORIGINAL, f'contents/pstack/plugin.json?ref={sha}')
    return json.loads(base64.b64decode(data['content']))['version']


def status():
    lock = json.loads(LOCK.read_text())
    latest = upstream.resolve()
    version = original_version(latest['original']['sha'])
    return {
        'update': latest['port']['tag'] != lock['port']['tag'] or version != lock['original_version'],
        'locked': {'port': lock['port']['tag'], 'original_version': lock['original_version']},
        'latest': {'port': latest['port']['tag'], 'port_sha': latest['port']['sha'],
                   'original_version': version, 'original_sha': latest['original']['sha']},
    }


MARKETPLACE = ROOT / '.claude-plugin/marketplace.json'


def pin_marketplace(lock):
    """Point the pstack plugin that the Claude Code marketplace installs with Shnitzel at the locked port release."""
    data = json.loads(MARKETPLACE.read_text())
    for plugin in data['plugins']:
        if plugin['name'] == 'pstack':
            plugin['source']['ref'] = lock['port']['tag']
            plugin['source']['sha'] = lock['port']['sha']
    MARKETPLACE.write_text(json.dumps(data, indent=2) + '\n')


def apply(force=False):
    found = status()
    if not (found['update'] or force):
        return found
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run([sys.executable, str(ROOT / 'lib/upstream.py'), '--apply',
                        '--state-dir', f'{temp}/engines', '--cache-dir', f'{temp}/cache'],
                       check=True, stdout=subprocess.DEVNULL)
    lock = json.loads(LOCK.read_text())
    pin_marketplace(lock)
    found['recorded'] = {'port': lock['port']['tag'], 'original_version': lock['original_version']}
    README.write_text(ENGINE_LINE.sub(
        f"engine pinned to pstack-claude {lock['port']['tag']} on original pstack {lock['original_version']}",
        README.read_text(), count=1))
    return found


def main(argv):
    if argv[1:] == ['check']:
        print(json.dumps(status()))
    elif argv[1:2] == ['apply'] and argv[2:] in ([], ['--force']):
        print(json.dumps(apply(force=argv[2:] == ['--force'])))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    try:
        main(sys.argv)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit(f'upstream-sync: {error}')
