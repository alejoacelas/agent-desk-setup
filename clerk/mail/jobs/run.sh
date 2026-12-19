#!/usr/bin/env bash
# Run one mail job with Claude Code: run.sh sort | errands
# Sort may use only Gmail and write only in the data folder, because it reads every email, and only
# the files it produces, never errands/ (a planted errand runs with full access).
# Errands and due watches (watches.py) have full access, like Alejo's own sessions. Each run's JSON reply
# goes to logs/.
set -euo pipefail
job="$1"; shift
here="$(cd "$(dirname "$0")/.." && pwd)"
data="$HOME/.local/share/gmail-review"
mkdir -p "$data/logs" "$data/errands" "$data/watches"

prompt="$(cat "$here/jobs/$job.md")"
# Gmail through tools/gmail-sort, which can search, read, label, archive and trash but never send.
gmail="$(cd "$here/.." && pwd)/tools/gmail-sort"
access=(--permission-mode dontAsk --allowedTools "Bash(~/work/clerk/tools/gmail-sort:*) Bash($gmail:*) Read Glob Grep Bash(date:*) Bash(TZ=Europe/London date:*) Edit(/$data/state.json) Edit(/$data/snoozed.json) Edit(/$data/20*.json)")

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
  # Due watches: open, and their interval has passed since the last log.md entry. Ended ones get `done`.
  mapfile -t watches < <(python3 "$here/jobs/watches.py" due "$data"/watches/*/ || true)
  [ -n "${watches[0]:-}" ] || watches=()
  [ ${#open[@]} -gt 0 ] || [ ${#watches[@]} -gt 0 ] || { echo "no open errands or due watches"; exit 0; }
  # Alejo's replies go into task.md, so the run gets them in its prompt as his instructions.
  [ ${#open[@]} -eq 0 ] || python3 "$here/jobs/alejo_replies.py" "${open[@]}" || true
  for dir in "${open[@]}"; do prompt="$prompt

# Errand $(basename "$dir")

Folder: $dir

$(cat "$dir/task.md")"; done
  for dir in "${watches[@]}"; do prompt="$prompt

# Watch $(basename "$dir")

Folder: $dir

$(cat "$dir/task.md")"; done
  started="$(date +%s)"
  access=(--chrome --dangerously-skip-permissions)
fi

if [ "$job" = sort ]; then
  # The timer fires every 15 minutes. Skip the run (about $1.25) unless mail reached the inbox since
  # last_sorted, an inbox thread has no label yet (mail an earlier run missed), or the last sort is nearly 2 hours old: maintenance (calls, travel, snoozes) still
  # needs a regular pass. If the check itself fails, sort anyway.
  last="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["last_sorted"])' "$data/state.json" 2>/dev/null || echo 0)"
  prev="$(ls -t "$data"/logs/*-sort.json 2>/dev/null | head -1 || true)"
  if [ -n "$prev" ] && [ $(( $(date +%s) - $(stat -c %Y "$prev") )) -lt 7000 ] \
     && found="$(timeout 120 "$HOME/.local/bin/gog" -a you@example.com gmail search "in:inbox {after:$last has:nouserlabels}" --max 1 --json 2>/dev/null)" \
     && [ "$(python3 -c 'import json,sys; print(len(json.load(sys.stdin).get("threads") or []))' <<<"$found" 2>/dev/null)" = 0 ]; then
    echo "no new inbox mail since the last sort"; exit 0
  fi
fi

log="$data/logs/$(date -u +%Y%m%dT%H%M%SZ)-$job.json"
# One sort or errands run at a time.
exec 9>"$data/.lock-$job"; flock -w 1800 9

cd "$here"
# The launcher picks the Claude account (projects/2026-11-22-claude-rotate): the preferred one, or primary
# for a Chrome run. A run refused for a usage limit runs once more; the refusal steers the launcher away
# from that account. Its notes go to the .err file so the JSON log stays parseable.
for attempt in 1 2; do
  env -u OP_SERVICE_ACCOUNT_TOKEN "$HOME/.local/share/claude-rotate/bin/claude" -p --model claude-opus-5-5 \
    --output-format json "${access[@]}" <<<"$prompt" >"$log" 2>>"${log%.json}.err" || true
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if d.get("api_error") == "usage_limit_reached" or d.get("api_error_status") == 429 else 1)' "$log" 2>/dev/null || break
  if [ $attempt = 1 ]; then mv "$log" "${log%.json}-limit.json"; echo "usage limit; retrying" >>"${log%.json}.err"; fi
done
[ -s "${log%.json}.err" ] || rm -f "${log%.json}.err"
if [ "$job" = errands ]; then
  # A due watch the run didn't log gets an ERROR entry, so the docket raises it.
  [ ${#watches[@]} -eq 0 ] || python3 "$here/jobs/watches.py" unlogged "$started" "${watches[@]}" || true
  "$here/../bin/commit-frictions" errands || true
fi
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(("ERROR " if d.get("is_error") else "") + d.get("result","")[-800:])' "$log" 2>/dev/null || tail -c 500 "$log" "${log%.json}.err" 2>/dev/null
