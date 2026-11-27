#!/usr/bin/env bash
# Runs the new-agent test with non-interactive Claude Code. Costs API/plan usage.
#   run-claude.sh <run-dir> [model] [effort]
set -euo pipefail
here=$(dirname "$(readlink -f "$0")")
[ $# -ge 1 ] || { echo "usage: $0 <run-dir> [model] [effort]" >&2; exit 2; }
mkdir -p "$1"; run=$(readlink -f "$1")
model=${2:-claude-sonnet-5-5}; effort=${3:-low}
python3 "$here/newagent.py" setup "$run" >/dev/null
prompt() { python3 -c "import sys;sys.path.insert(0,'$here');import newagent;print(newagent.PROMPTS[$1-1])"; }
session=""
for n in 1 2 3; do
  python3 "$here/newagent.py" turn "$run" "$n"
  resume=(); [ -n "$session" ] && resume=(--resume "$session")
  # no user settings, no MCP servers; anything not allowed is denied, not asked
  (cd "$run/work" && PATH="$run/bin:$PATH" timeout 300 claude -p ${resume[@]+"${resume[@]}"} \
    --model "$model" --effort "$effort" --setting-sources "" --strict-mcp-config \
    --tools "Bash,Read,Write" --permission-mode dontAsk \
    --allowedTools "Bash(barnraise:*)" "Read(/$run/state/jobs/**)" "Edit(/$run/work/**)" \
    --max-budget-usd 1 --output-format stream-json --verbose "$(prompt $n)" \
    < /dev/null > "$run/turn$n.jsonl" 2> "$run/turn$n.err")
  [ -n "$session" ] || session=$(python3 -c "import json;print(next(json.loads(l)['session_id'] for l in open('$run/turn1.jsonl') if '\"session_id\"' in l))")
  python3 -c "
import json
for l in open('$run/turn$n.jsonl'):
    d=json.loads(l)
    if d.get('type')=='result': open('$run/answer$n.txt','w').write(d.get('result',''))"
done
echo "answers: $run/answer{1,2,3}.txt  (read them: see README.md)"
python3 "$here/newagent.py" score "$run"
