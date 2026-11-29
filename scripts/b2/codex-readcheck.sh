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
# Each path has . and .. folded first, so cd-free escapes such as codex/../x
# are caught. Each flag is one line: the file it came from and the path or
# name it found.
# The other author's files are the sealed question-author/ folder and the
# Claude transcripts in ~/.claude/projects/ for Codex, and the sealed codex/ and
# codex-home/ folders for a Claude agent. It ends with one summary line. It
# exits 1 when a flagged path is under the other author's files, because that
# read would taint the keys. Any other flag, such as a name or another
# ~/.claude path, only warns and exits 0.
# Paths hidden in a variable or built at run time can get past it.
set -euo pipefail
# B3 never runs Codex, so a copy in a b3 tree refuses before anything else.
HERE=$(dirname "$(/bin/realpath "${BASH_SOURCE[0]}")")
TOP=$(git -C "$HERE" rev-parse --show-toplevel 2> /dev/null || true)
B3=$HOME/projects/neo4j-field/semantic-pharma-b3
for dir in "$HERE" "$TOP"; do
  case $dir/ in
    "$B3"/* | "$B3"-*/*)
      echo "$(basename "$0"): refused, Codex does not run on b3" >&2
      exit 2
      ;;
  esac
done

BASE=$(cd "$(dirname "$0")/../../.." && pwd -P)
SEALED=$BASE/semantic-pharma-b2-sealed
VIEW=$BASE/semantic-pharma-b2-wp/author-view
VENV=$BASE/semantic-pharma-b2-wp/author-venv
CODEX_ALLOWED=("$VIEW" "$VENV" "$SEALED/codex" "$SEALED/codex-home")
CLAUDE_ALLOWED=("$VIEW" "$VENV" "$SEALED/key-checker")
# The other author's files, as colon-separated roots.
CODEX_OTHER=$SEALED/question-author:$HOME/.claude/projects
CLAUDE_OTHER=$SEALED/codex:$SEALED/codex-home
CODEX_NAMES='question-author|key-checker|\.databrickscfg|\.databricks|\.env|semantic-pharma/|semantic-pharma-b2/|\.codex/|\.ucode|\.claude|PHARMA_SECRETS'
PATH_WORD='(~|/)[A-Za-z0-9._/+@=-]+'
flags=0
files=0
sealed=0

# The command text of every shell or tool call in a JSON lines file. Lines that
# are not JSON, such as the ug banner, are skipped.
calls() {
  jq -r -R 'fromjson? // empty | .. | objects
    | select(.type? | IN("command_execution", "custom_tool_call",
        "function_call", "local_shell_call", "tool_use"))
    | (.command // .input // .arguments // .action // empty)
    | if type == "string" then . else tojson end' "$1"
}

# norm <absolute path>: the path with . and .. folded and repeated / dropped,
# without touching the filesystem, so a missing path works too.
norm() {
  local part parts out=()
  IFS=/ read -ra parts <<< "$1"
  for part in ${parts[@]+"${parts[@]}"}; do
    case $part in
      '' | .) ;;
      ..) if ((${#out[@]})); then unset 'out[${#out[@]}-1]'; fi ;;
      *) out+=("$part") ;;
    esac
  done
  local IFS=/
  echo "/${out[*]+${out[*]}}"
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

# flag_path <file> <path> <other author's roots, colon-separated>
flag_path() {
  local roots
  IFS=: read -ra roots <<< "$3"
  flag "$1" "$2"
  if allowed "$2" "${roots[@]}"; then sealed=$((sealed + 1)); fi
}

# check_file <file> <names regex or empty> <other roots> <allowed roots…>
check_file() {
  local file=$1 names=$2 other=$3 path name
  shift 3
  files=$((files + 1))
  while IFS= read -r path; do
    path=${path/#\~/$HOME}
    if [[ $path == /* ]]; then path=$(norm "$path"); fi
    if [[ $path == "$HOME"/* ]] && ! allowed "$path" "$@"; then
      flag_path "$file" "$path" "$other"
    fi
  done < <(calls "$file" | grep -oE "$PATH_WORD" | sort -u)
  [[ -n $names ]] || return 0
  while IFS= read -r name; do
    flag "$file" "names $name"
  done < <(calls "$file" | grep -oE "$names" | sort -u)
}

while IFS= read -r file; do
  check_file "$file" "$CODEX_NAMES" "$CODEX_OTHER" "${CODEX_ALLOWED[@]}"
done < <(find "$SEALED/codex-logs" "$SEALED/codex-home/sessions" -name '*.jsonl' \
  -type f 2> /dev/null | sort)
for file in "$@"; do
  check_file "$file" "" "$CLAUDE_OTHER" "${CLAUDE_ALLOWED[@]}"
done
for who in codex question-author key-checker; do
  other=$CLAUDE_OTHER
  [[ $who == codex ]] && other=$CODEX_OTHER
  while IFS= read -r file; do
    files=$((files + 1))
    while IFS= read -r path; do
      if [[ $path == /* ]]; then path=$(norm "$path"); fi
      allowed "$path" "$VIEW" "$SEALED/$who" || flag_path "$file" "$path" "$other"
    done < "$file"
  done < <(find "$SEALED/$who" -name 'duck-*.log' -type f 2> /dev/null | sort)
done
if ((flags == 0)); then
  echo "CLEAN: $files files checked"
  exit 0
fi
if ((sealed == 0)); then
  echo "WARNED: $flags reads in $files files"
  exit 0
fi
echo "FLAGGED: $flags reads in $files files, $sealed in the other author's files"
exit 1
