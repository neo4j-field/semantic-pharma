#!/usr/bin/env bash
# Run Codex once for the GPT author or key checker. It is the lead's only way
# to run Codex, and the one command the lead runs with no timeout wrapper.
#
#   codex-run.sh <author|revise|key|rekey> <brief-file> [folder]
#
# BASE is the folder that holds the lead tree, found from this script's path.
# The brief must be a file in the sealed briefs/ folder, and it names one run.
# The folder, by default the sealed codex/ folder, must resolve under it.
#
# Before the run the script checks the pinned ug and Codex versions, the
# managed Codex config, the question validator, the budget and Databricks auth.
# It then runs `ug codex exec` under `timeout -k 60`, 7200 s for author and
# 3600 s for the rest, with a clean CODEX_HOME in the sealed area. The event log
# goes to codex-logs/<task>-<stamp>.jsonl and starts with a version line. The
# final message goes to <folder>/final-<task>-<stamp>.md. After a run that
# exits 0 the question validator checks the folder, and its output goes beside
# the event log. After every run the script kills any process left with its
# working folder under the sealed codex/ folder, such as a command Codex started
# in the background, and logs the pids to the watcher log. It never kills
# itself or its parent, so a lead shell working in codex/ survives.
#
# Budget: codex-budget.tsv holds one row per attempt: stamp, task, exit code,
# brief and event log. A run is one brief. Each task may use LIMIT runs, and
# each run gets 2 attempts, so a retry uses no extra run. A brief that already
# succeeded, or already has 2 attempts, is refused.
#
# Exit codes, printed with the paths on one line and never with any text:
#   0   success: Codex exited 0, the final message is not empty and the
#       validator passed
#   2   refused before the run: bad input, version, managed config or validator
#   3   refused by the budget
#   4   Codex exited 0 with an empty final message
#   5   infra stop: `ug auth-token` failed or took over 120 s, before the run
#       or on the recheck after a run that exited with neither 0 nor 124. The
#       version checks have the same 120 s limit. No attempt is used and
#       no budget row is written. A line goes to the watcher log, the lead
#       copies it into blocked.md, and the Claude fallback never starts.
#   6   the validator failed on the outputs
#   124 timeout; any other code is Codex's own
set -euo pipefail

BASE=$(cd "$(dirname "$0")/../../.." && pwd -P)
LEAD=$BASE/semantic-pharma-b2
SEALED=$BASE/semantic-pharma-b2-sealed
ROOT=$SEALED/codex
LOGS=$SEALED/codex-logs
BUDGET=$SEALED/codex-budget.tsv
VIEW=$BASE/semantic-pharma-b2-wp/author-view
VENV_PYTHON=$BASE/semantic-pharma-b2-wp/author-venv/bin/python
VALIDATOR=$VIEW/scripts/b2/check_questions.py
UG=/Users/ryanknight/.local/bin/ug
CODEX=/opt/homebrew/bin/codex
TIMEOUT=/opt/homebrew/bin/timeout
UG_VERSION=0.1.0+161.gf26daf3
CODEX_VERSION="codex-cli 0.172.0"
MANAGED=/etc/codex/managed_config.toml
MODEL=gpt-6.2-sol
EFFORT=high
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:/Users/ryanknight/.local/bin

refuse() { echo "codex-run refused: $2" >&2; exit "$1"; }

# Log one line to the lead's watcher log.
watch_log() {
  mkdir -p "$LEAD/runs-local/b2"
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) codex-run $task: $1" >> "$LEAD/runs-local/b2/watcher.log"
}

# An infra stop: auth failed or timed out. It writes no budget row.
infra_stop() {
  watch_log "ug auth-token $1, an infra stop; no attempt used. The operator renews Databricks auth, then the lead runs it again."
  echo "codex $task exit=5 infra stop: auth $1; logged to watcher.log"
  exit 5
}

# Check Databricks auth, with a 120 s limit. Exit 124 is a timeout.
auth_check() {
  local code=0
  "$TIMEOUT" 120 "$UG" auth-token > /dev/null 2>&1 < /dev/null || code=$?
  (( code == 0 )) && return 0
  (( code == 124 )) && infra_stop "timed out $1"
  infra_stop "failed $1"
}

# The pids of processes whose working folder is under the sealed codex/ folder.
leftovers() {
  # This runs in a subshell, so cd / keeps lsof, awk and sort out of codex/.
  cd /
  { lsof -d cwd -Fpn 2> /dev/null < /dev/null || true; } |
    awk -v root="$ROOT" -v self="$$" -v parent="$PPID" '
    /^p/ { pid = substr($0, 2) }
    /^n/ { n = substr($0, 2)
           if ((n == root || index(n, root "/") == 1) && pid != self && pid != parent) print pid }' |
    sort -u
}

kill_leftovers() {
  local pid pids=()
  while IFS= read -r pid; do
    pids+=("$pid")
  done < <(leftovers)
  (( ${#pids[@]} > 0 )) || return 0
  kill -TERM "${pids[@]}" 2> /dev/null || true
  sleep 2
  kill -KILL "${pids[@]}" 2> /dev/null || true
  watch_log "killed leftover processes with a working folder under $ROOT: ${pids[*]}"
}

task=${1:-}
brief_arg=${2:-}
dir_arg=${3:-$ROOT}
case $task in
  author) limit=1 secs=7200 ;;
  revise) limit=4 secs=3600 ;;
  key) limit=2 secs=3600 ;;
  rekey) limit=3 secs=3600 ;;
  *) refuse 2 "task must be author, revise, key or rekey" ;;
esac
[[ -n $brief_arg && -s $brief_arg ]] || refuse 2 "the brief file is missing or empty"
[[ -d $dir_arg ]] || refuse 2 "the folder does not exist"
dir=$(cd "$dir_arg" && pwd -P)
brief=$(cd "$(dirname "$brief_arg")" && pwd -P)/$(basename "$brief_arg")
[[ $dir == "$ROOT" || $dir == "$ROOT"/* ]] || refuse 2 "the folder must be under $ROOT"
[[ $brief == "$SEALED"/briefs/* ]] || refuse 2 "the brief must be in $SEALED/briefs"

ug_version=$("$TIMEOUT" 120 "$UG" --version < /dev/null) ||
  refuse 2 "ug --version failed or timed out"
codex_version=$("$TIMEOUT" 120 "$CODEX" --version < /dev/null) ||
  refuse 2 "codex --version failed or timed out"
[[ $ug_version == "$UG_VERSION" ]] || refuse 2 "ug is $ug_version, not $UG_VERSION"
[[ $codex_version == "$CODEX_VERSION" ]] || refuse 2 "Codex is $codex_version, not $CODEX_VERSION"
if [[ -e $MANAGED ]] && grep -qE '^[[:space:]]*(\[+[[:space:]]*)?"?(hooks|mcp_servers|plugins|notify)([^[:alnum:]_]|$)' "$MANAGED"; then
  refuse 2 "the managed Codex config defines hooks, MCP servers, plugins or notify"
fi
[[ -x $VENV_PYTHON && -s $VALIDATOR ]] || refuse 2 "the author venv or the question validator is missing"

mkdir -p "$LOGS" "$SEALED/codex-home"
touch "$BUDGET"
attempts=$(awk -F'\t' -v b="$brief" '$4 == b' "$BUDGET" | wc -l)
passed=$(awk -F'\t' -v b="$brief" '$4 == b && $3 == 0' "$BUDGET" | wc -l)
runs=$(awk -F'\t' -v t="$task" '$2 == t { print $4 }' "$BUDGET" | sort -u | wc -l)
(( passed == 0 )) || refuse 3 "this brief already succeeded; write a new brief for a new run"
(( attempts < 2 )) || refuse 3 "this brief already had 2 attempts"
(( attempts > 0 || runs < limit )) || refuse 3 "the $task budget of $limit runs is spent"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
log=$LOGS/$task-$stamp.jsonl
final=$dir/final-$task-$stamp.md

auth_check "before the run"

export CODEX_HOME=$SEALED/codex-home PYTHONDONTWRITEBYTECODE=1
echo "# ug $ug_version, $codex_version, task $task, model $MODEL, effort $EFFORT" > "$log"
set +e
"$TIMEOUT" -k 60 "$secs" "$UG" codex exec --json --skip-git-repo-check \
  --sandbox workspace-write -c approval_policy='"never"' \
  -c sandbox_workspace_write.network_access=false \
  --disable hooks --disable plugins --disable memories \
  -m "$MODEL" -c "model_reasoning_effort=\"$EFFORT\"" \
  -C "$dir" -o "$final" - < "$brief" >> "$log" 2> "$log.stderr"
rc=$?
set -e
kill_leftovers
if (( rc != 0 && rc != 124 )); then
  auth_check "after a run that exited $rc"
fi
if (( rc == 0 )) && [[ ! -s $final ]]; then
  rc=4
fi
if (( rc == 0 )) && ! "$TIMEOUT" 300 "$VENV_PYTHON" "$VALIDATOR" "$dir" > "$log.check" 2>&1 < /dev/null; then
  rc=6
fi
printf '%s\t%s\t%s\t%s\t%s\n' "$stamp" "$task" "$rc" "$brief" "$log" >> "$BUDGET"
echo "codex $task exit=$rc log=$log final=$final"
exit "$rc"
