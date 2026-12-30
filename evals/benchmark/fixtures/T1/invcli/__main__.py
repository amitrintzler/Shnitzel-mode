"""invcli: a tiny inventory command line tool."""
import json
import sys
from pathlib import Path

DEFAULT = 'inventory.json'


def load(path):
    return json.loads(Path(path).read_text())


def report(path=DEFAULT):
    if not Path(path).exists():
        print(f'error: inventory file not found: {path}', file=sys.stderr)
        return 2
    items = load(path)
    for item in items:
        print(f"{item['sku']:<10} {item['qty']:>5}")
    print(f'{len(items)} items')
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] != 'report':
        print('usage: python -m invcli report [FILE]', file=sys.stderr)
        return 64
    return report(*argv[1:2])


if __name__ == '__main__':
    sys.exit(main())
