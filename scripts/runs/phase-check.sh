#!/usr/bin/env bash
# phase-check.sh: check a finished phase against the runbook's "Check when it
# ends" list, and print the values the run log needs. It only reads files and
# makes no live call. Run it from the checkout root:
#   PHASE=MB1 SCRATCH=runs-local/set-1 scripts/runs/phase-check.sh < /dev/null
# It prints PASS or FAIL for each item, the values, and a verdict last. Exit 0
# when every item passes, 1 when one fails, and 2 for a bad input. It never
# prints the reset identity line, a key value or a question text.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
usage() { echo "phase-check.sh: $*" >&2; exit 2; }
: "${PHASE:?}" "${SCRATCH:?}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || usage "script folder"
# shellcheck source=benchmark-checks.sh
source "$HERE/benchmark-checks.sh" || usage "benchmark-checks.sh"
phase_table || usage "unknown phase $PHASE"
D="$SCRATCH/$PHASE"; LOG="$D/log.txt"; R="$SCRATCH/results/$BATCH"
[ -s "$LOG" ] || usage "no phase log at $LOG"
TS='^[0123456789]{4}-[0123456789]{2}-[0123456789]{2}T[0123456789:]{8}Z'
# The phase's own lines, without the timestamp. Raw tool output has none.
ALL="$(sed -En "s/$TS $PHASE //p" "$LOG")"
# A resume starts a new script run. Lines before the last start line belong
# to earlier runs, and only STOP lines after it fail the check.
LAST_START="$(grep -nE '^start, phase ' <<< "$ALL" | tail -n 1 | cut -d: -f1)" || LAST_START=1
STARTS="$(grep -cE '^start, phase ' <<< "$ALL")" || STARTS=0
FAILS=0
pass() { echo "PASS $*"; }
fail() { echo "FAIL $*"; FAILS=$((FAILS + 1)); }
# has <label> <ERE>: the log holds a line matching the whole ERE.
has() { if grep -qE "^$2\$" <<< "$ALL"; then pass "$1"; else fail "$1"; fi; }
# count <ERE>: how many log lines match the whole ERE.
count() { grep -cE "^$1\$" <<< "$ALL" || true; }
# last <ERE>: the last log line matching the whole ERE.
last() { grep -E "^$1\$" <<< "$ALL" | tail -n 1 || true; }
H40='[0123456789abcdef]{40}'; H64='[0123456789abcdef]{64}'; N='[0123456789]+'
NUM='[0123456789.e+-]+'

echo "== check for $PHASE, batch $BATCH, $BLOCKS blocks of $PLANNED runs"
CON="$SCRATCH/$PHASE.console"
if [ -s "$CON" ] && [ "$(tail -n 1 "$CON")" = "exit 0" ]; then pass "console $CON ends in exit 0"
else fail "console $CON ends in exit 0"; fi
LATE="$(tail -n "+$LAST_START" <<< "$ALL" | grep -E '^STOP ' || true)"
if [ -z "$LATE" ]; then pass "no STOP line in the last script run"; else fail "STOP line: $LATE"; fi
EARLY=0
[ "$LAST_START" -le 1 ] || EARLY="$(head -n "$((LAST_START - 1))" <<< "$ALL" | grep -cE '^STOP ' || true)"
[ "$EARLY" -eq 0 ] || echo "NOTE $EARLY STOP lines in earlier script runs, before a resume"

# Start, once per script run. run_text <i> prints script run i, from its start
# line to the line before the next one. A run that reached a block start needs
# the three start lines. A run that stopped before any block only gets a NOTE.
run_text() { awk -v i="$1" '/^start, phase /{n++} n == i' <<< "$ALL"; }
CLEAN_START="HEAD is $H40, $N docs-only commits after RUN_SHA, and the tree is clean, script start"
[ "$STARTS" -ge 1 ] || fail "the log has a start line"
for ((i = 1; i <= STARTS; i++)); do
  RT="$(run_text "$i")"
  if ! grep -qE "^block $N of $BLOCKS starts\$" <<< "$RT"; then
    echo "NOTE script run $i stopped before a block start, so its start lines are not checked"
    continue
  fi
  for item in "clean at script start|$CLEAN_START" \
    "live Genie content matches|live Genie content matches the linked compile" \
    "gateway-check ok|gateway-check ok"; do
    if grep -qE "^${item#*|}\$" <<< "$RT"; then pass "script run $i: ${item%%|*}"
    else fail "script run $i: ${item%%|*}"; fi
  done
done
if [ "$BLOCKS" -gt 1 ]; then
  n="$(count "freeze input hashes written, freeze file sha256 $H64")"
  FSHA="$(last "freeze input hashes written, freeze file sha256 $H64" | awk '{print $NF}')"
  FIN_SHA="$(shasum -a 256 "$SCRATCH/freeze/$BATCH.inputs.sha256" < /dev/null 2> /dev/null | cut -d' ' -f1)" || FIN_SHA=""
  if [ "$n" -eq 1 ] && [ "$FSHA" = "$FIN_SHA" ]; then pass "freeze file written once, sha256 matches the log"
  else fail "freeze file written once, sha256 matches the log"; fi
fi
if [ "$RESET" = yes ]; then
  n="$(grep -c '^reset: ' <<< "$ALL" || true)"
  if [ "$n" -eq 1 ]; then pass "one reset line in block 1, content not shown"
  else fail "one reset line in block 1, found $n, content not shown"; fi
fi
has "neo check ok, block 1" "neo check ok, block 1"

# Every block.
HASHES=()
for ((K = 1; K <= BLOCKS; K++)); do
  echo "-- block $K"
  has "block $K starts" "block $K of $BLOCKS starts"
  AL="$(last "block $K arm N hash sha256:$H64, reference sha256:$H64, equals B1S reference: (yes|no)")"
  if [ -n "$AL" ]; then
    h="$(cut -d' ' -f6 <<< "$AL" | tr -d ,)"
    HASHES+=("$h")
    pass "block $K arm N hash $h"
  else
    fail "block $K arm N hash line"
  fi
  if [ "$K" -gt 1 ]; then
    has "block $K clean" "HEAD is $H40, $N docs-only commits after RUN_SHA, and the tree is clean, block $K start"
    # A resume checks the inputs once before its first block, so that block
    # logs "resume at block K" in place of "block K start".
    has "block $K inputs match block 1 at start or resume" \
      "inputs match block 1, (block $K start|resume at block $K), freeze file sha256 $H64"
  fi
  if [ "$BLOCKS" -gt 1 ]; then
    has "block $K inputs match block 1 before grade" "inputs match block 1, block $K before grade, freeze file sha256 $H64"
    has "block $K inputs match block 1 before scores" "inputs match block 1, block $K before scores, freeze file sha256 $H64"
  fi
  has "block $K run exit 0" "block $K run exit 0"
  has "block $K after hash matches" "block $K after hash matches"
  IL="$(last "block $K infra attempts $N of $PLANNED runs")"
  INF="$(cut -d' ' -f5 <<< "$IL")"
  if [ -n "$IL" ] && [ $((INF * 10)) -le "$PLANNED" ]; then pass "block $K infra attempts $INF of $PLANNED, at most 10%"
  else fail "block $K infra attempts at most 10% of $PLANNED"; fi
  has "block $K finished $PLANNED runs" "block $K finished $PLANNED runs"
  has "block $K graded, none left" "block $K graded $N runs, none left"
  has "block $K hashes match" "block $K hashes match"
  if [ "$PHASE" = MB1 ] || [ "$PHASE" = B1 ]; then
    has "block $K holdout audit ok" "block $K holdout audit ok, output in b$K-holdout_audit.txt"
  fi
  if [ "$PHASE" = B1 ]; then
    # The phase logs a "no" and goes on, so a "no" is a NOTE for the user.
    MBL="$(last "block $K arm N hash equals MB1 reference: (yes|no)")"
    case "$MBL" in
      *": yes") pass "block $K arm N hash equals MB1 reference" ;;
      *": no") echo "NOTE block $K arm N hash differs from the MB1 reference, report it to the user" ;;
      *) fail "block $K arm N hash equals MB1 reference line" ;;
    esac
  fi
  has "block $K go rules pass" "block $K go rules pass"
done
if [ "${#HASHES[@]}" -eq "$BLOCKS" ] && [ "$(printf '%s\n' "${HASHES[@]}" | sort -u | wc -l | tr -d ' ')" -eq 1 ]; then
  pass "every block has the same arm N hash"
else
  fail "every block has the same arm N hash"
fi

# End.
echo "-- end"
has "report" "report"
if [ "$PHASE" = MB1 ] || [ "$PHASE" = B1 ]; then
  has "final holdout audit ok" "final holdout audit ok, output in final-holdout_audit.txt"
fi
if [ "$(tail -n 1 <<< "$ALL")" = done ]; then pass "log ends in done"; else fail "log ends in done"; fi
check_file() { if [ -s "$1" ]; then pass "$2"; else fail "$2"; fi; }
check_file "$R/report.md" "report at $R/report.md"
check_file "$R/scores.csv" "scores at $R/scores.csv"

# Values for docs/runs/run-log.md. Every value is a hash, a count or a cost.
echo "== values for the run log"
echo "commit: $(cat "$D/commit.txt" 2> /dev/null || echo none)"
CL="$(last "$CLEAN_START")"
echo "docs-only commits after RUN_SHA: $(cut -d' ' -f4 <<< "$CL" | tr -d ,)"
# commit.txt holds only the last script run's HEAD, so list each run's.
for ((i = 1; i <= STARTS; i++)); do
  CL="$(run_text "$i" | grep -E "^$CLEAN_START\$" | tail -n 1 || true)"
  [ -z "$CL" ] || echo "script run $i: HEAD $(cut -d' ' -f3 <<< "$CL" | tr -d ,), $(cut -d' ' -f4 <<< "$CL") docs-only commits"
done
[ -z "${FSHA:-}" ] || echo "freeze file sha256: $FSHA"
sed 's/^/cap.txt: /' "$D/cap.txt" 2> /dev/null || echo "cap.txt: none"
for ((K = 1; K <= BLOCKS; K++)); do
  l="$(last "block $K arm N hash sha256:$H64, reference sha256:$H64, equals B1S reference: (yes|no)")"
  [ -z "$l" ] || echo "block $K: ${l#"block $K "}"
  for re in "block $K spend so far $NUM, watcher cap $NUM" "block $K infra attempts $N of $PLANNED runs" \
    "block $K graded $N runs, none left" "block $K spend $NUM, context_too_long runs $N" \
    "block $K arm N hash equals MB1 reference: (yes|no)"; do
    l="$(last "$re")"; [ -z "$l" ] || echo "block $K: ${l#"block $K "}"
  done
  w="$D/b$K-watch.log"
  [ ! -s "$w" ] || echo "block $K watcher: $(tail -n 1 "$w" | cut -d' ' -f3-)"
  a="$D/b$K-holdout_audit.txt"
  [ ! -s "$a" ] || echo "block $K holdout audit: $(tail -n 1 "$a")"
done
a="$D/final-holdout_audit.txt"
[ ! -s "$a" ] || echo "final holdout audit: $(tail -n 1 "$a")"
if [ "$FAILS" -eq 0 ]; then echo "ALL PASS: every item passes"; exit 0; fi
echo "CHECK FAILED: $FAILS items fail"
exit 1
