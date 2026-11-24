# shellcheck shell=bash
# Shared helpers for the scripts under infra/. Source this file. Do not run it.
#
# Every script gets the same behaviour from these helpers:
#   --dry-run  prints each command instead of running it. Lookups that would
#              call a cloud API are printed too and return a placeholder.
#   --yes      answers yes to every confirmation prompt.
#   -h         prints the usage line.
# Configuration comes from the environment. If infra/.env exists, or the file
# named by PHARMA_ENV_FILE exists, it is sourced first.
#
# The helpers work with the macOS system bash 3.2, so they avoid bash 4 features.

INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$INFRA_DIR/.." && pwd)"
SMOKE_LOG_DIR="$INFRA_DIR/smoke/logs"

# Contract names from C1 in docs/semantic-plan.md. These are fixed on purpose.
PHARMA_DEMO_CATALOG="pharma_demo"
PHARMA_SEMANTIC_CATALOG="pharma_semantic"
SUPPLY_FOREIGN_CATALOG="supply_demo"
PHARMA_DEMO_SCHEMAS="biz core mart raw_3p ref sandbox"
PHARMA_SEMANTIC_SCHEMAS="metrics ref tools memory"
PHARMA_ROLES="FIELD_SALES COMP_ANALYST MARKET_ACCESS SUPPLY_PLANNER"

# Staging volume for the Databricks loader. The schema and volume names are a
# choice made here, not a contract. The loader reads PHARMA_STAGING_VOLUME_PATH.
STAGING_SCHEMA="staging"
STAGING_VOLUME="parquet"

# Smoke-test objects. teardown_smoke.sh removes every one of them.
SMOKE_SCHEMA="p1_smoke"
SMOKE_GENIE_TITLE="semantic-pharma P1 smoke"
SMOKE_FABRIC_DIR="smoke"

DRY_RUN=0
ASSUME_YES=0
ARGS=()

log() { printf '%s\n' "$*" >&2; }
warn() { printf 'WARN: %s\n' "$*" >&2; }
die() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

# Prints a command with shell quoting so it can be pasted.
quote_cmd() {
  local out="" arg
  for arg in "$@"; do
    out+="$(printf '%q' "$arg") "
  done
  printf '%s' "${out% }"
}

# parse_common_flags "$@" strips --dry-run, --yes and -h. The rest go to ARGS.
# The calling script must define usage() first.
parse_common_flags() {
  ARGS=()
  local arg
  for arg in "$@"; do
    case "$arg" in
      --dry-run) DRY_RUN=1 ;;
      --yes | -y) ASSUME_YES=1 ;;
      -h | --help)
        usage
        exit 0
        ;;
      *) ARGS+=("$arg") ;;
    esac
  done
  if ((DRY_RUN)); then
    log "[dry-run] Commands are printed, not run. Lookups return placeholders."
  fi
}

# Common flags to pass through when one script calls another.
pass_flags() {
  local flags=()
  ((DRY_RUN)) && flags+=(--dry-run)
  ((ASSUME_YES)) && flags+=(--yes)
  printf '%s\n' ${flags[@]+"${flags[@]}"}
}

load_env() {
  local env_file="${PHARMA_ENV_FILE:-$INFRA_DIR/.env}"
  if [[ -f "$env_file" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$env_file"
    set +a
  fi
  export PHARMA_SECRETS_DIR="${PHARMA_SECRETS_DIR:-$HOME/.config/semantic-pharma}"
}

# default_env NAME VALUE sets NAME to VALUE when NAME is unset or empty.
default_env() {
  local name="$1" value="$2"
  if [[ -z "${!name:-}" ]]; then
    export "$name=$value"
  else
    export "${name?}"
  fi
}

# require_env NAME... stops when a variable is missing.
# In dry-run mode a missing variable becomes the placeholder <NAME>.
require_env() {
  local name missing=()
  for name in "$@"; do
    if [[ -z "${!name:-}" ]]; then
      if ((DRY_RUN)); then
        export "$name=<$name>"
        warn "$name is not set. Using placeholder <$name> for the dry run."
      else
        missing+=("$name")
      fi
    else
      export "${name?}"
    fi
  done
  if ((${#missing[@]})); then
    die "Set these variables (see infra/env.example): ${missing[*]}"
  fi
}

require_cmd() {
  local cmd
  for cmd in "$@"; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
      if ((DRY_RUN)); then
        warn "$cmd is not installed. The real run needs it."
      else
        die "$cmd is not installed. See Prerequisites in infra/README.md."
      fi
    fi
  done
}

# run CMD... runs a command that may change state. Dry run prints it only.
run() {
  log "+ $(quote_cmd "$@")"
  if ((DRY_RUN)); then
    return 0
  fi
  "$@"
}

# capture PLACEHOLDER CMD... runs a read command and prints its stdout.
# Dry run prints the command and returns PLACEHOLDER without calling anything.
capture() {
  local placeholder="$1"
  shift
  log "+ $(quote_cmd "$@")"
  if ((DRY_RUN)); then
    printf '%s\n' "$placeholder"
    return 0
  fi
  "$@"
}

# probe CMD... returns the exit status of a read-only existence check.
# Dry run prints the command and reports "missing", so the create path shows.
probe() {
  log "+ $(quote_cmd "$@") # existence check"
  if ((DRY_RUN)); then
    return 1
  fi
  "$@" >/dev/null 2>&1
}

# confirm MESSAGE asks before anything that creates cost or deletes data.
confirm() {
  local message="$1" answer
  if ((DRY_RUN)); then
    log "[dry-run] Would ask: $message"
    return 0
  fi
  if ((ASSUME_YES)); then
    log "Confirmed by --yes: $message"
    return 0
  fi
  if [[ ! -t 0 ]]; then
    die "Confirmation needed and stdin is not a terminal. Re-run with --yes. ($message)"
  fi
  read -r -p "$message Type yes to continue: " answer
  [[ "$answer" == "yes" ]] || die "Stopped by user."
}

# start_log NAME sends this script's output to infra/smoke/logs/NAME_<time>.log
# as well as the terminal. Dry runs do not write a log.
start_log() {
  local name="$1" stamp
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  if ((DRY_RUN)); then
    log "[dry-run] Would write log $SMOKE_LOG_DIR/${name}_${stamp}.log"
    return 0
  fi
  mkdir -p "$SMOKE_LOG_DIR"
  SMOKE_LOG="$SMOKE_LOG_DIR/${name}_${stamp}.log"
  exec > >(tee -a "$SMOKE_LOG") 2>&1
  log "Log: $SMOKE_LOG"
  log "Started: $stamp"
  log "Git commit: $(git -C "$REPO_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
}

# result PASS|FAIL|INFO TEXT writes one result line for the smoke log.
result() {
  printf 'RESULT %s: %s\n' "$1" "$2"
}

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

# role_slug FIELD_SALES -> field-sales
role_slug() { lower "$1" | tr '_' '-'; }

# role_profile FIELD_SALES -> role_field_sales, the profile name in the secrets file.
role_profile() { printf 'role_%s' "$(lower "$1")"; }

role_sp_name() { printf 'pharma-sp-%s' "$(role_slug "$1")"; }

role_config_file() { printf '%s/databrickscfg' "$PHARMA_SECRETS_DIR"; }

# ---------------------------------------------------------------------------
# SQL file helpers
# ---------------------------------------------------------------------------

# render_sql FILE replaces {{NAME}} with the exported variable NAME.
render_sql() {
  perl -pe 's/\{\{([A-Z0-9_]+)\}\}/defined $ENV{$1} ? $ENV{$1} : die "render_sql: $1 is not set\n"/ge' "$1"
}

# split_sql reads SQL on stdin and writes statements separated by NUL bytes.
# A statement ends with a semicolon at the end of a line. Comment-only lines
# are dropped. Keep semicolons out of string literals at line ends.
split_sql() {
  perl -0777 -ne 's/^\s*--.*\n//mg; for my $s (split /;[ \t]*(?:\n|\z)/) { $s =~ s/^\s+|\s+$//g; print "$s\0" if length $s }'
}

# ---------------------------------------------------------------------------
# Databricks helpers
# ---------------------------------------------------------------------------
# The Databricks CLI reads DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST and
# its auth variables) from the environment, so workspace calls need no -p.
# Account calls pass -p "$DATABRICKS_ACCOUNT_PROFILE".

# dbx_sql STATEMENT runs one statement on DATABRICKS_WAREHOUSE_ID through the
# Statement Execution API (v1). The Databricks CLI has no "run this SQL"
# command, so this uses the CLI's authenticated "databricks api" passthrough.
# Prints the final response JSON. Returns non-zero unless the state is SUCCEEDED.
dbx_sql() {
  local stmt="$1" body resp id state tries=0
  body="$(jq -cn --arg w "${DATABRICKS_WAREHOUSE_ID:-}" --arg s "$stmt" \
    '{warehouse_id: $w, statement: $s, wait_timeout: "50s", on_wait_timeout: "CONTINUE", disposition: "INLINE", format: "JSON_ARRAY"}')"
  log "SQL> $stmt"
  if ((DRY_RUN)); then
    log "+ databricks api post /api/2.0/sql/statements --json '<body with the statement above>'"
    printf '%s\n' '{"status":{"state":"SUCCEEDED"},"result":{"data_array":[["<dry-run>"]]}}'
    return 0
  fi
  resp="$(databricks api post /api/2.0/sql/statements --json "$body")" || return 1
  id="$(jq -r '.statement_id' <<<"$resp")"
  state="$(jq -r '.status.state' <<<"$resp")"
  while [[ "$state" == "PENDING" || "$state" == "RUNNING" ]]; do
    tries=$((tries + 1))
    ((tries > 200)) && {
      warn "Statement $id still $state after polling. Giving up."
      break
    }
    sleep 3
    resp="$(databricks api get "/api/2.0/sql/statements/$id")" || return 1
    state="$(jq -r '.status.state' <<<"$resp")"
  done
  printf '%s\n' "$resp"
  [[ "$state" == "SUCCEEDED" ]]
}

# dbx_sql_value STATEMENT prints the first cell of the first row.
dbx_sql_value() {
  local resp
  resp="$(dbx_sql "$1")" || {
    printf '%s\n' "$resp" | jq -r '.status.error.message // .' >&2
    return 1
  }
  jq -r '.result.data_array[0][0] // empty' <<<"$resp"
}

# dbx_sql_file FILE renders and runs every statement in FILE, stopping on error.
dbx_sql_file() {
  local file="$1" stmt resp
  log "Running SQL file ${file#"$REPO_DIR"/}"
  while IFS= read -r -d '' stmt; do
    if ! resp="$(dbx_sql "$stmt")"; then
      printf '%s\n' "$resp" | jq -r '.status.error.message // .' >&2
      die "Statement failed in $file"
    fi
  done < <(render_sql "$file" | split_sql)
}

# warehouse_id_by_name NAME prints the id of the warehouse called NAME, if any.
warehouse_id_by_name() {
  local json
  json="$(capture '[]' databricks warehouses list -o json)"
  jq -r --arg n "$1" '(if type == "array" then . else (.warehouses // []) end)[] | select(.name == $n) | .id' <<<"$json" | head -n 1
}

# ---------------------------------------------------------------------------
# Fabric helpers
# ---------------------------------------------------------------------------

fabric_ws_path() { printf '%s.Workspace' "$FABRIC_WORKSPACE_NAME"; }
fabric_lh_path() { printf '%s.Workspace/%s.Lakehouse' "$FABRIC_WORKSPACE_NAME" "$FABRIC_LAKEHOUSE_NAME"; }

# fab_exists PATH returns 0 when fab reports the path exists.
fab_exists() {
  local out
  log "+ fab exists $(quote_cmd "$1") # existence check"
  if ((DRY_RUN)); then
    return 1
  fi
  out="$(fab exists "$1" 2>/dev/null || true)"
  grep -qiw 'true' <<<"$out"
}

# fabric_tsql_file FILE runs a T-SQL file on the Lakehouse SQL analytics
# endpoint with go-sqlcmd and Entra ID (az login or another default credential).
fabric_tsql_file() {
  run sqlcmd -S "$FABRIC_SQL_ENDPOINT" -d "$FABRIC_LAKEHOUSE_NAME" \
    --authentication-method ActiveDirectoryDefault -b -h -1 -W -s '|' -i "$1"
}

# fabric_tsql_value QUERY prints the first output line of a one-value query.
fabric_tsql_value() {
  capture '<dry-run>' sqlcmd -S "$FABRIC_SQL_ENDPOINT" -d "$FABRIC_LAKEHOUSE_NAME" \
    --authentication-method ActiveDirectoryDefault -b -h -1 -W -Q "SET NOCOUNT ON; $1" |
    sed -n '1p' | tr -d '[:space:]'
}
