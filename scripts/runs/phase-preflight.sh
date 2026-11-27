#!/usr/bin/env bash
# phase-preflight.sh: check a fresh start of a phase before the operator runs
# benchmark-phase.sh. It only reads files and git, and makes no live call. Run
# it from the checkout root with the same settings as the phase:
#   PHASE=MB1 SCRATCH=runs-local/set-1 RUN_SHA=<40 hex> MAIN_DATA=<abs data/> \
#   MAIN_ENV=<main .env> DEPLOY_PLAN_SHA=<64 hex> AURA1_DB_ID=<id> \
#   DBX_PROFILE=<profile> GATEWAY_CHECK_USD=<usd> \
#   scripts/runs/phase-preflight.sh < /dev/null
# Set CAP_USD only when the phase run sets it. CERT and WATCHER stay unset.
# It prints PASS or FAIL for each item and a verdict last. Exit 0 when every
# item passes, 1 when one fails, and 2 for a bad input. It never prints
# AURA1_DB_ID or a file's content.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
usage() { echo "phase-preflight.sh: $*" >&2; exit 2; }
: "${PHASE:?}" "${SCRATCH:?}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || usage "script folder"
# shellcheck source=benchmark-checks.sh
source "$HERE/benchmark-checks.sh" || usage "benchmark-checks.sh"
phase_table || usage "unknown phase $PHASE"
[ -z "${START_BLOCK+x}" ] || usage "preflight checks a fresh start only, unset START_BLOCK"
D="$SCRATCH/$PHASE"; R="$SCRATCH/results/$BATCH"
FAILS=0
pass() { echo "PASS $*"; }
fail() { echo "FAIL $*"; FAILS=$((FAILS + 1)); }
check() { local what="$1"; shift; if "$@" > /dev/null 2>&1 < /dev/null; then pass "$what"; else fail "$what"; fi; }
g() { git --no-pager "$@" < /dev/null; }

echo "== preflight for $PHASE, batch $BATCH, $BLOCKS blocks of $PLANNED runs, cap \$$CAP per block"
check "run from the checkout root" test "$HERE" = "$(pwd -P)/scripts/runs"
TAGC="$(g rev-parse --verify -q "refs/tags/$START_TAG^{commit}" 2> /dev/null)" || TAGC=""
if [ -z "$TAGC" ]; then
  fail "tag $START_TAG exists"
elif [ "${RUN_SHA:-}" = "$TAGC" ]; then
  pass "RUN_SHA is the commit of tag $START_TAG"
else
  fail "RUN_SHA is the commit of tag $START_TAG"
fi
if [ -n "$TAGC" ] && g merge-base --is-ancestor "$TAGC" HEAD > /dev/null 2>&1 \
  && [ -z "$(g diff --name-only "$TAGC" HEAD -- . ':(exclude,top)docs')" ]; then
  pass "HEAD is RUN_SHA or docs-only after it, $(g rev-list --count "$TAGC..HEAD") docs-only commits"
else
  fail "HEAD is RUN_SHA or docs-only after it"
fi
ST="$(g status --porcelain --untracked-files=all -- . ':(exclude,top)docs' \
  ':(exclude,top).claude/settings.json')" || ST=failed
if [ -z "$ST" ]; then pass "tree is clean outside docs/ and .claude/settings.json"
else fail "tree is clean outside docs/ and .claude/settings.json, git status --short lists the files"; fi
if [ ! -L data ] && [ -d data ] && [ "$(pwd -P)/data" = "${MAIN_DATA:-}" ]; then
  pass "data is a real folder and equals MAIN_DATA"
else
  fail "data is a real folder and equals MAIN_DATA"
fi
PLAN=data/semantic/databricks/deploy_plan.json
if [ -f "$PLAN" ] && [ "$(shasum -a 256 "$PLAN" < /dev/null | cut -d' ' -f1)" = "${DEPLOY_PLAN_SHA:-}" ]; then
  pass "linked deploy plan sha256 is DEPLOY_PLAN_SHA"
else
  fail "linked deploy plan sha256 is DEPLOY_PLAN_SHA"
fi
DSNAP="$(jq -er .layer_snapshot semantic/databricks/snapshot.json < /dev/null 2> /dev/null)" || DSNAP=x
LSNAP="$(jq -er .layer_snapshot data/semantic/databricks/snapshot.json < /dev/null 2> /dev/null)" || LSNAP=y
if [ "$DSNAP" = "$LSNAP" ]; then pass "linked snapshot is arm D hash $DSNAP"
else fail "linked snapshot is the committed arm D hash"; fi
check "MAIN_ENV is a file" test -f "${MAIN_ENV:-/nonexistent}"
check "DBX_PROFILE is set" test -n "${DBX_PROFILE:-}"
if [[ ${GATEWAY_CHECK_USD:-} =~ $USD_RE ]]; then pass "GATEWAY_CHECK_USD is a dollar amount"
else fail "GATEWAY_CHECK_USD is a dollar amount"; fi
# The same CAP_USD rule as benchmark-phase.sh. Unset or empty keeps the cap.
if [ -z "${CAP_USD:-}" ]; then
  pass "CAP_USD is unset, the phase cap \$$CAP per block applies"
elif [[ $CAP_USD =~ ^[0123456789]+(\.[0123456789]{1,2})?$ ]] \
  && awk -v c="$CAP_USD" 'BEGIN { exit !(c > 0) }' < /dev/null; then
  pass "CAP_USD \$$CAP_USD per block is a positive dollar amount with at most 2 decimal places"
else
  fail "CAP_USD is a positive dollar amount with at most 2 decimal places"
fi
check "CERT is unset" test -z "${CERT+x}"
check "WATCHER is unset" test -z "${WATCHER+x}"
MISS=()
for f in "$KEY" "$HKEY" "$QS" "$HQS"; do [ -f "$f" ] || MISS+=("$f"); done
if [ "${#MISS[@]}" -eq 0 ]; then pass "the key and question files exist"
else fail "the key and question files exist, missing: ${MISS[*]}"; fi
if [ "$RESET" = yes ]; then check "AURA1_DB_ID is set for the reset" test -n "${AURA1_DB_ID:-}"; fi
SP=""
[ -d "$SCRATCH" ] && SP="$(cd "$SCRATCH" && pwd -P)"
TREE="$(pwd -P)"
if [ -z "$SP" ]; then
  # benchmark-phase.sh makes SCRATCH. git check-ignore works on a path that
  # does not exist yet.
  case "$SCRATCH" in /*) SP="$SCRATCH" ;; *) SP="$TREE/$SCRATCH" ;; esac
fi
case "$SP/" in
  "$TREE/") fail "SCRATCH is outside the checkout or git-ignored" ;;
  "$TREE/"*) check "SCRATCH is outside the checkout or git-ignored" \
    git --no-pager check-ignore -q -- "${SP#"$TREE"/}" ;;
  *) pass "SCRATCH is outside the checkout or git-ignored" ;;
esac
LEFT=()
[ ! -s "$D/log.txt" ] || LEFT+=("$D/log.txt")
[ ! -e "$R" ] || LEFT+=("$R")
for f in "$D/nref.sha256" "$SCRATCH/freeze/$BATCH.inputs.sha256" "$D/freeze-in.sha256" \
  "$D/cap.txt" "$D"/block-*.done; do
  [ ! -e "$f" ] || LEFT+=("$f")
done
if [ "${#LEFT[@]}" -eq 0 ]; then pass "fresh start, no file from an earlier start"
else fail "fresh start, files from an earlier start: ${LEFT[*]}"; fi
if [ "$PHASE" = P1 ]; then
  if [[ ${NREF:-} =~ $NREF_RE ]]; then pass "NREF is set for P1"; else fail "NREF is set for P1"; fi
else
  check "NREF is unset for $PHASE" test -z "${NREF+x}"
fi
if [ "$PHASE" = B1 ]; then
  check "MB1 reference $SCRATCH/MB1/nref.sha256 exists" test -s "$SCRATCH/MB1/nref.sha256"
  MBL="$(sed -En 's/^[^ ]+ MB1 //p' "$SCRATCH/MB1/log.txt" 2> /dev/null | tail -n 1)" || MBL=""
  if [ "$MBL" = done ]; then pass "MB1 log ends in done"; else fail "MB1 log ends in done"; fi
fi
if pgrep -f scripts/runs/benchmark-phase.sh > /dev/null 2>&1; then
  fail "no benchmark-phase.sh process is running"
else
  pass "no benchmark-phase.sh process is running"
fi
if [ "$FAILS" -eq 0 ]; then echo "READY: every item passes"; exit 0; fi
echo "NOT READY: $FAILS items fail"
exit 1
