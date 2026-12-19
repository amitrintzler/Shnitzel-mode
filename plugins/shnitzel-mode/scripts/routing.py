#!/usr/bin/env python3
"""Claude Code SessionStart hook: give the session Shnitzel's short routing instruction (about 135 tokens).

Prints nothing when the instruction is already in ~/.claude/CLAUDE.md (a checkout install writes it there),
or when routing is turned off with SHNITZEL_ROUTING=off or ~/.agents/shnitzel/routing.off.
"""
import os
from pathlib import Path

BEGIN = '<!-- shnitzel-mode:begin -->'


def context(env=None, home=None):
    env = os.environ if env is None else env
    home = Path(home or Path.home())
    if str(env.get('SHNITZEL_ROUTING', '')).lower() in ('off', '0', 'false'):
        return ''
    state = Path(env.get('SHNITZEL_STATE') or home / '.agents/shnitzel')
    if (state / 'routing.off').exists():
        return ''
    try:
        if BEGIN in (home / '.claude/CLAUDE.md').read_text():
            return ''
    except OSError:
        pass
    try:
        return (Path(__file__).resolve().parents[1] / 'hooks/session-start-context.md').read_text().strip()
    except OSError:
        return ''


if __name__ == '__main__':
    text = context()
    if text:
        print(text)
