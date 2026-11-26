# shellcheck shell=bash
# Shared parts of scripts/runs/phase.sh, from doq's plan rev 16, "Inputs".
# Sourced, never run: it only defines constants and functions.
#
# inputs   checks the rest of the operator's settings, sets the phase
#          table, and logs the start line. phase.sh defines bad, sets
#          WATCHER, and has already checked the required settings, CERT,
#          the script folder, the watcher, RUN_SHA against HEAD and a clean
#          scripts/runs. A check before the start line uses bad, which
#          writes no log, so a rerun with the same SCRATCH is still a
#          fresh start.
# clean    stops unless HEAD is RUN_SHA and the run tree is clean.

T=/opt/homebrew/bin/timeout
CERT_SHA=bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1
B1S_NREF=sha256:1ee3af8f497081ed470b47901b3156dffe5ecd1d06467fab661db4c3815d5c9c
KEY=eval/golden/golden_answers.json
HKEY=eval/golden/holdout_answers.json
QS=eval/questions/questions.yaml
HQS=eval/questions/holdout.yaml
KEYS=(--key "$KEY" --holdout-key "$HKEY" --questions "$QS" --questions "$HQS")
# The classes list the 16 characters, so a match does not depend on the locale.
NREF_RE='^sha256:[0123456789abcdef]{64}$'
USD_RE='^[0123456789]+([.][0123456789]+)?$'
NEW="start a new batch after a ruling, never a second reset"

step() { echo "$(date -u +%FT%TZ) $PHASE $*" >> "$LOG"; }
stop() { step "STOP $*"; exit 1; }

inputs() {
  local tree
  tree="$(pwd -P)"
  [[ $GATEWAY_CHECK_USD =~ $USD_RE ]] || bad "GATEWAY_CHECK_USD is not a dollar amount"
  case "$PHASE" in
    P0) BATCH=SMOKE3; BLOCKS=1; PLANNED=9; CAP=6; TIMEOUT=2700; SEED=7; RESET=yes
      SEL=(--ids Q1 Q7 Q8) ;;
    P1) BATCH=PILOT; BLOCKS=1; PLANNED=42; CAP=22; TIMEOUT=10800; SEED=1; RESET=no
      SEL=() ;;
    MB1) BATCH=MB1; BLOCKS=2; PLANNED=18; CAP=15; TIMEOUT=5400; SEED=7; RESET=yes
      SEL=(--ids Q1 Q8 Q11 Q14 H5 H6 --holdout-questions "$HQS") ;;
    B1) BATCH=B1; BLOCKS=5; PLANNED=60; CAP=30; TIMEOUT=14400; SEED=7; RESET=yes
      SEL=(--holdout-questions "$HQS") ;;
    *) bad "unknown phase $PHASE" ;;
  esac
  mkdir -p "$SCRATCH" || exit 1
  case "$(cd "$SCRATCH" && pwd -P)/" in "$tree/"*) bad "SCRATCH is inside the run tree" ;; esac
  D="$SCRATCH/$PHASE"
  LOG="$D/log.txt"
  R="eval/results/$BATCH"
  if [ "$BLOCKS" -gt 1 ]; then MULTI=yes; else MULTI=no; fi
  NREF_FILE="$D/nref.sha256"
  FREEZE_IN="docs/freeze/$BATCH.inputs.sha256"
  FREEZE_REF="$D/freeze-in.sha256"
  local pil=(eval/results/PILOT docs/freeze/PILOT.md)
  local mb=(eval/results/MB1 docs/freeze/MB1.inputs.sha256)
  case "$PHASE" in
    P0) XP=() ;;
    P1) XP=("${pil[@]}") ;;
    MB1) XP=("${pil[@]}" docs/freeze/B1.md "${mb[@]}") ;;
    B1) XP=("${pil[@]}" docs/freeze/B1.md "${mb[@]}" eval/results/B1 "$FREEZE_IN") ;;
  esac
  if [ "$PHASE" = P1 ]; then
    [ -n "${NREF:-}" ] || bad "P1 needs NREF"
    [[ $NREF =~ $NREF_RE ]] || bad "P1 NREF is not sha256: and 64 lowercase hex"
  else
    [ -z "${NREF+x}" ] || bad "$PHASE takes no NREF"
    NREF=""
  fi
  local f i
  if [ -z "${START_BLOCK+x}" ]; then
    START=1; RESUME=no
    [ ! -s "$LOG" ] || bad "log exists, a fresh start needs a new SCRATCH or START_BLOCK"
    [ ! -e "$R" ] || bad "batch dir $R exists"
    for f in "$NREF_FILE" "$FREEZE_IN" "$FREEZE_REF" "$D"/block-*.done; do
      [ ! -e "$f" ] || bad "$f exists from an earlier start"
    done
  else
    [ "$MULTI" = yes ] || bad "$PHASE takes no START_BLOCK"
    { [[ $START_BLOCK =~ ^[123456789]$ ]] && [ "$START_BLOCK" -le "$BLOCKS" ]; } \
      || bad "START_BLOCK is not 1 to $BLOCKS"
    START="$START_BLOCK"; RESUME=yes
    [ -s "$NREF_FILE" ] || bad "no $NREF_FILE, so no resume, $NEW"
    NREF="$(cat "$NREF_FILE")"
    [[ $NREF =~ $NREF_RE ]] || bad "nref file is not sha256: and 64 lowercase hex, $NEW"
    for ((i = 1; i < START; i++)); do
      [ -e "$D/block-$i.done" ] || bad "no done marker for block $i"
    done
    [ ! -e "$D/block-$START.done" ] || bad "block $START is already done"
  fi
  for f in "$KEY" "$HKEY" "$QS" "$HQS"; do [ -f "$f" ] || bad "no file $f"; done
  [ -f "$MAIN_ENV" ] || bad "no MAIN_ENV file"
  if [ "$RESET" = yes ] && [ "$RESUME" = no ]; then
    [ -n "${AURA1_DB_ID:-}" ] || bad "AURA1_DB_ID is not set, and the reset needs it"
  fi
  mkdir -p "$D" || exit 1
  step "start, phase $PHASE, batch $BATCH, RUN_SHA $RUN_SHA, blocks $START to $BLOCKS, resume $RESUME, reset $RESET"
}

clean() {
  local head st p x=()
  head="$(git --no-pager rev-parse HEAD < /dev/null)" || stop "git rev-parse failed, $1"
  [ "$head" = "$RUN_SHA" ] || stop "HEAD is not $RUN_SHA, $1"
  for p in ${XP[@]+"${XP[@]}"}; do x+=(":(exclude)$p"); done
  st="$(git --no-pager status --porcelain --untracked-files=all -- . ${x[@]+"${x[@]}"} < /dev/null)" \
    || stop "git status failed, $1"
  [ -z "$st" ] || stop "run tree is not clean, $1"
  step "HEAD is $RUN_SHA and the tree is clean, $1"
}
