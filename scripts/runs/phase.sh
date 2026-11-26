#!/usr/bin/env bash
# One benchmark phase, P0, P1, MB1 or B1, from doq's plan rev 16.
#
# Run it from the root of a clean run tree whose HEAD is RUN_SHA:
#   PHASE=P0 SCRATCH=<dir outside the tree> MAIN_ENV=<main .env> \
#   RUN_SHA=<40 hex> GATEWAY_CHECK_USD=<usd> AURA1_DB_ID=<id> \
#   scripts/runs/phase.sh < /dev/null
# P1 needs NREF, and only a fresh start that resets needs AURA1_DB_ID.
# A resume of MB1 or B1 sets START_BLOCK.
# Every step logs one line to $SCRATCH/$PHASE/log.txt. A STOP line exits 1.
# A check before the start line prints to stderr and logs nothing.
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
bad() { echo "phase.sh: $*. Nothing was logged." >&2; exit 1; }
: "${SCRATCH:?}" "${PHASE:?}" "${RUN_SHA:?}" "${MAIN_ENV:?}" "${GATEWAY_CHECK_USD:?}"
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
# shellcheck source=lib.sh
source "$HERE/lib.sh" || bad "lib.sh"

inputs
clean "script start"
step "inputs ok"
