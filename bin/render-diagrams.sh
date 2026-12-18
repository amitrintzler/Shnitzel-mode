#!/usr/bin/env bash
# Render every docs/diagrams/*.mmd to a PNG next to it, so the diagrams show
# in viewers that do not draw Mermaid (the GitHub mobile apps, plain markdown
# previews). The Mermaid source stays in the doc, folded under the image;
# tests/test_contracts.py fails if a doc's source and its .mmd file differ.
# Needs Node; mermaid-cli is fetched by npx on first use.
set -euo pipefail
cd "$(dirname "$0")/../docs/diagrams"
cfg=$(mktemp); trap 'rm -f "$cfg"' EXIT
echo '{"args":["--no-sandbox"]}' > "$cfg"
for src in *.mmd; do
  npx -y @mermaid-js/mermaid-cli@12 -p "$cfg" -i "$src" -o "${src%.mmd}.png" -b white -s 2 -t default
done
