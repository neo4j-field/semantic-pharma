#!/usr/bin/env bash
# One benchmark phase, P0, P1, MB1 or B1, from doq's plan rev 26.
#
# Run it from the root of a clean run tree whose HEAD is RUN_SHA, after
# databricks-layer-deploy.sh has linked data to MAIN_DATA:
#   PHASE=P0 SCRATCH=<dir outside the tree> MAIN_ENV=<main .env> \
#   MAIN_DATA=<main data/, absolute> DEPLOY_PLAN_SHA=<64 hex> \
#   DBX_PROFILE=<profile> RUN_SHA=<40 hex> GATEWAY_CHECK_USD=<usd> \
#   AURA1_DB_ID=<id> scripts/runs/benchmark-phase.sh < /dev/null
# P1 needs NREF, and only a fresh start that resets needs AURA1_DB_ID.
# A resume of MB1 or B1 sets START_BLOCK. An optional CAP_USD, such as 50 or
# 12.5, replaces the phase's per-block cap in benchmark-checks.sh, up or down.
# Every step logs one line to $SCRATCH/$PHASE/log.txt. A STOP line exits 1.
# A check before the start line prints to stderr and logs nothing. It exits 1
# for a bad input or tree, such as HEAD not RUN_SHA or a fresh start with a
# cap.txt left in $SCRATCH/$PHASE, and 2 when the start tag gate fails, the
# tag START_TAG in benchmark-checks.sh is missing or not on RUN_SHA, or for a
# bad CAP_USD.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
bad() { echo "benchmark-phase.sh: $*. Nothing was logged." >&2; exit 1; }
gate() { echo "benchmark-phase.sh: $*. Nothing was logged." >&2; exit 2; }
: "${SCRATCH:?}" "${PHASE:?}" "${RUN_SHA:?}" "${MAIN_ENV:?}" "${MAIN_DATA:?}" "${DEPLOY_PLAN_SHA:?}"
: "${DBX_PROFILE:?}" "${GATEWAY_CHECK_USD:?}"
[ -z "${CERT+x}" ] || bad "CERT is not an input, the script takes it from the run venv"
[ -z "${WATCHER+x}" ] || bad "WATCHER is not an input, the script uses scripts/runs/benchmark-spend-stop.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || bad "script folder"
[ "$HERE" = "$(pwd -P)/scripts/runs" ] || bad "run scripts/runs/benchmark-phase.sh from the run tree root"
WATCHER="$HERE/benchmark-spend-stop.sh"
[ -x "$WATCHER" ] || bad "no watcher at $WATCHER"
# benchmark-checks.sh holds clean, so these checks run here, before a changed
# benchmark-checks.sh could run.
[[ $RUN_SHA =~ ^[0123456789abcdef]{40}$ ]] || bad "RUN_SHA is not 40 lowercase hex"
[ "$(git --no-pager rev-parse HEAD < /dev/null)" = "$RUN_SHA" ] || bad "HEAD is not RUN_SHA $RUN_SHA"
ST="$(git --no-pager status --porcelain --untracked-files=all -- scripts/runs < /dev/null)" \
  || bad "git status failed on scripts/runs"
[ -z "$ST" ] || bad "scripts/runs is not clean at RUN_SHA"
[[ $MAIN_DATA == /* ]] || bad "MAIN_DATA is not an absolute path"
[ -L data ] || bad "data is not a link, run databricks-layer-deploy.sh first"
[ "$(readlink data)" = "$MAIN_DATA" ] || bad "data does not link to MAIN_DATA"
[ -f data/semantic/databricks/deploy_plan.json ] || bad "data/semantic/databricks does not resolve"
[[ $DEPLOY_PLAN_SHA =~ ^[0123456789abcdef]{64}$ ]] || bad "DEPLOY_PLAN_SHA is not 64 lowercase hex"
# shellcheck source=benchmark-checks.sh
source "$HERE/benchmark-checks.sh" || bad "benchmark-checks.sh"
[ -n "${START_TAG:-}" ] || gate "benchmark-checks.sh sets no START_TAG"
TAGC="$(git --no-pager rev-parse --verify -q "refs/tags/$START_TAG^{commit}" < /dev/null)" \
  || gate "no tag $START_TAG"
[ "$TAGC" = "$RUN_SHA" ] || gate "tag $START_TAG is not RUN_SHA"
# CAP_USD is read once, after the tag gate and before SCRATCH is made, and
# unset, so no uv call, watcher or agent sees it (sem1). Unset or empty keeps
# the phase's cap. A set value is a decimal above 0 with at most 2 places, so
# 0, 0.0 and 0.00 are refused (plan rev 24).
CAP_IN="${CAP_USD:-}"
unset CAP_USD
if [ -n "$CAP_IN" ]; then
  [[ $CAP_IN =~ ^[0123456789]+(\.[0123456789]{1,2})?$ ]] \
    && awk -v c="$CAP_IN" 'BEGIN { exit !(c > 0) }' < /dev/null \
    || gate "CAP_USD is not a positive dollar amount with at most 2 decimal places"
fi

inputs
if [ -n "$CAP_IN" ]; then CAP="$CAP_IN"; CAP_SRC=CAP_USD; else CAP_SRC=default; fi
printf 'cap_usd=%s source=%s start_block=%s\n' "$CAP" "$CAP_SRC" "$START" >> "$D/cap.txt" || stop "cap file"
step "cap_usd=$CAP source=$CAP_SRC start_block=$START"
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
# DSNAP comes from the committed snapshot. The linked compile must be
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
# The linked files must hash to the arm D hash, not only record it.
"${E[@]}" "$T" 300 uv run pharma-dbx snapshot --dir data/semantic/databricks \
  > "$D/linked.snapshot.json" < /dev/null || stop "linked hash exit $?"
[ "$(jq -er .layer_snapshot "$D/linked.snapshot.json" < /dev/null)" = "$DSNAP" ] \
  || stop "linked files do not hash to arm D hash $DSNAP"
# The genie files are removed first, so a failed export never matches a stale
# one (sem1). The space id comes only from PHARMA_GENIE_SPACE_ID through
# MAIN_ENV, and nothing here prints it. The server stores the space in its own
# form, so genie-check compares content, not a hash. genie-check.out holds JSON
# paths only, never values.
rm -f "$D/genie-live.json" "$D/genie-check.out" || stop "remove the old genie files"
"${E[@]}" "$T" 300 uv run pharma-dbx genie-export --profile "$DBX_PROFILE" --out "$D/genie-live.json" \
  > "$D/genie-export.out" 2>&1 < /dev/null || stop "genie export exit $?"
"${E[@]}" "$T" 300 uv run pharma-dbx genie-check --dir data/semantic/databricks \
  --live "$D/genie-live.json" > "$D/genie-check.out" 2>&1 < /dev/null \
  || stop "live Genie space is not RUN_SHA's, genie-check exit $?"
step "linked files hash to arm D hash, live Genie content matches the linked compile"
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

# Each block, START to BLOCKS. P0 and P1 have one block.
for ((K = START; K <= BLOCKS; K++)); do
  step "block $K of $BLOCKS starts"
  if [ "$RESET" = yes ] && [ "$RESUME" = no ] && [ "$K" -eq 1 ]; then
    : "${AURA1_DB_ID:?}"
    clean "before reset"
    rrc=0
    OUT="$("${E[@]}" "$T" 1800 uv run pharma-neo reset --expect-db-id "$AURA1_DB_ID" \
      --out "$D/b1-n-before.cypher" < /dev/null)" || rrc=$?
    if [ "$rrc" -ne 0 ]; then
      printf '%s\n' "$OUT" >> "$LOG"
      stop "reset exit $rrc, instance 1 may be wiped or partial, tell sem1 and fab2"
    fi
    L="$(grep -m 1 '^reset: ' <<< "$OUT")" || stop "no reset identity line"
    step "$L"
  else
    clean "block $K start"
    if [ "$MULTI" = yes ] && [ "$K" -gt "$START" ]; then in_check "block $K start"; fi
    OUT="$("${E[@]}" "$T" 900 uv run pharma-neo snapshot --out "$D/b$K-n-before.cypher" \
      < /dev/null)" || stop "before snapshot exit $?, block $K"
  fi
  read -r NSNAP _ <<< "$(tail -n 1 <<< "$OUT")"
  [[ $NSNAP =~ ^[0123456789abcdef]{64}$ ]] || stop "arm N hash is not 64 lowercase hex, block $K"
  NSNAP="sha256:$NSNAP"
  if [ -n "$NREF" ]; then
    [ "$NSNAP" = "$NREF" ] || stop "arm N hash $NSNAP is not $NREF, block $K, $NEW"
  else
    NREF="$NSNAP"
    if [ "$MULTI" = yes ]; then printf '%s\n' "$NREF" > "$NREF_FILE" || exit 1; fi
  fi
  if [ "$NSNAP" = "$B1S_NREF" ]; then B1S_MATCH=yes; else B1S_MATCH=no; fi
  step "block $K arm N hash $NSNAP, reference $NREF, equals B1S reference: $B1S_MATCH"
  if [ "$PHASE" = B1 ] && [ -s "$SCRATCH/MB1/nref.sha256" ]; then
    if [ "$NSNAP" = "$(cat "$SCRATCH/MB1/nref.sha256")" ]; then MB=yes; else MB=no; fi
    step "block $K arm N hash equals MB1 reference: $MB"
  fi
  "${E[@]}" "$T" 900 uv run pharma-neo check < /dev/null || stop "neo check exit $?, block $K"
  step "neo check ok, block $K"
  SPENT=0
  if [ -s "$R/runs.jsonl" ]; then
    SPENT="$(jq -s 'map(.cost_usd // 0) | add // 0' "$R/runs.jsonl" < /dev/null)" || stop "spend so far"
  fi
  CAP_TOTAL="$(awk -v s="$SPENT" -v c="$CAP" 'BEGIN { printf "%.4f", s + c }' < /dev/null)"
  step "block $K spend so far $SPENT, watcher cap $CAP_TOTAL"
  # The watcher's spend also counts wall time, HOURLY_USD per hour (default
  # $3.36/h) since START_EPOCH, toward this block's CAP_TOTAL (fab1's N3).
  rc=0
  "${E[@]}" RUNS_FILE="$R/runs.jsonl" MAX_RUNS=999 SPEND_CAP="$CAP_TOTAL" \
    START_EPOCH="$(date +%s)" EXTRA_USD="$GATEWAY_CHECK_USD" \
    LOG_FILE="$D/b$K-watch.log" CHILD_OUT="$D/b$K-run.out" \
    "$T" -k 300 "$TIMEOUT" "$WATCHER" -- \
    /usr/bin/env DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib \
    .venv/bin/pharma-eval run --batch "$BATCH" --arms W D N ${SEL[@]+"${SEL[@]}"} \
    --replicates "$K" --seed "$SEED" --layer-snapshot "D=$DSNAP" --layer-snapshot "N=$NSNAP" \
    < /dev/null || rc=$?
  step "block $K run exit $rc"
  OUT="$("${E[@]}" "$T" 900 uv run pharma-neo snapshot --out "$D/b$K-n-after.cypher" \
    < /dev/null)" || stop "after snapshot exit $?, block $K"
  read -r NAFTER _ <<< "$(tail -n 1 <<< "$OUT")"
  [[ $NAFTER =~ ^[0123456789abcdef]{64}$ ]] || stop "after hash is not 64 lowercase hex, block $K"
  NAFTER="sha256:$NAFTER"
  [ "$NAFTER" = "$NSNAP" ] || stop "arm N after hash $NAFTER is not $NSNAP, block $K"
  step "block $K after hash matches"
  [ "$rc" -eq 0 ] || stop "run exit $rc, block $K"
  RE="_r${K}\$"
  INFRA="$(jq -rs --arg re "$RE" \
    'map(select((.run_id | test($re)) and .infra_error != null)) | length' "$R/runs.jsonl" \
    < /dev/null)" || stop "infra count"
  step "block $K infra attempts $INFRA of $PLANNED runs"
  [ $((INFRA * 10)) -le "$PLANNED" ] || stop "infra attempts $INFRA exceed 10% of $PLANNED, block $K"
  FIN="$(jq -rs --arg re "$RE" 'group_by(.run_id) | map(last)
    | map(select((.run_id | test($re)) and .infra_error == null)) | length' "$R/runs.jsonl" \
    < /dev/null)" || stop "finished count"
  [ "$FIN" -eq "$PLANNED" ] || stop "block $K finished $FIN of $PLANNED runs"
  step "block $K finished $FIN runs"
  todo() { G="$R/grades.jsonl"; [ -e "$G" ] || G=/dev/null
    jq -rs --slurpfile g "$G" '
      ($g | map(.run_id)) as $done
      | group_by(.run_id) | map(last)
      | map(select(.infra_error == null and .stop_reason != "context_too_long") | .run_id)
      | map(select(. as $id | $done | index($id) | not)) | .[]' "$R/runs.jsonl" > "$D/b$K-todo.txt" \
      < /dev/null || stop "grade list"
    wc -l < "$D/b$K-todo.txt" | tr -d ' '; }
  N="$(todo)"; FIRST="$(head -n 1 "$D/b$K-todo.txt")"
  [ "$N" -ge 1 ] || stop "no run to grade, block $K"
  step "block $K runs to grade $N"
  if [ "$MULTI" = yes ]; then in_check "block $K before grade"; fi
  "${E[@]}" "$T" 900 uv run pharma-score grade --results-dir "$R" "${KEYS[@]}" \
    --run-id "$FIRST" --max-calls 1 < /dev/null || stop "grade first exit $?, block $K"
  jq -e --arg id "$FIRST" 'select(.run_id == $id)' "$R/grades.jsonl" > /dev/null < /dev/null \
    || stop "no row for $FIRST"
  if [ "$N" -gt 1 ]; then
    "${E[@]}" "$T" 3600 uv run pharma-score grade --results-dir "$R" "${KEYS[@]}" \
      --max-calls "$((N - 1))" < /dev/null || stop "grade rest exit $?, block $K"
  fi
  [ "$(todo)" -eq 0 ] || stop "runs still need a grade, block $K"
  step "block $K graded $N runs, none left"
  "${E[@]}" "$T" 300 uv run pharma-score audit --results-dir "$R" < /dev/null || stop "audit exit $?"
  step "block $K audit"
  if [ "$MULTI" = yes ]; then in_check "block $K before scores"; fi
  "${E[@]}" "$T" 300 uv run pharma-score scores --results-dir "$R" "${KEYS[@]}" < /dev/null \
    || stop "scores exit $?, block $K"
  step "block $K scores"
  jq -es --arg d "$DSNAP" --arg n "$NREF" --argjson want "$((PLANNED * K))" '
    group_by(.run_id) | map(last) | map(select(.infra_error == null)) as $r
    | ($r | length) == $want
      and ($r | map(.manifest_hash) | all(type == "string" and test("^[0123456789abcdef]{64}$")))
      and ($r | map(.manifest_hash) | unique | length) == 1
      and (["D", "N", "W"] | all(. as $a | $r | any(.arm == $a)))
      and ($r | map(select(.arm == "D") | .layer_snapshot) | all(. == $d))
      and ($r | map(select(.arm == "N") | .layer_snapshot) | all(. == $n))' "$R/runs.jsonl" \
    > /dev/null < /dev/null || stop "run hashes do not match the references, block $K"
  step "block $K hashes match"
  if [ "$PHASE" = MB1 ] || [ "$PHASE" = B1 ]; then
    "${E[@]}" "$T" 300 uv run pharma-score holdout-audit --results-dir "$R" "${KEYS[@]}" \
      --before-report > "$D/b$K-holdout_audit.txt" < /dev/null || stop "holdout audit exit $?, block $K"
    step "block $K holdout audit ok, output in b$K-holdout_audit.txt"
  fi
  SPENT_NOW="$(jq -s 'map(.cost_usd // 0) | add // 0' "$R/runs.jsonl" < /dev/null)" || stop "spend"
  awk -v s="$SPENT_NOW" -v c="$CAP_TOTAL" 'BEGIN { exit !(s < c) }' < /dev/null \
    || stop "spend $SPENT_NOW reached the cap $CAP_TOTAL, block $K"
  CTL="$(jq -rs --arg re "$RE" 'group_by(.run_id) | map(last)
    | map(select((.run_id | test($re)) and .stop_reason == "context_too_long")) | length' \
    "$R/runs.jsonl" < /dev/null)" || stop "context count"
  step "block $K spend $SPENT_NOW, context_too_long runs $CTL"
  if [ "$MULTI" = yes ]; then touch "$D/block-$K.done" || exit 1; fi
  step "block $K go rules pass"
done
"${E[@]}" "$T" 300 uv run pharma-score report --results-dir "$R" < /dev/null || stop "report exit $?"
step "report"
if [ "$PHASE" = MB1 ] || [ "$PHASE" = B1 ]; then
  "${E[@]}" "$T" 300 uv run pharma-score holdout-audit --results-dir "$R" "${KEYS[@]}" \
    > "$D/final-holdout_audit.txt" < /dev/null || stop "holdout audit exit $? after report"
  step "final holdout audit ok, output in final-holdout_audit.txt"
fi
step "done"
