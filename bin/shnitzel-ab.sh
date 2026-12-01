#!/usr/bin/env bash
# shnitzel-ab.sh: same tasks with Shnitzel off, then on, in headless Claude Code. Prints tokens and cost per arm.
#
#   bin/shnitzel-ab.sh . [runs]     (runs per task per arm, default 3)
#   POTETO=1 bin/shnitzel-ab.sh .   adds a third arm: Shnitzel installed, but the prompt asks for poteto-mode (full pstack).
#
# Off = ./install.sh --uninstall --apply claude (your original CLAUDE.md block, model sheet and settings come back).
# On  = ./install.sh --apply claude. The script always reinstalls Shnitzel at the end, even on Ctrl-C.
# Uses your normal Claude Code login, so the runs count against your plan or API key. Set MODEL=... to pin a model.
set -euo pipefail
MODE="$(cd "${1:?path to modes/shnitzel-mode}" && pwd)"; RUNS="${2:-3}"
command -v claude >/dev/null && command -v jq >/dev/null && command -v git >/dev/null || { echo "needs claude, jq, git" >&2; exit 1; }
OUT="$(mktemp -d "${TMPDIR:-/tmp}/shnitzel-ab.XXXXXX")"; REPO="$OUT/fixture"; RESULTS="$OUT/results.jsonl"
trap '"$MODE/install.sh" --apply claude >/dev/null && echo "Shnitzel reinstalled."' EXIT

mkdir -p "$REPO" && cd "$REPO" && git init -q
cat > app.js <<'JS'
export function total(items) {
  return items.reduce((sum, item) => sum + item.price * item.qty, 0);
}
export const saveButton = { label: 'Sve', disabled: false };
JS
git add . && git -c user.name=ab -c user.email=ab commit -qm fixture

FOCUSED="In app.js the save button label is misspelled as 'Sve'. Change it to 'Save'. Approach already chosen: edit that one string, nothing else, no commit."
DIRECT="Without editing anything: what does total() in app.js return? One sentence."

run() {  # arm task prompt i
  git -C "$REPO" checkout -q -- . && git -C "$REPO" clean -qfd
  local json; json="$(cd "$REPO" && claude -p "$3" --output-format json --permission-mode acceptEdits ${MODEL:+--model "$MODEL"} || true)"
  local ok=false
  if [ "$2" = focused ]; then grep -q "label: 'Save'" "$REPO/app.js" && [ "$(git -C "$REPO" diff --stat | wc -l)" -le 2 ] && ok=true; else ok=true; fi
  echo "$json" | jq -c --arg arm "$1" --arg task "$2" --argjson i "$4" --argjson ok "$ok" \
    '{arm:$arm, task:$task, run:$i, ok:$ok, turns:.num_turns, usd:(.total_cost_usd // null),
      input:(.usage.input_tokens // 0), cache_read:(.usage.cache_read_input_tokens // 0),
      cache_write:(.usage.cache_creation_input_tokens // 0), output:(.usage.output_tokens // 0)}
     | .total = (.input + .cache_read + .cache_write + .output)' >> "$RESULTS" \
    || echo "{\"arm\":\"$1\",\"task\":\"$2\",\"run\":$4,\"ok\":false,\"error\":true}" >> "$RESULTS"
  echo "  $1 $2 run $4 done"
}

ARMS="off on"; [ "${POTETO:-0}" = 1 ] && ARMS="off on poteto"
for arm in $ARMS; do
  if [ "$arm" = off ]; then "$MODE/install.sh" --uninstall --apply claude >/dev/null; else "$MODE/install.sh" --apply claude >/dev/null; fi
  pre=""; [ "$arm" = poteto ] && pre="Use the poteto-mode skill for this. "
  echo "Arm: $arm"
  for i in $(seq 1 "$RUNS"); do run "$arm" focused "$pre$FOCUSED" "$i"; run "$arm" direct "$pre$DIRECT" "$i"; done
done

echo; echo "Median per task and arm. Total tokens include cache reads. USD is Claude Code's own estimate. Change is against 'off'."
jq -s -r '
  def median: sort | if length == 0 then null elif length % 2 == 1 then .[length/2|floor] else (.[length/2-1] + .[length/2]) / 2 end;
  group_by(.task)[] as $t
  | ($t | map(select(.arm=="off" and .error != true)) | map(.total) | median) as $base
  | ($t | map(.arm) | unique | sort_by({off:0,on:1,poteto:2}[.]))[] as $arm
  | ($t | map(select(.arm==$arm and .error != true))) as $r
  | ($r | map(.total) | median) as $m
  | "\($t[0].task)\t\($arm)\t\($m) tok\t$\($r | map(.usd // 0) | median)\tok \($r | map(select(.ok)) | length)/\($t | map(select(.arm==$arm)) | length)\t\(if $arm == "off" or ($base // 0) == 0 or $m == null then "" else ((($m-$base)/$base*1000|round)/10|tostring) + "%" end)"
' "$RESULTS" | awk -F'\t' '{printf "%-8s %-7s %-12s %-9s %-8s %s\n", $1, $2, $3, $4, $5, $6}'
echo; echo "Raw rows: $RESULTS"
