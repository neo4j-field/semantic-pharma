#!/usr/bin/env bash
# The live half of the one arm D redeploy before P0, from doq's plan rev 26,
# "Before P0: arm D redeploy", steps 6 and 7. The operator runs it once, after
# databricks-layer-dryrun.sh and the user's live approval, with the same
# settings and the same SCRATCH, from the same clean checkout of RUN_SHA:
#   SCRATCH=<dir> RUN_SHA=<40 hex> APPROVED_REDEPLOY_SHA=<40 hex> \
#   MAIN_ENV=<main .env> MAIN_DATA=<abs path of main's data/> \
#   MANIFEST_SHA=<64 hex> DBX_PROFILE=<profile> \
#   scripts/runs/databricks-layer-deploy.sh < /dev/null
# It reruns the gate, refuses a folder that holds any live output, then
# recomputes the pins from the files on disk and stops before the first live
# call unless they equal the dry run's pins.txt. Step 6 validates when a sql
# step changed, deploys, reruns the grants and checks the live Genie space.
# Step 7 swaps the compile into MAIN_DATA, with a backup, and links data to
# MAIN_DATA, only after the live Genie content matches. space-id.sha256 holds only the
# configured id's sha256, never the id.
# Retry: one live attempt per SCRATCH. After a failed live attempt, start over
# with a new SCRATCH: a fresh dry run, a new delta.txt and a new user approval
# of the dry run. The old folder stays as evidence. Never delete its files to
# rerun this script in it.
# Every step logs one line to $SCRATCH/redeploy/log.txt. A STOP line exits 1.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
# shellcheck source=databricks-layer-gate.sh
source "$(dirname "${BASH_SOURCE[0]}")/databricks-layer-gate.sh" \
  || { echo "${0##*/}: no databricks-layer-gate.sh" >&2; exit 1; }
rd_check
[ -f "$PINS" ] || rd_bad "no $PINS, run databricks-layer-dryrun.sh first"
LEFT=""
for f in deploy.out deploy.err grants.out genie-export.out genie-live.json genie-check.out space-id.sha256; do
  if [ -e "$R/$f" ] || [ -L "$R/$f" ]; then LEFT="${LEFT:+$LEFT }$f"; fi
done
[ -z "$LEFT" ] || rd_bad "live output from an earlier attempt in $R: $LEFT, retry with a new SCRATCH and a fresh dry run"
rd_step "live: tree $(pwd -P), HEAD $RUN_SHA, tag $START_TAG, approved sha match, clean, no data entry, no live output in the folder"

# The pins must still match the dry run's, before any live call.
rd_env
CFG="$(rd_space_id)" || rd_stop "configured id hash"
[[ $CFG =~ ^[0123456789abcdef]{64}$ ]] || rd_stop "PHARMA_GENIE_SPACE_ID not set, deploy would create a new space"
NOW="$(rd_pins)" || rd_stop "pins from disk"
[ "$NOW" = "$(cat "$PINS")" ] || rd_stop "pins on disk differ from prep's pins.txt"
DSNAP="$(rd_pin_value committed_snapshot)" && GREF="$(rd_pin_value committed_genie)" || rd_stop "committed pins"
[ "$(rd_pin_value compile_snapshot)" = "$DSNAP" ] && [ "$(rd_pin_value compile_genie)" = "$GREF" ] \
  || rd_stop "compile pins are not the committed snapshot"
PLANH="$(rd_pin_value plan_sha256)" && SQLH="$(rd_pin_value sql_sha256)" || rd_stop "compile pins"
OSNAP="$(rd_pin_value current_snapshot)" && OPLANH="$(rd_pin_value current_plan_sha256)" || rd_stop "current pins"
[[ $OSNAP =~ ^sha256:[0123456789abcdef]{64}$ ]] || rd_stop "current snapshot shape"
NSQLD="$(rd_pin_value sql_step_lines_differ)" || rd_stop "sql step pin"
rd_step "pins match prep, pins.txt sha256 $(rd_sha "$PINS"), $NSQLD sql step lines differ"

# Step 6: live, from the RUN_SHA tree with no data entry.
[ ! -e data ] && [ ! -L data ] || rd_stop "data entry before the live steps"
rd_step "no data entry, grants will read the committed Genie space"
if [ "$NSQLD" -gt 0 ]; then
  "${E[@]}" "$T" 1800 uv run pharma-dbx validate --plan "$C/deploy_plan.json" --profile "$DBX_PROFILE" \
    >> "$R/deploy.out" 2>> "$R/deploy.err" < /dev/null || rd_stop "validate exit $?"
  rd_step "validate ok"
fi
for s in "${RD_SECTIONS[@]}"; do
  # shellcheck disable=SC2086
  "${E[@]}" "$T" 1800 uv run pharma-dbx deploy --plan "$C/deploy_plan.json" --profile "$DBX_PROFILE" $s \
    >> "$R/deploy.out" 2>> "$R/deploy.err" < /dev/null || rd_stop "deploy $s exit $?"
  rd_step "deploy $s ok"
done
CR=0; grep -qF "Genie space created" "$R/deploy.out" < /dev/null || CR=$?
[ "$CR" -eq 1 ] || rd_stop "deploy.out has a created Genie line, or grep exit $CR"
rd_treeok "deploy"
rd_step "deploy ok, no created Genie line, deploy.out sha256 $(rd_sha "$R/deploy.out")"
# stdin is /dev/null, so grants needs --yes or it stops at its confirmation.
"${E[@]}" "$T" 1800 uv run pharma-infra databricks grants --yes > "$R/grants.out" 2>&1 < /dev/null \
  || rd_stop "grants exit $?"
rd_treeok "grants"
rd_step "grants ok, grants.out sha256 $(rd_sha "$R/grants.out")"
"${E[@]}" "$T" 300 uv run pharma-dbx genie-export --profile "$DBX_PROFILE" --out "$R/genie-live.json" \
  > "$R/genie-export.out" 2>&1 < /dev/null || rd_stop "genie export exit $?"
# The server stores the space in its own form, so genie-check compares content,
# not a hash. genie-check.out holds JSON paths only, never values.
"${E[@]}" "$T" 300 uv run pharma-dbx genie-check --dir "$C" --live "$R/genie-live.json" \
  > "$R/genie-check.out" 2>&1 < /dev/null || rd_stop "live Genie content is not the compile's, genie-check exit $?"
rd_step "live Genie content matches the compile, genie-check.out sha256 $(rd_sha "$R/genie-check.out")"

# Step 7: back up the current compile, swap in the new one, link data.
B="$R/before-${OSNAP:7:8}"
[ ! -e "$MAIN_DATA/semantic/.databricks.new" ] || rd_stop "MAIN_DATA has a .databricks.new from an earlier swap"
cp -Rp "$C" "$MAIN_DATA/semantic/.databricks.new" || rd_stop "copy compile into MAIN_DATA"
mv "$O" "$B" || rd_stop "back up current compile"
mv "$MAIN_DATA/semantic/.databricks.new" "$O" || rd_stop "swap in new compile, backup at $B"
rd_step "backup $B, snapshot $OSNAP, plan sha256 $OPLANH"
ln -s "$MAIN_DATA" data || rd_stop "data link"
# No rd_treeok after this line: the untracked data link shows as "?? data" and would trip it.
[ -L data ] && [ "$(readlink data)" = "$MAIN_DATA" ] || rd_stop "data link target"
[ "$(rd_sha data/semantic/databricks/deploy_plan.json)" = "$PLANH" ] || rd_stop "linked plan sha256 is not the pin"
[ "$(rd_sqlh data/semantic/databricks)" = "$SQLH" ] || rd_stop "linked sql sha256 is not the pin"
[ "$(jq -er .layer_snapshot data/semantic/databricks/snapshot.json < /dev/null)" = "$DSNAP" ] \
  || rd_stop "linked snapshot"
printf '%s\n' "$CFG" > "$R/space-id.sha256" || rd_stop "space id hash file"
rd_step "data linked to MAIN_DATA, plan, sql and snapshot pins match"
