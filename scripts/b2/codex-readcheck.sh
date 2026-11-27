#!/usr/bin/env bash
# Check what the Codex and Claude question agents read. It prints only paths,
# never question text, so the lead runs it instead of grepping the logs.
#
#   codex-readcheck.sh                      check Codex
#   codex-readcheck.sh <transcript.jsonl>…  also check Claude key checker runs
#
# With no argument it reads every Codex event log in codex-logs/ and every
# session transcript under codex-home/sessions/, because the event log can miss
# command events. From each shell or tool call it takes the path words and
# flags:
#
# - a path under the home folder outside the agent's allow list. Codex may use
#   the author view, the author venv, the sealed codex/ folder and codex-home/.
#   A Claude key checker may use the author view, the author venv and the
#   sealed key-checker/ folder. So a Codex read under the Claude author's folder
#   and a Claude checker read under the Codex author's folder are both flagged.
# - a Codex command that names another agent's folder, a secret or config
#   folder, or the main or lead tree, even as a relative path.
# - a duck.py read log line outside the author view and the caller's folder.
#   It finds every duck-*.log under each sealed folder, in subfolders too.
#
# Each flag is one line: the file it came from and the path or name it found.
# It ends with one summary line and exits 0 when nothing is flagged, else 1.
# Paths hidden in a variable or built at run time can get past it.
set -euo pipefail

BASE=$(cd "$(dirname "$0")/../../.." && pwd -P)
SEALED=$BASE/semantic-pharma-b2-sealed
VIEW=$BASE/semantic-pharma-b2-wp/author-view
VENV=$BASE/semantic-pharma-b2-wp/author-venv
CODEX_ALLOWED=("$VIEW" "$VENV" "$SEALED/codex" "$SEALED/codex-home")
CLAUDE_ALLOWED=("$VIEW" "$VENV" "$SEALED/key-checker")
CODEX_NAMES='question-author|key-checker|\.databrickscfg|\.databricks|\.env|semantic-pharma/|semantic-pharma-b2/|\.codex/|\.ucode|\.claude|PHARMA_SECRETS'
PATH_WORD='(~|/)[A-Za-z0-9._/+@=-]+'
flags=0
files=0

# The command text of every shell or tool call in a JSON lines file. Lines that
# are not JSON, such as the ug banner, are skipped.
calls() {
  jq -r -R 'fromjson? // empty | .. | objects
    | select(.type? | IN("command_execution", "custom_tool_call",
        "function_call", "local_shell_call", "tool_use"))
    | (.command // .input // .arguments // .action // empty)
    | if type == "string" then . else tojson end' "$1"
}

allowed() {
  local path=$1
  shift
  local root
  for root in "$@"; do
    [[ $path == "$root" || $path == "$root"/* ]] && return 0
  done
  return 1
}

flag() {
  echo "FLAG $1: $2"
  flags=$((flags + 1))
}

# check_file <file> <names regex or empty> <allowed roots…>
check_file() {
  local file=$1 names=$2 path name
  shift 2
  files=$((files + 1))
  while IFS= read -r path; do
    path=${path/#\~/$HOME}
    if [[ $path == "$HOME"/* ]] && ! allowed "$path" "$@"; then
      flag "$file" "$path"
    fi
  done < <(calls "$file" | grep -oE "$PATH_WORD" | sort -u)
  [[ -n $names ]] || return 0
  while IFS= read -r name; do
    flag "$file" "names $name"
  done < <(calls "$file" | grep -oE "$names" | sort -u)
}

while IFS= read -r file; do
  check_file "$file" "$CODEX_NAMES" "${CODEX_ALLOWED[@]}"
done < <(find "$SEALED/codex-logs" "$SEALED/codex-home/sessions" -name '*.jsonl' \
  -type f 2> /dev/null | sort)
for file in "$@"; do
  check_file "$file" "" "${CLAUDE_ALLOWED[@]}"
done
for who in codex question-author key-checker; do
  while IFS= read -r file; do
    files=$((files + 1))
    while IFS= read -r path; do
      allowed "$path" "$VIEW" "$SEALED/$who" || flag "$file" "$path"
    done < "$file"
  done < <(find "$SEALED/$who" -name 'duck-*.log' -type f 2> /dev/null | sort)
done
if ((flags == 0)); then
  echo "CLEAN: $files files checked"
  exit 0
fi
echo "FLAGGED: $flags reads in $files files"
exit 1
