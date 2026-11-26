#!/usr/bin/env bash
# The offline half of the one arm D redeploy before P0, from doq's plan rev 26,
# "Before P0: arm D redeploy", steps 1 to 5. The operator runs it once, after
# the start tag and the user's prep approval, from the root of a clean
# checkout of RUN_SHA with no data entry:
#   SCRATCH=<dir> RUN_SHA=<40 hex> APPROVED_REDEPLOY_SHA=<40 hex> \
#   MAIN_ENV=<main .env> MAIN_DATA=<abs path of main's data/> \
#   MANIFEST_SHA=<64 hex> DBX_PROFILE=<profile> \
#   scripts/runs/databricks-layer-dryrun.sh < /dev/null
# It makes no live call: every pharma-dbx call is a --dry-run with no
# --profile. It compiles into $SCRATCH/redeploy/compile, checks the compile
# against the committed snapshot, writes delta.txt and dry-run.out, and last
# writes pins.txt. The user reads delta.txt and the dry run result before
# approving databricks-layer-deploy.sh, which refuses unless the pins still match.
# Every step logs one line to $SCRATCH/redeploy/log.txt. A STOP line exits 1.
# databricks-layer-gate.sh's rd_check exits 1 or 2 before the first log line.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
# shellcheck source=databricks-layer-gate.sh
source "$(dirname "${BASH_SOURCE[0]}")/databricks-layer-gate.sh" || { echo "${0##*/}: no databricks-layer-gate.sh" >&2; exit 1; }
rd_check
[ ! -e "$R" ] || rd_bad "$R exists from an earlier redeploy"
mkdir -p "$R" || rd_bad "cannot make $R"
rd_step "prep: tree $(pwd -P), HEAD $RUN_SHA, tag $START_TAG, approved sha match, clean, no data entry"

# Step 1: compile from the clean tree. T and CERT_SHA come from
# benchmark-checks.sh.
MSHA="$(rd_sha "$MAIN_DATA/manifest.json")" || rd_stop "manifest sha256"
[ "$MSHA" = "$MANIFEST_SHA" ] || rd_stop "manifest sha256 $MSHA is not MANIFEST_SHA"
MH="$(jq -er .manifest_hash "$MAIN_DATA/manifest.json" < /dev/null)" || rd_stop "manifest_hash"
[ "$MH" = "$RD_MANIFEST_HASH" ] || rd_stop "manifest_hash $MH is not $RD_MANIFEST_HASH"
rd_step "manifest sha256 $MSHA, manifest_hash $MH"
"$T" 900 uv sync --locked --offline < /dev/null || rd_stop "uv sync --locked --offline exit $?"
rd_step "uv sync locked offline"
rd_env
"${E[@]}" "$T" 900 uv run pharma-dbx compile --manifest "$MAIN_DATA/manifest.json" --data "$MAIN_DATA" \
  --out "$C" > "$R/compile.out" 2>&1 < /dev/null || rd_stop "compile exit $?"
rd_treeok "compile"
rd_step "compile ok, compile.out sha256 $(rd_sha "$R/compile.out")"

# Step 2: the compile must match the committed snapshot.
DSNAP="$(jq -er .layer_snapshot semantic/databricks/snapshot.json < /dev/null)" || rd_stop "arm D hash"
GREF="$(jq -er .parts.genie_space semantic/databricks/snapshot.json < /dev/null)" || rd_stop "genie ref"
CSNAP="$(jq -er .layer_snapshot "$C/snapshot.json" < /dev/null)" || rd_stop "compile snapshot"
CGEN="$(jq -er .parts.genie_space "$C/snapshot.json" < /dev/null)" || rd_stop "compile genie part"
[ "$CSNAP" = "$DSNAP" ] && [ "$CGEN" = "$GREF" ] \
  || rd_stop "compile snapshot $CSNAP genie $CGEN, committed $DSNAP genie $GREF, no-match"
rd_step "compile snapshot $CSNAP, genie $CGEN, match"

# Step 3: pins over the real compile.
NSQL="$(rd_sqln "$C")" || rd_stop "sql file count"
[ "$NSQL" -gt 0 ] || rd_stop "no sql files in the compile"
SQLH="$(rd_sqlh "$C")" || rd_stop "sql hash"
PLANH="$(rd_sha "$C/deploy_plan.json")" || rd_stop "plan hash"
rd_step "pins: $NSQL sql files sha256 $SQLH, deploy plan sha256 $PLANH"

# Step 4: delta report against the current compile, hashes and counts only.
OSNAP="$(jq -er .layer_snapshot "$O/snapshot.json" < /dev/null)" || rd_stop "current snapshot"
[[ $OSNAP =~ ^sha256:[0123456789abcdef]{64}$ ]] || rd_stop "current snapshot shape"
OPLANH="$(rd_sha "$O/deploy_plan.json")" || rd_stop "current plan hash"
steps() {
  jq -r '.steps[] | "\(.section)\t\(.kind // "api")\t\(tojson | @base64)"' "$1" < /dev/null \
    | while IFS=$'\t' read -r s k b; do
        printf '%s\t%s\t%s\n' "$s" "$k" "$(printf '%s' "$b" | shasum -a 256 | cut -d' ' -f1)"
      done \
    | LC_ALL=C sort
}
steps "$O/deploy_plan.json" > "$R/steps-old.tsv" || rd_stop "old steps"
steps "$C/deploy_plan.json" > "$R/steps-new.tsv" || rd_stop "new steps"
{ echo "current snapshot $OSNAP, plan sha256 $OPLANH"; echo "compile snapshot $CSNAP, plan sha256 $PLANH"
  echo "removed or changed steps by section:"
  LC_ALL=C comm -23 "$R/steps-old.tsv" "$R/steps-new.tsv" | cut -f1,2 | uniq -c
  echo "added or changed steps by section:"
  LC_ALL=C comm -13 "$R/steps-old.tsv" "$R/steps-new.tsv" | cut -f1,2 | uniq -c
  echo "files:"
  (cd "$O" && find . -type f -print0; cd "$C" && find . -type f -print0) < /dev/null | LC_ALL=C sort -zu \
    | while IFS= read -r -d '' f; do
        if [ ! -f "$O/$f" ]; then echo "added $f"; elif [ ! -f "$C/$f" ]; then echo "removed $f"
        elif ! cmp -s "$O/$f" "$C/$f"; then echo "changed $f"; fi
      done
} > "$R/delta.txt" || rd_stop "delta report"
NSQLD="$(rd_nsqld)" || rd_stop "sql step diff"
if [ "$NSQLD" -gt 0 ]; then VALIDATE=yes; else VALIDATE=no; fi
rd_step "delta report delta.txt sha256 $(rd_sha "$R/delta.txt"), current $OSNAP, $NSQLD sql step lines differ, validate $VALIDATE"

# Step 5: dry run, with no live call. Pages stay out, as in the current deploy.
CFG="$(rd_space_id)" || rd_stop "configured id hash"
[[ $CFG =~ ^[0123456789abcdef]{64}$ ]] || rd_stop "PHARMA_GENIE_SPACE_ID not set, deploy would create a new space"
rd_step "configured space id set"
: > "$R/dry-run.out"
if [ "$VALIDATE" = yes ]; then
  "${E[@]}" "$T" 300 uv run pharma-dbx validate --dry-run --plan "$C/deploy_plan.json" \
    >> "$R/dry-run.out" 2>&1 < /dev/null || rd_stop "validate dry run exit $?"
fi
for s in "${RD_SECTIONS[@]}"; do
  # shellcheck disable=SC2086
  "${E[@]}" "$T" 300 uv run pharma-dbx deploy --dry-run --plan "$C/deploy_plan.json" $s \
    >> "$R/dry-run.out" 2>&1 < /dev/null || rd_stop "dry run $s exit $?"
done
rd_treeok "dry run"
rd_step "dry run ok, dry-run.out sha256 $(rd_sha "$R/dry-run.out")"

# Pins last, so a pins file means every prep step passed.
rd_pins > "$R/pins.tmp" || rd_stop "pins"
mv "$R/pins.tmp" "$PINS" || rd_stop "pins file"
rd_step "prep done, pins.txt sha256 $(rd_sha "$PINS"), read delta.txt and the dry run before live"
