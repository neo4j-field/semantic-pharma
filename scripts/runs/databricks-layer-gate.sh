# shellcheck shell=bash
# Sourced by databricks-layer-dryrun.sh and databricks-layer-deploy.sh, from
# doq's plan rev 25, "Before P0: arm D redeploy". It only defines constants
# and functions, and nothing runs when it is sourced. The caller sets
# -euo pipefail first.
#
# rd_check runs every check before the first log line, from the run tree root.
# It exits 1 on a bad setting or tree, with one stderr line and nothing logged.
# It exits 2 when the start gate fails: APPROVED_REDEPLOY_SHA is unset, not 40
# lowercase hex or not RUN_SHA, or the tag START_TAG from benchmark-checks.sh
# is missing or not on RUN_SHA. It sources benchmark-checks.sh only after the
# tree checks pass, so a changed benchmark-checks.sh never runs, and it makes
# no folder, uv call or log line.
# It sets R, L, C, O and PINS. The caller then checks R for its own half.
RD_MANIFEST_HASH=f9650b5adcc4da9a63370820957fe2004717757728872e69ad968fe9317698f1
RD_SECTIONS=("--only build" "--only metadata" "--section domains" "--section genie")
rd_bad() { echo "${0##*/}: $*. Nothing was logged." >&2; exit 1; }
rd_gate() { echo "${0##*/}: $*. Nothing was logged." >&2; exit 2; }
rd_check() {
  local v here st tagc
  for v in SCRATCH RUN_SHA MAIN_ENV MAIN_DATA MANIFEST_SHA DBX_PROFILE; do
    [ -n "${!v:-}" ] || rd_bad "$v is not set"
  done
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || rd_bad "script folder"
  [ "$here" = "$(pwd -P)/scripts/runs" ] || rd_bad "run scripts/runs/${0##*/} from the run tree root"
  [[ $RUN_SHA =~ ^[0123456789abcdef]{40}$ ]] || rd_bad "RUN_SHA is not 40 lowercase hex"
  [ "$(git --no-pager rev-parse HEAD < /dev/null)" = "$RUN_SHA" ] || rd_bad "HEAD is not RUN_SHA $RUN_SHA"
  [ -n "${APPROVED_REDEPLOY_SHA:-}" ] || rd_gate "APPROVED_REDEPLOY_SHA is not set"
  [[ $APPROVED_REDEPLOY_SHA =~ ^[0123456789abcdef]{40}$ ]] || rd_gate "APPROVED_REDEPLOY_SHA is not 40 lowercase hex"
  [ "$APPROVED_REDEPLOY_SHA" = "$RUN_SHA" ] || rd_gate "APPROVED_REDEPLOY_SHA is not RUN_SHA"
  # The data check comes first: /data/ ignores a folder but not a link, so a
  # data link would otherwise show only as an unclean tree.
  [ ! -e data ] && [ ! -L data ] || rd_bad "the run tree has a data entry"
  st="$(git --no-pager status --porcelain --untracked-files=all < /dev/null)" || rd_bad "git status failed"
  [ -z "$st" ] || rd_bad "the run tree is not clean at RUN_SHA"
  [ -f "$MAIN_ENV" ] || rd_bad "no MAIN_ENV file"
  [[ $MAIN_DATA == /* ]] || rd_bad "MAIN_DATA is not an absolute path"
  [ -f "$MAIN_DATA/manifest.json" ] || rd_bad "no manifest in MAIN_DATA"
  [ -f "$MAIN_DATA/semantic/databricks/deploy_plan.json" ] || rd_bad "no current compile in MAIN_DATA"
  [[ $MANIFEST_SHA =~ ^[0123456789abcdef]{64}$ ]] || rd_bad "MANIFEST_SHA is not 64 lowercase hex"
  # shellcheck source=benchmark-checks.sh
  source "$here/benchmark-checks.sh" || rd_bad "benchmark-checks.sh"
  [ -n "${START_TAG:-}" ] || rd_gate "benchmark-checks.sh sets no START_TAG"
  tagc="$(git --no-pager rev-parse --verify -q "refs/tags/$START_TAG^{commit}" < /dev/null)" \
    || rd_gate "no tag $START_TAG"
  [ "$tagc" = "$RUN_SHA" ] || rd_gate "tag $START_TAG is not RUN_SHA"
  R="$SCRATCH/redeploy"; L="$R/log.txt"; C="$R/compile"; O="$MAIN_DATA/semantic/databricks"
  PINS="$R/pins.txt"
}

# Logging to $L. benchmark-checks.sh's step and stop log to the phase log, so
# these differ.
rd_step() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >> "$L"; }
rd_stop() { rd_step "STOP $*"; exit 1; }
rd_treeok() {
  [ -z "$(git --no-pager status --porcelain --untracked-files=all < /dev/null)" ] || rd_stop "tree changed, $1"
}
rd_sha() { shasum -a 256 "$1" < /dev/null | cut -d' ' -f1; }
rd_sqlh() {
  find "$1/sql" -maxdepth 1 -type f -name '*.sql' -print0 < /dev/null | LC_ALL=C sort -z | xargs -0 cat \
    | shasum -a 256 | cut -d' ' -f1
}
rd_sqln() { find "$1/sql" -maxdepth 1 -type f -name '*.sql' < /dev/null | wc -l | tr -d ' '; }

# rd_env checks the run venv's cert bundle against benchmark-checks.sh's
# CERT_SHA and sets E, the env prefix for every uv run. E sets UV_OFFLINE=1
# and UV_LOCKED=1, so no uv run fetches a package or changes uv.lock.
# rd_space_id prints the sha256 of the configured PHARMA_GENIE_SPACE_ID plus
# a newline, or "unset".
rd_env() {
  local cert
  cert="$(.venv/bin/python -I -c 'import certifi; print(certifi.where())' < /dev/null)" || rd_stop "certifi path"
  [ "$(rd_sha "$cert")" = "$CERT_SHA" ] || rd_stop "cert bundle hash"
  E=(env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE
     PHARMA_ENV_FILE="$MAIN_ENV" SSL_CERT_FILE="$cert" DATABRICKS_CONFIG_PROFILE="$DBX_PROFILE"
     UV_OFFLINE=1 UV_LOCKED=1)
}
rd_space_id() {
  "${E[@]}" "$T" 120 uv run python -I -c 'import hashlib, os
from pharma_settings import load_env
load_env()
v = os.environ.get("PHARMA_GENIE_SPACE_ID", "")
print(hashlib.sha256((v + "\n").encode()).hexdigest() if v else "unset")' < /dev/null
}

# rd_nsqld counts the sql step lines that differ between steps-old.tsv and
# steps-new.tsv in $R. Live validates first when it is above 0.
rd_nsqld() {
  LC_ALL=C comm -3 "$R/steps-old.tsv" "$R/steps-new.tsv" < /dev/null \
    | awk -F'\t' '{ k = ($1 == "" ? $3 : $2) } k == "sql"' | wc -l | tr -d ' '
}

# rd_pins prints the pins from the files on disk, one "key value" line each,
# in this fixed order. Prep writes them to $PINS after the dry run, and live
# compares a fresh rd_pins with $PINS before its first live call. It needs
# CFG, the rd_space_id value, and returns 1 when any value cannot be read.
rd_pin() {
  local k=$1 v
  shift
  v="$("$@" < /dev/null)" || return 1
  [ -n "$v" ] || return 1
  printf '%s %s\n' "$k" "$v"
}
rd_pins() {
  rd_pin run_sha git --no-pager rev-parse HEAD \
    && rd_pin manifest_sha256 rd_sha "$MAIN_DATA/manifest.json" \
    && rd_pin committed_snapshot jq -er .layer_snapshot semantic/databricks/snapshot.json \
    && rd_pin committed_genie jq -er .parts.genie_space semantic/databricks/snapshot.json \
    && rd_pin compile_snapshot jq -er .layer_snapshot "$C/snapshot.json" \
    && rd_pin compile_genie jq -er .parts.genie_space "$C/snapshot.json" \
    && rd_pin sql_files rd_sqln "$C" \
    && rd_pin sql_sha256 rd_sqlh "$C" \
    && rd_pin plan_sha256 rd_sha "$C/deploy_plan.json" \
    && rd_pin current_snapshot jq -er .layer_snapshot "$O/snapshot.json" \
    && rd_pin current_plan_sha256 rd_sha "$O/deploy_plan.json" \
    && rd_pin sql_step_lines_differ rd_nsqld \
    && rd_pin delta_sha256 rd_sha "$R/delta.txt" \
    && rd_pin dry_run_sha256 rd_sha "$R/dry-run.out" \
    && rd_pin space_id_sha256 printf '%s' "${CFG:-}"
}
# rd_pin_value KEY prints the value for KEY in $PINS. It prints nothing and
# returns 1 unless exactly one line has KEY and that line has one value. The
# caller logs the STOP line.
rd_pin_value() {
  awk -v k="$1" '$1 == k { n++; v = $2; if (NF != 2) bad = 1 }
    END { if (n != 1 || bad) exit 1; print v }' "$PINS" < /dev/null
}
