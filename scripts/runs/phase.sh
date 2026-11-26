#!/usr/bin/env bash
# One benchmark phase, P0, P1, MB1 or B1, from doq's plan rev 22.
#
# Run it from the root of a clean run tree whose HEAD is RUN_SHA, after
# redeploy-d.sh has linked data to MAIN_DATA:
#   PHASE=P0 SCRATCH=<dir outside the tree> MAIN_ENV=<main .env> \
#   MAIN_DATA=<main data/, absolute> DEPLOY_PLAN_SHA=<64 hex> \
#   DBX_PROFILE=<profile> RUN_SHA=<40 hex> GATEWAY_CHECK_USD=<usd> \
#   AURA1_DB_ID=<id> scripts/runs/phase.sh < /dev/null
# P1 needs NREF, and only a fresh start that resets needs AURA1_DB_ID.
# A resume of MB1 or B1 sets START_BLOCK.
# Every step logs one line to $SCRATCH/$PHASE/log.txt. A STOP line exits 1.
# A check before the start line prints to stderr and logs nothing. It exits 1
# for a bad input or tree, such as HEAD not RUN_SHA, and 2 when the start tag
# gate fails: the tag START_TAG in lib.sh is missing or not on RUN_SHA.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
bad() { echo "phase.sh: $*. Nothing was logged." >&2; exit 1; }
gate() { echo "phase.sh: $*. Nothing was logged." >&2; exit 2; }
: "${SCRATCH:?}" "${PHASE:?}" "${RUN_SHA:?}" "${MAIN_ENV:?}" "${MAIN_DATA:?}" "${DEPLOY_PLAN_SHA:?}"
: "${DBX_PROFILE:?}" "${GATEWAY_CHECK_USD:?}"
[ -z "${CERT+x}" ] || bad "CERT is not an input, the script takes it from the run venv"
[ -z "${WATCHER+x}" ] || bad "WATCHER is not an input, the script uses scripts/runs/watch.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || bad "script folder"
[ "$HERE" = "$(pwd -P)/scripts/runs" ] || bad "run scripts/runs/phase.sh from the run tree root"
WATCHER="$HERE/watch.sh"
[ -x "$WATCHER" ] || bad "no watcher at $WATCHER"
# lib.sh holds clean, so these checks run here, before a changed lib.sh could run.
[[ $RUN_SHA =~ ^[0123456789abcdef]{40}$ ]] || bad "RUN_SHA is not 40 lowercase hex"
[ "$(git --no-pager rev-parse HEAD < /dev/null)" = "$RUN_SHA" ] || bad "HEAD is not RUN_SHA $RUN_SHA"
ST="$(git --no-pager status --porcelain --untracked-files=all -- scripts/runs < /dev/null)" \
  || bad "git status failed on scripts/runs"
[ -z "$ST" ] || bad "scripts/runs is not clean at RUN_SHA"
[[ $MAIN_DATA == /* ]] || bad "MAIN_DATA is not an absolute path"
[ -L data ] || bad "data is not a link, run redeploy-d.sh first"
[ "$(readlink data)" = "$MAIN_DATA" ] || bad "data does not link to MAIN_DATA"
[ -f data/semantic/databricks/deploy_plan.json ] || bad "data/semantic/databricks does not resolve"
[[ $DEPLOY_PLAN_SHA =~ ^[0123456789abcdef]{64}$ ]] || bad "DEPLOY_PLAN_SHA is not 64 lowercase hex"
# shellcheck source=lib.sh
source "$HERE/lib.sh" || bad "lib.sh"
[ -n "${START_TAG:-}" ] || gate "lib.sh sets no START_TAG"
TAGC="$(git --no-pager rev-parse --verify -q "refs/tags/$START_TAG^{commit}" < /dev/null)" \
  || gate "no tag $START_TAG"
[ "$TAGC" = "$RUN_SHA" ] || gate "tag $START_TAG is not RUN_SHA"

inputs
clean "script start"

# Before the runs, once per script run.
"$T" 900 uv sync --locked < /dev/null || stop "uv sync --locked exit $?"
step "uv sync locked"
CERT="$(.venv/bin/python -I -c 'import certifi; print(certifi.where())' < /dev/null)" || stop "certifi path"
[ -f "$CERT" ] || stop "no cert bundle at $CERT"
[ "$(shasum -a 256 "$CERT" < /dev/null | cut -d' ' -f1)" = "$CERT_SHA" ] || stop "cert bundle hash"
step "cert bundle $CERT, sha256 $CERT_SHA"
env_prefix "$CERT"
git --no-pager rev-parse HEAD > "$D/commit.txt" < /dev/null || stop "commit"
step "commit $(cat "$D/commit.txt")"
shasum -a 256 "$KEY" "$HKEY" "$QS" "$HQS" > "$D/inputs.sha256" < /dev/null || stop "input hashes"
step "input hashes recorded"
if [ "$MULTI" = yes ] && [ "$RESUME" = no ]; then
  cp "$D/inputs.sha256" "$FREEZE_IN" || exit 1
  shasum -a 256 "$FREEZE_IN" < /dev/null | cut -d' ' -f1 > "$FREEZE_REF" || exit 1
  step "freeze input hashes written, freeze file sha256 $(cat "$FREEZE_REF")"
elif [ "$MULTI" = yes ]; then
  in_check "resume at block $START"
fi
H="$("${E[@]}" "$T" 900 uv run pharma-score grade --help < /dev/null)" || stop "grade help exit $?"
{ grep -q -- '--max-calls' <<< "$H" && grep -q -- '--run-id' <<< "$H"; } || stop "grade flags"
for f in --key --holdout-key --questions; do grep -q -- "$f" <<< "$H" || stop "grade has no $f"; done
H="$("${E[@]}" "$T" 300 uv run pharma-score scores --help < /dev/null)" || stop "scores help exit $?"
for f in --key --holdout-key --questions; do grep -q -- "$f" <<< "$H" || stop "scores has no $f"; done
if [ "$PHASE" = MB1 ] || [ "$PHASE" = B1 ]; then
  H="$("${E[@]}" "$T" 300 uv run pharma-score holdout-audit --help < /dev/null)" \
    || stop "holdout-audit help exit $?"
  grep -q -- '--before-report' <<< "$H" || stop "holdout-audit has no --before-report"
fi
step "flags ok"
env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE \
  PHARMA_ENV_FILE=.env.sample "$T" 1800 uv run pytest -q < /dev/null || stop "pytest exit $?"
step "pytest ok"
"${E[@]}" "$T" 300 uv run pharma-infra env check < /dev/null || stop "env check exit $?"
step "env check ok"
"${E[@]}" "$T" 300 uv run pharma-infra fabric capacity show < /dev/null || stop "fabric show exit $?"
step "fabric shown"
# DSNAP and GREF come from the committed snapshot. The linked compile must be
# the one the redeploy pinned, with the same layer hash (fab1's A2).
DSNAP="$(jq -er .layer_snapshot semantic/databricks/snapshot.json < /dev/null)" || stop "arm D hash"
[[ $DSNAP =~ ^sha256:[0123456789abcdef]{64}$ ]] || stop "arm D hash shape"
step "arm D hash $DSNAP"
LPLANH="$(shasum -a 256 data/semantic/databricks/deploy_plan.json < /dev/null | cut -d' ' -f1)" \
  || stop "linked plan hash"
[ "$LPLANH" = "$DEPLOY_PLAN_SHA" ] || stop "linked deploy plan sha256 $LPLANH is not DEPLOY_PLAN_SHA"
LSNAP="$(jq -er .layer_snapshot data/semantic/databricks/snapshot.json < /dev/null)" \
  || stop "linked snapshot"
[ "$LSNAP" = "$DSNAP" ] || stop "linked snapshot $LSNAP is not arm D hash $DSNAP"
step "data links to MAIN_DATA, deploy plan sha256 $LPLANH, linked snapshot matches arm D hash"
GREF="$(jq -er .parts.genie_space semantic/databricks/snapshot.json < /dev/null)" || stop "genie ref"
# The two genie files are removed first, so a failed export never matches a
# stale one (sem1). The space id comes only from PHARMA_GENIE_SPACE_ID through
# MAIN_ENV, and nothing here prints it. It logs only the two part hashes.
rm -f "$D/genie-live.json" "$D/genie-live.snapshot.json" || stop "remove the old genie files"
"${E[@]}" "$T" 300 uv run pharma-dbx genie-export --profile "$DBX_PROFILE" --out "$D/genie-live.json" \
  < /dev/null || stop "genie export exit $?"
"${E[@]}" "$T" 300 uv run pharma-dbx snapshot --dir data/semantic/databricks \
  --serialized-space "$D/genie-live.json" > "$D/genie-live.snapshot.json" < /dev/null \
  || stop "genie hash exit $?"
GLIVE="$(jq -er .parts.genie_space "$D/genie-live.snapshot.json" < /dev/null)" || stop "genie live part"
[ "$GLIVE" = "$GREF" ] || stop "live Genie space is not RUN_SHA's, live $GLIVE, ref $GREF, no-match"
[ "$(jq -er .layer_snapshot "$D/genie-live.snapshot.json" < /dev/null)" = "$DSNAP" ] \
  || stop "live arm D hash no-match"
step "live Genie part $GLIVE, ref $GREF, match"
"${E[@]}" "$T" 300 uv run pharma-eval gateway-check < /dev/null || stop "gateway-check exit $?"
step "gateway-check ok"
if [ "$MULTI" = yes ]; then
  S=(uv run pharma-eval schedule --batch "$BATCH" --arms W D N --seed "$SEED" ${SEL[@]+"${SEL[@]}"})
  "${E[@]}" "$T" 300 "${S[@]}" --replicates "$BLOCKS" > "$D/order-all.txt" < /dev/null || stop "schedule"
  for ((k = 1; k <= BLOCKS; k++)); do
    "${E[@]}" "$T" 300 "${S[@]}" --replicates "$k" > "$D/order-$k.txt" < /dev/null || stop "schedule $k"
    [ "$(wc -l < "$D/order-$k.txt" | tr -d ' ')" -eq "$((PLANNED * k))" ] || stop "order count, block $k"
    head -n "$((PLANNED * k))" "$D/order-all.txt" | cmp -s - "$D/order-$k.txt" \
      || stop "order differs, block $k"
  done
  step "order check ok for $BLOCKS blocks"
fi
