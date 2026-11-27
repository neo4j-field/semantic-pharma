# shellcheck shell=bash
# Shared parts of scripts/runs/benchmark-phase.sh, from doq's plan rev 26,
# "Inputs". Sourced, never run: it only defines constants and functions.
#
# inputs   checks the rest of the operator's settings, sets the phase
#          table, and logs the start line. benchmark-phase.sh defines bad, sets
#          WATCHER, and has already checked the required settings, CERT,
#          the script folder, the watcher, RUN_SHA against HEAD, a clean
#          scripts/runs and the data folder. A check before the start line
#          uses bad, which writes no log, so a rerun with the same SCRATCH
#          is still a fresh start.
# clean    stops unless HEAD is RUN_SHA or a docs-only commit after it, and
#          the checkout is clean outside docs/ and .claude/settings.json.
# in_check stops unless the freeze input file still has its block 1 hash
#          and every key and question file still matches it.
# env_prefix sets E, the env prefix for every uv run after the cert check.

T=/opt/homebrew/bin/timeout
# The fixed start point for every live step. benchmark-phase.sh,
# databricks-layer-gate.sh, databricks-layer-dryrun.sh and
# databricks-layer-deploy.sh all require RUN_SHA == this tag's commit.
# benchmark-phase.sh also takes a HEAD that is RUN_SHA plus docs-only commits.
START_TAG=b1-start-2026-11-26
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

# phase_table sets the batch, blocks, planned runs, cap, timeout, seed, reset
# and question selection of PHASE. It returns 1 for an unknown phase.
phase_table() {
  case "$PHASE" in
    P0) BATCH=SMOKE3; BLOCKS=1; PLANNED=9; CAP=6; TIMEOUT=2700; SEED=7; RESET=yes
      SEL=(--ids Q1 Q7 Q8) ;;
    P1) BATCH=PILOT; BLOCKS=1; PLANNED=42; CAP=22; TIMEOUT=10800; SEED=1; RESET=no
      SEL=() ;;
    MB1) BATCH=MB1; BLOCKS=2; PLANNED=18; CAP=15; TIMEOUT=5400; SEED=7; RESET=yes
      SEL=(--ids Q1 Q8 Q11 Q14 H5 H6 --holdout-questions "$HQS") ;;
    B1) BATCH=B1; BLOCKS=5; PLANNED=60; CAP=30; TIMEOUT=14400; SEED=7; RESET=yes
      SEL=(--holdout-questions "$HQS") ;;
    *) return 1 ;;
  esac
}

inputs() {
  local tree sp
  tree="$(pwd -P)"
  [[ $GATEWAY_CHECK_USD =~ $USD_RE ]] || bad "GATEWAY_CHECK_USD is not a dollar amount"
  phase_table || bad "unknown phase $PHASE"
  mkdir -p "$SCRATCH" || exit 1
  sp="$(cd "$SCRATCH" && pwd -P)" || bad "SCRATCH unreadable"
  # SCRATCH holds every log and result, so inside the checkout it must be
  # git-ignored, such as runs-local/set-1. git check-ignore exits 0 only then.
  if [ "$sp" = "$tree" ]; then
    bad "SCRATCH is inside the checkout and not git-ignored"
  fi
  case "$sp/" in
    "$tree/"*) git --no-pager check-ignore -q -- "${sp#"$tree"/}" < /dev/null \
      || bad "SCRATCH is inside the checkout and not git-ignored" ;;
  esac
  D="$SCRATCH/$PHASE"
  LOG="$D/log.txt"
  R="$SCRATCH/results/$BATCH"
  if [ "$BLOCKS" -gt 1 ]; then MULTI=yes; else MULTI=no; fi
  NREF_FILE="$D/nref.sha256"
  FREEZE_IN="$SCRATCH/freeze/$BATCH.inputs.sha256"
  FREEZE_REF="$D/freeze-in.sha256"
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
    for f in "$NREF_FILE" "$FREEZE_IN" "$FREEZE_REF" "$D/cap.txt" "$D"/block-*.done; do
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
  # Phases run from the main checkout. A commit after RUN_SHA may change
  # docs/ only, such as a run-log.md entry. The status check skips docs/ and
  # the operator's .claude/settings.json. data/ and runs-local/ are
  # git-ignored, so git status never lists them.
  local head n st x=(':(exclude,top)docs')
  head="$(git --no-pager rev-parse HEAD < /dev/null)" || stop "git rev-parse failed, $1"
  git --no-pager merge-base --is-ancestor "$RUN_SHA" "$head" > /dev/null 2>&1 < /dev/null \
    || stop "HEAD is not $RUN_SHA or a docs-only commit after it, $1"
  st="$(git --no-pager diff --name-only "$RUN_SHA" "$head" -- . "${x[@]}" < /dev/null)" \
    || stop "git diff failed, $1"
  [ -z "$st" ] || stop "commits after $RUN_SHA change files outside docs/, $1"
  n="$(git --no-pager rev-list --count "$RUN_SHA..$head" < /dev/null)" \
    || stop "git rev-list failed, $1"
  x+=(':(exclude,top).claude/settings.json')
  st="$(git --no-pager status --porcelain --untracked-files=all -- . "${x[@]}" < /dev/null)" \
    || stop "git status failed, $1"
  [ -z "$st" ] || stop "tree is not clean, $1"
  step "HEAD is $head, $n docs-only commits after RUN_SHA, and the tree is clean, $1"
}

in_check() {
  local fh
  [ -f "$FREEZE_IN" ] || stop "no freeze input hashes, $1"
  [ -s "$FREEZE_REF" ] || stop "no freeze reference hash, $1"
  fh="$(shasum -a 256 "$FREEZE_IN" < /dev/null | cut -d' ' -f1)" || stop "freeze file hash, $1"
  [ "$fh" = "$(cat "$FREEZE_REF")" ] || stop "freeze file hash $fh is not the block 1 reference, $1"
  shasum -a 256 -c "$FREEZE_IN" >> "$LOG" 2>&1 < /dev/null \
    || stop "key or question file changed since block 1, $1"
  step "inputs match block 1, $1, freeze file sha256 $fh"
}

# The shell's NEO4J_* values never reach a uv run, so only MAIN_ENV sets them.
# Every uv run uses DBX_PROFILE, the redeploy's profile. The shell value wins
# over MAIN_ENV, so a stale .env profile never reaches the gateway.
# pharma-eval refuses any set PHARMA_NEO4J_INSTANCE, so E unsets it. Unset reads
# the NEO4J_* names, instance 1. Only the reset call adds it, set to scored.
env_prefix() {
  E=(env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE -u CAP_USD
    -u PHARMA_NEO4J_INSTANCE PHARMA_ENV_FILE="$MAIN_ENV" SSL_CERT_FILE="$1"
    DATABRICKS_CONFIG_PROFILE="$DBX_PROFILE")
}
