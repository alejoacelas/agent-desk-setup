#!/usr/bin/env bash
# Run one mail job with Claude Code: run.sh sort | digest | errands | backfill <window name> <gmail query>
# Sort, digest and backfill may use only Gmail and write only in the data folder, because they read
# every email, and only the files they produce, never errands/ (a planted errand runs with full access).
# Errands have full access, like Alejo's own sessions. Each run's JSON reply goes to logs/.
set -euo pipefail
job="$1"; shift
here="$(cd "$(dirname "$0")/.." && pwd)"
data="$HOME/.local/share/gmail-review"
mkdir -p "$data/logs" "$data/backfill" "$data/errands"

prompt="$(cat "$here/jobs/$job.md")"
access=(--permission-mode dontAsk --allowedTools "mcp__claude_ai_Gmail ToolSearch Read Glob Grep Bash(python3 -m json.tool $data/digest.json) Bash(date:*) Bash(TZ=Europe/London date:*) Edit(/$data/state.json) Edit(/$data/digest.json) Edit(/$data/20*.json) Edit(/$data/backfill/*.json)")
if [ "$job" = backfill ]; then prompt="$prompt

Window name: $1
Window query: $2"; fi

if [ "$job" = errands ]; then
  # Open errands: a folder with task.md and no done file, past the time in wait if there is one.
  open=()
  for dir in "$data"/errands/*/; do
    [ -f "$dir/task.md" ] && [ ! -e "$dir/done" ] || continue
    if [ -f "$dir/wait" ]; then
      until="$(TZ=Europe/London date -d "$(head -1 "$dir/wait")" +%s 2>/dev/null || echo 0)"
      [ "$(date +%s)" -ge "$until" ] || continue
      rm -f "$dir/wait"
    fi
    touch "$dir/log.md"
    open+=("$dir")
  done
  [ ${#open[@]} -gt 0 ] || { echo "no open errands"; exit 0; }
  # Alejo's replies go into task.md, so the run gets them in its prompt as his instructions.
  python3 "$here/jobs/alejo_replies.py" "${open[@]}" || true
  for dir in "${open[@]}"; do prompt="$prompt

# Errand $(basename "$dir")

Folder: $dir

$(cat "$dir/task.md")"; done
  access=(--chrome --dangerously-skip-permissions)
fi

log="$data/logs/$(date -u +%Y%m%dT%H%M%SZ)-$job${1:+-$1}.json"
# One sort, digest or errands run at a time; backfill windows run alongside each other.
lock="$data/.lock-$job"; [ "$job" = backfill ] && lock="$data/.lock-backfill-$1"
exec 9>"$lock"; flock -w 1800 9

cd "$here"
env -u OP_SERVICE_ACCOUNT_TOKEN "$HOME/.local/bin/claude" -p --model claude-opus-5-5 --output-format json "${access[@]}" \
  <<<"$prompt" >"$log" 2>&1 || true
[ "$job" = errands ] && { "$here/../bin/commit-frictions" errands || true; }
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(("ERROR " if d.get("is_error") else "") + d.get("result","")[-800:])' "$log" 2>/dev/null || tail -c 500 "$log"
