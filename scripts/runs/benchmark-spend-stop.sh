#!/usr/bin/env bash
set -euo pipefail
# Job control: the child gets its own process group, and SIGINT is not ignored
# in it. Without this, a non-interactive bash starts background jobs with SIGINT
# ignored, and Python then never raises KeyboardInterrupt.
set -m

# benchmark-spend-stop.sh: start a command, watch its runs.jsonl, and stop it
# with SIGINT.
#
# Usage: benchmark-spend-stop.sh -- <command> [args...]
#
# Settings, from the environment:
#   RUNS_FILE     runs.jsonl to watch (required)
#   LOG_FILE      one line per step (required)
#   CHILD_OUT     the command's stdout and stderr (required)
#   MAX_RUNS      SIGINT once this many runs have finished (default 9)
#   SPEND_CAP     SIGINT once spend reaches this many USD (required)
#   HOURLY_USD    wall-time cost per hour, added to spend (default 3.36)
#   START_EPOCH   when wall time starts, in epoch seconds (default now)
#   EXTRA_USD     spend made before the command, such as gateway-check (default 0)
#   MAX_ATTEMPTS  attempts per run, 1 + infra_retries (default 3)
#   POLL_S        seconds between checks (default 10)
#   HEARTBEAT_S   seconds between alive lines when nothing changes (default 300)
#   GRACE_S       seconds after SIGINT before SIGTERM (default 180)
#
# A run counts as finished when an attempt has no infra_error, which is the
# runner's own completed_ids rule, or when MAX_ATTEMPTS attempts all failed,
# after which the runner moves on. Spend is the sum of cost_usd over every
# attempt line, plus EXTRA_USD, plus HOURLY_USD per hour since START_EPOCH.
# The exit code is the command's exit code.

RUNS_FILE=${RUNS_FILE:-}
LOG_FILE=${LOG_FILE:-}
CHILD_OUT=${CHILD_OUT:-}
MAX_RUNS=${MAX_RUNS:-9}
SPEND_CAP=${SPEND_CAP:-}
HOURLY_USD=${HOURLY_USD:-3.36}
START_EPOCH=${START_EPOCH:-$(date +%s)}
EXTRA_USD=${EXTRA_USD:-0}
MAX_ATTEMPTS=${MAX_ATTEMPTS:-3}
POLL_S=${POLL_S:-10}
HEARTBEAT_S=${HEARTBEAT_S:-300}
GRACE_S=${GRACE_S:-180}

if [[ ${1:-} != "--" || $# -lt 2 ]]; then
    echo "usage: benchmark-spend-stop.sh -- <command> [args...]" >&2
    exit 64
fi
if [[ -z $RUNS_FILE || -z $LOG_FILE || -z $CHILD_OUT || -z $SPEND_CAP ]]; then
    echo "benchmark-spend-stop.sh needs RUNS_FILE, LOG_FILE, CHILD_OUT and SPEND_CAP" >&2
    exit 64
fi
shift

log() {
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) watch $*" >> "$LOG_FILE"
}

# Prints one line per finished run, in finishing order:
#   RUN <run_id> <arm> <question_id> <status> <cost of that attempt>
# then one line: TOTAL <finished count> <sum of cost_usd over all attempts>.
# A partial last line, still being written, is skipped by fromjson?.
summarize() {
    if [[ ! -s $RUNS_FILE ]]; then
        echo "TOTAL 0 0"
        return
    fi
    jq -R -s -r --argjson max "$MAX_ATTEMPTS" '
        [split("\n")[] | fromjson? | select(type == "object")] as $r
        | ($r | map(.cost_usd // 0) | add // 0) as $spend
        | (reduce $r[] as $x ({fails: {}, done: {}, out: []};
            if .done[$x.run_id] then .
            elif $x.infra_error == null then
                .done[$x.run_id] = true
                | .out += [[$x.run_id, $x.arm, $x.question_id,
                    (if $x.stop_reason == "context_too_long"
                     then "context_too_long" else "ok" end), $x.cost_usd]]
            else
                .fails[$x.run_id] += 1
                | if .fails[$x.run_id] >= $max then
                    .done[$x.run_id] = true
                    | .out += [[$x.run_id, $x.arm, $x.question_id,
                        "infra_failed", $x.cost_usd]]
                  else . end
            end)).out as $out
        | ($out[] | "RUN \(.[0]) \(.[1]) \(.[2]) \(.[3]) \(.[4])"),
          "TOTAL \($out | length) \($spend)"
    ' "$RUNS_FILE"
}

# perl resets SIGINT to the default before exec. A watcher that was itself
# started in the background inherits SIGINT as ignored, and an ignored signal
# stays ignored across exec, so the child would never see the SIGINT.
perl -e '$SIG{INT} = "DEFAULT"; exec { $ARGV[0] } @ARGV or die "exec: $!\n"' \
    "$@" < /dev/null > "$CHILD_OUT" 2>&1 &
pid=$!
log "start pid=$pid max_runs=$MAX_RUNS cap=$SPEND_CAP hourly=$HOURLY_USD" \
    "extra=$EXTRA_USD runs=$RUNS_FILE cmd=$*"

logged=0
signalled=0
signal_at=0
termed=0
finished=0
spend=0
wall_usd=0
total_usd=0
now=$(date +%s) || now=$START_EPOCH
last_line=$now

stop_child() {
    log "signal received by watcher; sending SIGINT to child group $pid"
    kill -INT -- "-$pid" 2> /dev/null || true
    if (( signalled == 0 )); then
        signalled=1
        signal_at=$(date +%s) || signal_at=$now
    fi
}
trap stop_child INT TERM

# Fail closed (the user's ruling, 2026-11-26): a read that fails, or a bad
# record, SIGINTs the child as a cap would, and the loop goes on through the
# grace period and SIGTERM. The watcher never exits while the child lives.
read_failed() {
    if (( signalled == 0 )); then
        kill -INT -- "-$pid" 2> /dev/null || true
        signalled=1
        signal_at=$now
        log "read failed at $1; SIGINT sent to group $pid"
    else
        log "read failed at $1"
    fi
    last_line=$now
}

count_re='^[0-9]+$'
usd_re='^[0-9]+([.][0-9]+)?([eE][-+]?[0-9]+)?$'
while kill -0 "$pid" 2> /dev/null; do
    step=""
    summary=$(summarize) || step=summarize
    [[ -n $step ]] || total_line=$(tail -n 1 <<< "$summary") || step=tail
    [[ -n $step ]] || read -r _ new_finished new_spend <<< "$total_line" || step=read
    if [[ -z $step ]]; then
        if [[ $new_finished =~ $count_re && $new_spend =~ $usd_re ]]; then
            finished=$new_finished
            spend=$new_spend
        else
            step=read
        fi
    fi
    now=$(date +%s) || step=${step:-date}
    if [[ -z $step ]]; then
        costs=$(awk -v s="$spend" -v e="$EXTRA_USD" -v h="$HOURLY_USD" \
            -v t0="$START_EPOCH" -v t="$now" \
            'BEGIN { w = (t - t0) / 3600 * h; printf "%.4f %.4f", w, s + e + w }') \
            || step=awk
    fi
    [[ -n $step ]] || read -r wall_usd total_usd <<< "$costs" || step=read
    if [[ -n $step ]]; then
        read_failed "$step"
    elif (( finished > logged )); then
        while read -r _ run_id arm qid status cost; do
            logged=$((logged + 1))
            log "RUN $logged/$MAX_RUNS $run_id arm=$arm q=$qid status=$status" \
                "cost=$cost spend=$spend wall_usd=$wall_usd total=$total_usd"
            last_line=$now
        done < <(grep '^RUN ' <<< "$summary" | tail -n +"$((logged + 1))")
    fi
    if (( signalled == 0 )); then
        reason=""
        if (( finished >= MAX_RUNS )); then
            reason="finished $finished >= $MAX_RUNS"
        elif awk -v a="$total_usd" -v b="$SPEND_CAP" 'BEGIN { exit !(a >= b) }'; then
            reason="total_usd $total_usd >= cap $SPEND_CAP"
        fi
        if [[ -n $reason ]]; then
            kill -INT -- "-$pid" 2> /dev/null || true
            signalled=1
            signal_at=$now
            log "SIGINT sent to group $pid: $reason"
            last_line=$now
        fi
    elif (( termed == 0 && now - signal_at >= GRACE_S )); then
        kill -TERM -- "-$pid" 2> /dev/null || true
        termed=1
        log "child still alive ${GRACE_S}s after SIGINT; SIGTERM sent to group $pid"
        last_line=$now
    fi
    if (( now - last_line >= HEARTBEAT_S )); then
        log "alive pid=$pid finished=$finished spend=$spend total=$total_usd"
        last_line=$now
    fi
    # A signal to the watcher's group, as from timeout, also hits this sleep.
    # The watcher must go on and wait for the child, not exit under set -e.
    sleep "$POLL_S" || true
done

rc=0
wait "$pid" || rc=$?
if summary=$(summarize); then
    while read -r _ run_id arm qid status cost; do
        logged=$((logged + 1))
        log "RUN $logged/$MAX_RUNS $run_id arm=$arm q=$qid status=$status cost=$cost"
    done < <(grep '^RUN ' <<< "$summary" | tail -n +"$((logged + 1))")
    read -r _ finished spend <<< "$(tail -n 1 <<< "$summary")"
else
    # The child is gone. The counts are not known, and a clean child exit
    # still fails here, so no one reads this block as a clean finish.
    log "read failed at final summarize"
    finished=unknown
    spend=unknown
    (( rc != 0 )) || rc=1
fi
log "exit rc=$rc finished=$finished spend=$spend signalled=$signalled"
exit "$rc"
