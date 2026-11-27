#!/usr/bin/env bash
# phase-watch.sh: print the status of a running or finished phase. It only
# reads files and makes no live call. Run it from the checkout root:
#   PHASE=MB1 SCRATCH=runs-local/set-1 scripts/runs/phase-watch.sh < /dev/null
# INTERVAL=<seconds> prints the status again every INTERVAL seconds, until the
# phase is done, stops, stalls or has no process.
# A resume appends to the same log, so only the lines from the last start line
# on count. A stall is 10 minutes with no new log line and no changed file in
# $SCRATCH/$PHASE or the batch results folder.
# Exit 0 for a running or done phase, 1 for a STOP line, a stall or a missing
# process, and 2 for a bad input. It never prints the reset identity line.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
usage() { echo "phase-watch.sh: $*" >&2; exit 2; }
: "${PHASE:?}" "${SCRATCH:?}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || usage "script folder"
# shellcheck source=benchmark-checks.sh
source "$HERE/benchmark-checks.sh" || usage "benchmark-checks.sh"
phase_table || usage "unknown phase $PHASE"
INTERVAL="${INTERVAL:-}"
[ -z "$INTERVAL" ] || [[ $INTERVAL =~ ^[123456789][0123456789]*$ ]] \
  || usage "INTERVAL is not a whole number of seconds above 0"
STALL_S=600
D="$SCRATCH/$PHASE"; LOG="$D/log.txt"; R="$SCRATCH/results/$BATCH"
TS='^[0123456789]{4}-[0123456789]{2}-[0123456789]{2}T[0123456789:]{8}Z'

ago() { echo "$(( $(date +%s) - $(stat -f %m "$1") ))"; }
mins() { echo "$(( $1 / 60 ))m$(( $1 % 60 ))s"; }
# The phase's own lines, without the timestamp. Raw tool output has none.
body() { sed -En "s/$TS $PHASE //p" "$LOG"; }
# The lines of the last script run, from its start line on.
last_run() { awk '/^start, phase /{buf=""} {buf=buf $0 "\n"} END{printf "%s", buf}'; }
shown() { case "$1" in "reset: "*) echo "reset: (identity line not shown)" ;; *) echo "$1" ;; esac; }
# Seconds since the newest file in the phase folder or the results folder
# changed. Grading and snapshots write files there while the log is quiet.
quiet() {
  local t
  t="$(find "$D" "$R" -type f -exec stat -f %m {} + 2> /dev/null | sort -n | tail -n 1)" || true
  echo "$(( $(date +%s) - ${t:-0} ))"
}

status() {
  local text last k blk age w wl state cap still
  echo "== $PHASE, batch $BATCH, at $(date -u +%FT%TZ)"
  if pgrep -f scripts/runs/benchmark-phase.sh > /dev/null 2>&1; then state=running; else state=none; fi
  if [ ! -s "$LOG" ]; then
    echo "phase log: none yet at $LOG"
    echo "benchmark-phase.sh process: $state"
    if [ "$state" = none ]; then
      echo "WARNING: no benchmark-phase.sh process and no phase log"
      RESULT=1; FINAL=yes
    else
      RESULT=0; FINAL=no
    fi
    return 0
  fi
  text="$(body | last_run)"
  last="$(tail -n 1 <<< "$text")"
  age="$(ago "$LOG")"
  echo "last log line, $(mins "$age") ago: $(shown "$last")"
  blk="$(grep -E '^block [0-9]+ of [0-9]+ starts$' <<< "$text" | tail -n 1)" || true
  k="$(cut -d' ' -f2 <<< "$blk")"
  if [ -n "$k" ]; then
    echo "block $k of $BLOCKS"
    w="$D/b$k-watch.log"
    if [ -s "$w" ]; then
      wl="$(tail -n 1 "$w" | cut -d' ' -f2-)"
      echo "last watcher line, $(mins "$(ago "$w")") ago: $wl"
    fi
  else
    echo "block: none started yet"
  fi
  if [ -s "$R/runs.jsonl" ]; then
    jq -rs --argjson p "$((PLANNED * BLOCKS))" '
      (group_by(.run_id) | map(last) | map(select(.infra_error == null)) | length) as $f
      | (map(select(.infra_error != null)) | length) as $i
      | (map(.cost_usd // 0) | add // 0) as $c
      | "runs finished \($f) of \($p) planned, infra attempts \($i), run cost $\($c * 10000 | round / 10000)"' \
      "$R/runs.jsonl" 2> /dev/null < /dev/null || echo "runs file busy, a line is being written"
  else
    echo "runs finished 0 of $((PLANNED * BLOCKS)) planned"
  fi
  cap="$(grep -E '^block [0-9]+ spend so far ' <<< "$text" | tail -n 1)" || true
  [ -z "$cap" ] || echo "$cap"
  echo "benchmark-phase.sh process: $state"
  still="$(quiet)"
  STOPLINE="$(grep -E '^STOP ' <<< "$text" | tail -n 1)" || true
  if [ -n "$STOPLINE" ]; then
    echo "STOP line: $STOPLINE"
    RESULT=1; FINAL=yes
  elif [ "$last" = done ]; then
    echo "phase done. Run scripts/runs/phase-check.sh next."
    RESULT=0; FINAL=yes
  elif [ "$state" = none ]; then
    echo "WARNING: no benchmark-phase.sh process, and the log has no done or STOP line"
    RESULT=1; FINAL=yes
  elif [ "$still" -ge "$STALL_S" ]; then
    echo "STALL: no new log line or file for $(mins "$still"). Check with ps -o pid,etime,stat,command and tell the user before stopping anything."
    RESULT=1; FINAL=yes
  else
    RESULT=0; FINAL=no
  fi
}

RESULT=0; FINAL=no
status
while [ -n "$INTERVAL" ] && [ "$FINAL" = no ]; do
  sleep "$INTERVAL"
  status
done
exit "$RESULT"
