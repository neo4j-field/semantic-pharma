# Draft: run the real benchmark in phases

Status: draft by doq, revision 25. Revision 25 points the base doc at its new path, `docs/benchmark-overview.md`. Revision 24 takes fab1's review of revision 23 and sem1's final `CAP_USD` rulings. An empty `CAP_USD` uses the default, `E` drops `CAP_USD` from every child, and each `cap.txt` line carries `start_block`. Revision 23 adds the user's optional run-time cap, `CAP_USD`, with sem1's rulings and fab1's wording points. It also notes that results stay JSONL and CSV. Revision 22 takes fab1's rev 20 review: one Databricks profile for every live step, an exact file loop in the delta report and a comment against a tree check after the link. It also states both `phase.sh` exit codes. Revision 21 adds sem1's start tag gate to `phase.sh`, with `START_TAG` in `lib.sh` for both scripts and exit 2 on a gate failure, and says the backup name comes from the run. Revision 20 applies sem1's redeploy redesign and the user's start tag rule. The redeploy compiles from the real data at the start tag, checks the compile against the committed snapshot, writes a delta report, dry-runs, deploys without pages, reruns the grants and links `data` to `MAIN_DATA`. `phase.sh` checks the link, the plan pin and A2, and runs the live Genie check on `data/semantic/databricks`. Revision 19 applies sem1's G1 ruling on revision 18: the redeploy parses no id from `deploy.out`, and the live part check after the deploy is the id proof. Revision 18 applies sem1's four rulings on revision 17 and fab1's rev 17 review: the id chain in `phase.sh` and the export's `space_id` are gone, the redeploy compares the deployed id with the configured one, and `redeploy-d.sh` is sem4's. Revision 17 adds sem1's live Genie check before the first paid call, an arm D redeploy from `RUN_SHA` before P0, and fab1's SQL pin, space id and canonical hash additions. Revision 16 takes fab1's rev 15 nit: the `scripts/runs` clean check now stops when `git status` itself fails. Revision 15 makes fab1's rev 14 fix P3: the `RUN_SHA` checks and a clean check of `scripts/runs` run before `lib.sh` is sourced. Revision 14 fixes the watcher at `scripts/runs/watch.sh`, so `WATCHER` is no longer an input, and adds sem4's script location and gateway amount checks. It also makes fab1's rev 13 fixes P1 and P2 and takes fab1's `MAIN_ENV` nit. Revision 13 applies sem1's six rulings on revision 12 and fab1's four required fixes. One script, `scripts/runs/phase.sh`, runs every phase. `RUN_SHA` is a required input, the cert path comes from the run venv, the grade count step is gone and the holdout audit is `pharma-score holdout-audit`. The hash check now fails on an empty or unknown run set. Revision 8 moves scoring to the Stage 2 `scores` flags. Revision 9 adds the B1 block input-hash check. Revision 10 adds the `sha256:` prefix to the arm N hash. Revision 11 adds the run commit and clean-tree checks, the locked sync and the freeze reference hash. Revision 12 follows the user's choices of about 20:30Z on 2026-11-25 and sem1's rulings on them. It adds the mini-B1 phase, MB1. It runs MB1 and B1 each from one script that resets Aura once and checks the go rules after every block. It also sets the run commit to the new main tip. It has fab1's review fixes, sem4's review fixes, fab2's rulings on S2 to S4, on the fail-closed reset, on the NREF and K checks and on the NREF shape check, and sem1's rulings on the six design questions. sem1 ruled that it goes in the repo as `docs/runs/b1-plan.md`, so the start tag `b1-start-2026-11-26` pins it. Any later revision is a new commit after the tag, with its own review. It is not an approval. The user approves each phase through fab2.

The plan runs the benchmark in small phases, so an early failure costs little. Each phase must pass its go rules before the next one starts. The order is P0, P1, MB1 and then B1.

## Sources

- **Base doc:** The base doc is `docs/benchmark-overview.md`, which was `REAL_TESTS.md`. doq rewrites it on branch doq-real-tests from 98db877.
- **Plan docs:** The plan docs are `docs/analysis-plan.md`, `docs/pipeline.md`, `docs/evaluation.md`, `docs/runbooks/eval-and-teardown.md` and `docs/freeze/B1-slice.md` on main at the run commit. All five exist at f60b1d3.
- **Code read:** I read `build_schedule` and `run_all` in `src/pharma_eval/agent/runner.py` at 620023f, `cmd_grade` in `src/pharma_eval/scoring/cli.py` at 2df17b6, and `cmd_reset` in `src/pharma_semantic/neo4j/cli.py` at 6137f4d. I also read the B1S watcher `fab2-scratch/b1/b1-watch.sh`. At 98db877 I read `cmd_run`, `cmd_schedule`, `select_questions` and `score_row`. At f60b1d3 I read `frozen_manifest_hash` in `src/pharma_eval/agent/cli.py`. fab1 checked the run id suffix, the `run` and `schedule` flags and the smoke ignore rule at f60b1d3.
- **Third push:** I read rez-followups at 2db57ab, which adds the holdout-flag check, and rez's fence design in `rez-scratch/followups/fence-design.md`.
- **Run figures:** The run figures come from `fab2-scratch/c2/B1S-copy/runs.jsonl`, as the cost and time basis says. The b1-run tree is being removed.

## Stage 1 scoring path

Every phase scores the same way. One LLM grader call scores each completed run. Then `scores` writes `scores.csv`, and `report` writes `report.md`.

- **No checker:** No phase runs `check`.
- **No fact grade:** No phase runs `grade-facts`.
- **No human review:** No phase runs `sample-human` or `scores --human`.
- **Same key files:** `grade` and `scores` both get `--key`, `--holdout-key` and two `--questions` from the same four variables. So both read the same key, whatever the defaults are. `scores` computes the SQL cap from that key.
- **No DEV batch:** `scores` refuses a DEV batch. No phase scores one, because the phases use only SMOKE3, PILOT, MB1 and B1.
- **Audit:** `audit` still runs. It makes no call.
- **Holdout flag:** To keep holdout key content out of `scores.csv`, `grade` and `scores` first check each run's holdout flag against the key its entry comes from. A mismatch in either direction stops with exit 2 before any grader call or write. This comes from rez-followups at 2db57ab, in the third push.
- **Holdout audit:** To catch holdout leaks, MB1 and B1 run `pharma-score holdout-audit` after each block and after `report`. rez adapts it from fab1's `b1s_holdout.py`, and fab1 reviews it. It is not on f60b1d3 yet, because rez-holdout-audit is still blocked. It must be on main before the run commit is set. sem1 fixed its flags by ruling: `--results-dir`, `--questions`, which repeats, `--key`, `--holdout-key` and `--before-report`. rez's module must match them, and fab1 checks that in its review. Its tests use synthetic fixtures only.

## Cost and time basis

| Item | Low | High |
|---|---|---|
| Agent run, time | 61 s | 134 s |
| Agent run, token cost | $0.21 | $0.30 |
| Grader call, estimate | $0.022 | $0.022 |
| Wall cost per hour | $3.36 | $3.36 |

- **Run figures:** The low and high run figures are the B1S per-arm means in `fab2-scratch/c2/B1S-copy/runs.jsonl`. Arm N had the shortest mean time, 61 s. Arm D had the longest, 134 s. Arm D had the lowest mean cost, $0.21. Arm W had the highest, $0.30. Over all 9 runs, the mean was 94 s and $0.24.
- **Grader figure:** The grader figure is an estimate from the 9 C2 calls, at list price, as fab2 gave it.
- **Wall cost:** The wall cost is the warehouse at about $3 an hour plus Fabric F2 at about $0.36 an hour. The B1S watcher used the same $3.36 an hour.
- **Aura:** Aura is not counted. It stays running whether a phase runs or not.
- **Grader retries:** C2 needed 0 retries for 9 calls. The figures below add no retries.
- **Gateway check:** Each script run starts with one `gateway-check` call. B1S recorded it at about $0.0002. It is left out of the totals.

## Phase summary

| Phase | Batch | Runs | Time | Agent cost | Grader cost | Wall cost | Total |
|---|---|---|---|---|---|---|---|
| P0 smoke on main | `SMOKE3` | 9 | 9 to 20 min | $1.89 to $2.70 | $0.20 | $0.51 to $1.13 | $2.60 to $4.02 |
| P1 pilot | `PILOT` | 42 | 43 to 94 min | $8.82 to $12.60 | $0.92 | $2.39 to $5.25 | $12.14 to $18.78 |
| MB1 mini-B1, 2 blocks | `MB1` | 36 | 37 to 80 min | $7.56 to $10.80 | $0.79 | $2.05 to $4.50 | $10.40 to $16.09 |
| B1, one block | `B1` | 60 | 61 to 134 min | $12.60 to $18.00 | $1.32 | $3.42 to $7.50 | $17.34 to $26.82 |
| B1, all 5 blocks | `B1` | 300 | 5.1 to 11.2 h | $63.00 to $90.00 | $6.60 | $17.08 to $37.52 | $86.68 to $134.12 |
| Every phase | | 387 | 6.6 to 14.4 h | $81.27 to $116.10 | $8.51 | $22.03 to $48.40 | $111.82 to $173.01 |

- **Earlier approvals:** The $47 B1S cap and the $50 B1 cap do not cover this plan. Each phase needs its own approval.

## Phase caps

| Phase | Default cap per block | `timeout` per block | Grader calls | Approval asks for, at the default cap |
|---|---|---|---|---|
| P0 | $6 | 2,700 s | 9 | $6.20 |
| P1 | $22 | 10,800 s | 42 | $22.92 |
| MB1, 2 blocks | spend so far + $15 | 5,400 s | 36 | $30.79 for both blocks |
| B1, 5 blocks | spend so far + $30 | 14,400 s | 300 | $156.60 for all 5 blocks |

- **Approval figure:** Each approval figure is the spend cap plus one grader call per run at $0.022. The MB1 figure is 2 × $15 + 36 × $0.022 = $30.79. The B1 figure is 5 × $30 + 300 × $0.022 = $156.60.
- **Run-time cap:** The operator may set `CAP_USD` at the start of a `phase.sh` run. It replaces the default cap per block of any phase, and it can be higher or lower than the default. The user ruled this and trusts the operator to type the value. The defaults are $6 for P0, $22 for P1, $15 for MB1 and $30 for B1, each per block.
- **Cap shape:** An unset or empty `CAP_USD` uses the default. A set value must be a positive decimal with at most 2 places. Any other value makes `phase.sh` exit 2 before the first command. sem1 ruled this.
- **Cap rules:** The cap is one total for the block. In MB1 and B1 it is added to the spend so far, as the default is. It applies the same way to every arm. It is never passed to the agents, because `E` runs every child with `-u CAP_USD`. So the arms' environment is the same with or without a typed cap. `phase.sh` reads it once, at the start of each run.
- **Cap record:** `phase.sh` logs the cap as `cap_usd=<value> source=<default|CAP_USD> start_block=<START>`. It also writes that line to `$D/cap.txt`. A fresh start writes the first line, and each resume appends one. A leftover `cap.txt` on a fresh start exits 1 through `bad`, like the other leftover files. So a resume may change the cap, and the file and the log record it. The operator copies the cap into `docs/freeze/<BATCH>.md`.
- **Approval with a typed cap:** The operator is the user, who types the value. The approval covers the typed cap. Its figure is the block count × `CAP_USD` plus the grader calls at $0.022 each. `docs/freeze/<BATCH>.inputs.sha256` does not change.
- **Spend cap scope:** The watcher's spend cap covers the agent runs, the gateway check and the wall cost. The grader is capped by `--max-calls` instead.
- **No run limit:** Every phase sets `MAX_RUNS=999`, as B1S did. The schedule already fixes the run count, and the runner ends by itself. A run limit equal to the count would race the runner's exit, because the watcher sends SIGINT as soon as the limit is reached. The dollar cap is the only stop.
- **Spend so far:** The watcher's spend is the sum of `cost_usd` over every attempt line in `runs.jsonl`, plus `EXTRA_USD`, plus the wall cost since `START_EPOCH`. All blocks of one batch share `eval/results/<BATCH>/runs.jsonl`. So the script computes the spend so far as that exact `cost_usd` sum at each block's start. It adds no earlier wall or grader cost, because that would loosen the cap.
- **Wall time:** `START_EPOCH` is set at each block's start, so the wall cost counts only that block.
- **Timeout:** Each timeout is about 1.8 to 2.2 times the high time of one block. MB1's 5,400 s is 18 runs × 134 s × about 2.2. Exit code 124 means the block timed out. It is a stop.

## Commands

The code blocks below are the reference for `scripts/runs/phase.sh`. sem4 builds it in the repo, as the user chose. One script runs every phase. A required `PHASE` of P0, P1, MB1 or B1 picks it. The only other run tool is the watcher, which also moves into the repo. `phase.sh` calls `uv run pharma-neo reset` directly, so there is no reset wrapper. sem1 ruled this. P0 and P1 run one block. MB1 runs 2 blocks and B1 runs 5, each in one script run.

- **Where it runs:** Every phase runs from the commit of the start tag `b1-start-2026-11-26`. The user ruled that all code merges and is reviewed, and worktrees and branches are cleaned up, before main is tagged. That commit is the run commit, not 98db877. The operator passes it as `RUN_SHA`. The user ruled that everything merges and is reviewed before any run.
- **P0 needs the port and Stage 2:** The grader flags `grade --max-calls` and `grade --run-id` come from 2df17b6, which is ported into main. `scores --key` and `scores --holdout-key` come from Stage 2, which also removes `scores --no-checker`. The script's first checks confirm the flags.
- **Freeze check:** P0 on main is also the freeze check.
- **Fence:** To keep arms W and N off the foreign catalog, the third push fences them from Databricks statements that name `supply_demo`. `run_sql` refuses such a statement, and the auditor flags it. W and N's Fabric statements on the `SUPPLY_DEMO` lakehouse stay allowed. Arm D does not change. rez builds the fence, and fab1 reviews it.
- **Secrets:** `PHARMA_ENV_FILE` points at the main repo's `.env`. Nobody prints its values.
- **One environment:** Every step runs with the same prefix, held in `E`. It removes any shell `NEO4J_*` value, because a shell value beats `.env` and could point at another instance. It sets `PHARMA_ENV_FILE`, `SSL_CERT_FILE` and `PHARMA_NEO4J_INSTANCE=scored`. `SSL_CERT_FILE` is the certifi bundle of the run venv, so `E` is set after the locked sync. `pharma-eval` also gets `DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib` through `/usr/bin/env`. These are the "2026-11-25, B1S slice grades" settings.
- **Watcher files:** The script sets the watcher's `LOG_FILE` and `CHILD_OUT` to the phase folder, one pair per block. No phase overwrites the B1S evidence.
- **Script and watcher:** To fix the run tools with the code, `phase.sh` and the watcher live in the repo. The run commit then fixes their contents. The freeze files record their repo paths and exact command lines, with no secret values. The watcher is `scripts/runs/watch.sh`, per sem1's Q2 ruling. `phase.sh` sets `WATCHER` from its own folder, so `WATCHER` is not an input. A set `WATCHER` stops the script. The watcher requires `RUNS_FILE`, `LOG_FILE`, `CHILD_OUT` and `SPEND_CAP`, after fab1's F1 fix, and the block loop passes all four.
- **Script location:** The script stops unless its own folder is `$(pwd -P)/scripts/runs`. The run commit then fixes the `phase.sh`, `lib.sh` and `watch.sh` that actually run. sem4 added this check, and fab1 reviews it.
- **Shared functions:** `phase.sh` sources `scripts/runs/lib.sh`, which holds the shared functions. The reference code below shows them inline.
- **Run tools clean:** Before it sources `lib.sh`, `phase.sh` checks inline that HEAD is `RUN_SHA` and that `scripts/runs` has no change or untracked file. A changed `lib.sh` therefore never runs, and its own `clean` never checks itself. A changed `phase.sh` cannot be fully caught from inside itself, but the check runs inline, not from the file it checks. fab1 required this as P3.
- **Gateway amount:** `GATEWAY_CHECK_USD` must be digits with an optional decimal part. The watcher's awk would read a typo as 0. sem4 added this check, and fab1 reviews it.
- **Exit checks:** The script ends each critical step with `|| exit 1` or a `stop`. `set -e` already does this. The no-stall rules ask for both.

### Inputs

```bash
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
T=/opt/homebrew/bin/timeout
bad() { echo "phase.sh: $*. Nothing was logged." >&2; exit 1; }
gate() { echo "phase.sh: $*. Nothing was logged." >&2; exit 2; }
: "${SCRATCH:?}" "${PHASE:?}" "${RUN_SHA:?}" "${MAIN_ENV:?}" "${MAIN_DATA:?}" "${DEPLOY_PLAN_SHA:?}" "${DBX_PROFILE:?}"
: "${GATEWAY_CHECK_USD:?}"
[ -z "${CERT+x}" ] || bad "CERT is not an input, the script takes it from the run venv"
[ -z "${WATCHER+x}" ] || bad "WATCHER is not an input, the script uses scripts/runs/watch.sh"
HERE="$(cd "$(dirname "$0")" && pwd -P)" || bad "script folder"
[ "$HERE" = "$(pwd -P)/scripts/runs" ] || bad "run scripts/runs/phase.sh from the run tree root"
WATCHER="$HERE/watch.sh"
[ -x "$WATCHER" ] || bad "no watcher at $WATCHER"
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
source "$HERE/lib.sh" || bad "lib.sh"
[ -n "${START_TAG:-}" ] || gate "lib.sh sets no START_TAG"
TAGC="$(git --no-pager rev-parse --verify -q "refs/tags/$START_TAG^{commit}" < /dev/null)" || gate "no tag $START_TAG"
[ "$TAGC" = "$RUN_SHA" ] || gate "tag $START_TAG is not RUN_SHA"
[[ $GATEWAY_CHECK_USD =~ ^[0123456789]+(\.[0123456789]+)?$ ]] || bad "GATEWAY_CHECK_USD is not a dollar amount"
CERT_SHA=bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1
B1S_NREF=sha256:1ee3af8f497081ed470b47901b3156dffe5ecd1d06467fab661db4c3815d5c9c
KEY=eval/golden/golden_answers.json
HKEY=eval/golden/holdout_answers.json
QS=eval/questions/questions.yaml
HQS=eval/questions/holdout.yaml
KEYS=(--key "$KEY" --holdout-key "$HKEY" --questions "$QS" --questions "$HQS")
case "$PHASE" in
  P0) BATCH=SMOKE3; BLOCKS=1; PLANNED=9; CAP=6; TIMEOUT=2700; SEED=7; RESET=yes
    SEL=(--ids Q1 Q7 Q8) ;;
  P1) BATCH=PILOT; BLOCKS=1; PLANNED=42; CAP=22; TIMEOUT=10800; SEED=1; RESET=no
    SEL=() ;;
  MB1) BATCH=MB1; BLOCKS=2; PLANNED=18; CAP=15; TIMEOUT=5400; SEED=7; RESET=yes
    SEL=(--ids Q1 Q8 Q11 Q14 H5 H6 --holdout-questions "$HQS") ;;
  B1) BATCH=B1; BLOCKS=5; PLANNED=60; CAP=30; TIMEOUT=14400; SEED=7; RESET=yes
    SEL=(--holdout-questions "$HQS") ;;
  *) bad "unknown phase $PHASE" ;;
esac
CAP_SRC=default
if [ -n "${CAP_USD:-}" ]; then
  [[ $CAP_USD =~ ^[0123456789]+(\.[0123456789]{1,2})?$ ]] \
    && awk -v c="$CAP_USD" 'BEGIN { exit !(c > 0) }' < /dev/null \
    || gate "CAP_USD is not a positive dollar amount with at most 2 decimal places"
  CAP="$CAP_USD"; CAP_SRC=CAP_USD
fi
mkdir -p "$SCRATCH" || exit 1
case "$(cd "$SCRATCH" && pwd -P)/" in "$(pwd -P)/"*) bad "SCRATCH is inside the run tree" ;; esac
D="$SCRATCH/$PHASE"
LOG="$D/log.txt"
step() { echo "$(date -u +%FT%TZ) $PHASE $*" >> "$LOG"; }
stop() { step "STOP $*"; exit 1; }
R="eval/results/$BATCH"
if [ "$BLOCKS" -gt 1 ]; then MULTI=yes; else MULTI=no; fi
NREF_FILE="$D/nref.sha256"
FREEZE_IN="docs/freeze/$BATCH.inputs.sha256"
FREEZE_REF="$D/freeze-in.sha256"
in_check() { [ -f "$FREEZE_IN" ] || stop "no freeze input hashes, $1"
  [ -s "$FREEZE_REF" ] || stop "no freeze reference hash, $1"
  FH="$(shasum -a 256 "$FREEZE_IN" < /dev/null | cut -d' ' -f1)" || stop "freeze file hash, $1"
  [ "$FH" = "$(cat "$FREEZE_REF")" ] || stop "freeze file hash $FH is not the block 1 reference, $1"
  shasum -a 256 -c "$FREEZE_IN" >> "$LOG" 2>&1 < /dev/null \
  || stop "key or question file changed since block 1, $1"
  step "inputs match block 1, $1, freeze file sha256 $FH"; }
clean() { [ "$(git --no-pager rev-parse HEAD < /dev/null)" = "$RUN_SHA" ] || stop "HEAD is not $RUN_SHA, $1"
  X=(); for p in ${XP[@]+"${XP[@]}"}; do X+=(":(exclude)$p"); done
  ST="$(git --no-pager status --porcelain --untracked-files=all -- . ':(exclude,top)data' ${X[@]+"${X[@]}"} \
    < /dev/null)" \
    || stop "git status failed, $1"
  [ -z "$ST" ] || stop "run tree is not clean, $1"
  step "HEAD is $RUN_SHA and the tree is clean, $1"; }
PIL=(eval/results/PILOT docs/freeze/PILOT.md)
MB=(eval/results/MB1 docs/freeze/MB1.inputs.sha256)
case "$PHASE" in
  P0) XP=() ;;
  P1) XP=("${PIL[@]}") ;;
  MB1) XP=("${PIL[@]}" docs/freeze/B1.md "${MB[@]}") ;;
  B1) XP=("${PIL[@]}" docs/freeze/B1.md "${MB[@]}" eval/results/B1 "$FREEZE_IN") ;;
esac
if [ "$PHASE" = P1 ]; then
  [ -n "${NREF:-}" ] || bad "P1 needs NREF"
  [[ $NREF =~ ^sha256:[0123456789abcdef]{64}$ ]] || bad "P1 NREF is not sha256: and 64 lowercase hex"
else
  [ -z "${NREF+x}" ] || bad "$PHASE takes no NREF"
  NREF=""
fi
NEW="start a new batch after a ruling, never a second reset"
if [ -z "${START_BLOCK+x}" ]; then
  START=1; RESUME=no
  [ ! -s "$LOG" ] || bad "log exists, a fresh start needs a new SCRATCH or START_BLOCK"
  [ ! -e "$R" ] || bad "batch dir $R exists"
  for f in "$NREF_FILE" "$FREEZE_IN" "$FREEZE_REF" "$D/cap.txt" "$D"/block-*.done; do
    [ ! -e "$f" ] || bad "$f exists from an earlier start"; done
else
  [ "$MULTI" = yes ] || bad "$PHASE takes no START_BLOCK"
  [[ $START_BLOCK =~ ^[1-9]$ ]] && [ "$START_BLOCK" -le "$BLOCKS" ] || bad "START_BLOCK is not 1 to $BLOCKS"
  START="$START_BLOCK"; RESUME=yes
  [ -s "$NREF_FILE" ] || bad "no $NREF_FILE, so no resume, $NEW"
  NREF="$(cat "$NREF_FILE")"
  [[ $NREF =~ ^sha256:[0123456789abcdef]{64}$ ]] || bad "nref file is not sha256: and 64 lowercase hex, $NEW"
  for ((i = 1; i < START; i++)); do [ -e "$D/block-$i.done" ] || bad "no done marker for block $i"; done
  [ ! -e "$D/block-$START.done" ] || bad "block $START is already done"
fi
for f in "$KEY" "$HKEY" "$QS" "$HQS"; do [ -f "$f" ] || bad "no file $f"; done
[ -f "$MAIN_ENV" ] || bad "no MAIN_ENV file"
if [ "$RESET" = yes ] && [ "$RESUME" = no ]; then
  [ -n "${AURA1_DB_ID:-}" ] || bad "AURA1_DB_ID is not set, and the reset needs it"
fi
mkdir -p "$D" || exit 1
step "start, phase $PHASE, batch $BATCH, RUN_SHA $RUN_SHA, blocks $START to $BLOCKS, resume $RESUME, reset $RESET"
printf 'cap_usd=%s source=%s start_block=%s\n' "$CAP" "$CAP_SRC" "$START" >> "$D/cap.txt" || stop "cap file"
step "cap_usd=$CAP source=$CAP_SRC start_block=$START"
```

- **Phase allow-list:** The `case` fails closed. The phase name alone sets the batch, block count, run count, default cap, timeout, seed and question flags. The operator sets none of them except the optional `CAP_USD`, so no wrong pair can occur. Any other name, such as `PILOT2` or a typo, prints one line and exits 1 before any Aura call.
- **Start tag gate:** `lib.sh` sets `START_TAG=b1-start-2026-11-26` for both scripts. Right after `lib.sh` is sourced, `phase.sh` requires `RUN_SHA` == HEAD == the tag commit. Otherwise it prints one line and exits 2, before the first log line. The earlier `RUN_SHA` shape and HEAD == `RUN_SHA` checks from commit 2 still exit 1 through `bad`. So exit 1 is a bad input or tree, and exit 2 is a start tag failure. sem1 ruled both codes. A bad `CAP_USD` also exits 2, through `gate`, per sem1's rev 23 ruling.
- **Run commit input:** `RUN_SHA` is a required input. It must be 40 lowercase hex and equal HEAD, and the start line logs it. The script holds no placeholder line. sem1 ruled this.
- **Cert input:** `CERT` is not an input. A set `CERT` stops the script. The script takes the bundle path from `certifi.where()` in the run venv after the locked sync. sem1 ruled this.
- **Checks before the log:** Every check in this block runs before the first log line. A failed check prints one line to the operator's terminal, exits 1 and writes no log. So a rerun with the same `SCRATCH` is still a fresh start. This follows fab1's note N1.
- **NREF:** P1 needs `NREF`, which is P0's reset hash. It must be `sha256:` and 64 lowercase hex characters. Every other phase stops if `NREF` is set. The class lists the 16 characters, not a range, so the match does not depend on the locale.
- **Fresh start:** To stop a second reset by accident, a fresh start needs an empty log, no batch folder, no nref file, no freeze input file, no freeze reference, no cap file and no done marker. A stopped phase that left any of these needs a resume or a ruling.
- **Resume:** To restart MB1 or B1 after a stop without a second reset, the operator sets `START_BLOCK=k`. The script reads `NREF` from `$D/nref.sha256` and checks its shape. Markers `block-1.done` to `block-<k-1>.done` must exist, and `block-<k>.done` must not. HEAD must still equal `RUN_SHA`. A resume skips the reset. It still needs fab2's go after the stop. sem1 ruled this.
- **Resume at block 1:** `START_BLOCK=1` resumes a block 1 that passed its reset and hash check and then stopped. sem1 ruled these conditions:
  - **No reset:** A resume never resets.
  - **Nref file:** It needs a valid nref file.
  - **Fresh snapshot:** It takes a fresh snapshot, which must equal `NREF` before any run.
  - **Hard stop:** A missing or bad nref file, or a hash mismatch, is a hard stop. The stop line says to start a new batch after a ruling. It never leads to a second reset.
  - **Graded runs:** The jq count skips runs that already have a grade row. The runner skips runs that already finished.
- **Key and question files:** Every phase sets the same four files and passes all four to `grade` and `scores`. This matches today's defaults and keeps every phase's command line the same. A missing file prints one line and exits 1 before the first command. sem1 ruled this.
- **Freeze input hashes:** Each multi-block batch writes its own `docs/freeze/<BATCH>.inputs.sha256` at block 1, with its reference at `$SCRATCH/<BATCH>/freeze-in.sha256`. MB1 does not reuse B1's file. sem1 ruled this. The SQL cap comes from the key at scores time, so a changed key would change scores without notice. The file holds hashes and paths only. P0 and P1 run no check.
- **Run commit check:** The input block and `clean` check that HEAD is `RUN_SHA` by plain equality. HEAD stays at `RUN_SHA` from P0 to the end of B1, because no freeze file or result is committed during the phases. sem1 ruled this. A mid-run commit would need a new sem1 ruling first.
- **Clean tree:** `clean` also checks that `git status --porcelain --untracked-files=all` is empty, apart from the `data` link and the exact paths in `XP`. The `:(exclude,top)data` pathspec drops only the top-level `data` entry. P0 excludes nothing, since git ignores `eval/results/SMOKE*/`. P1 excludes `eval/results/PILOT` and `docs/freeze/PILOT.md`. MB1 adds `docs/freeze/B1.md`, `eval/results/MB1` and `docs/freeze/MB1.inputs.sha256`. B1 adds `eval/results/B1` and `docs/freeze/B1.inputs.sha256`. Earlier phases' files stay uncommitted, so later phases exclude them too. A failed `git status` stops the phase, so the check cannot pass on empty output.
- **When it runs:** `clean` runs at the script start, before the first `uv` call. It runs again right before the reset, and at the start of every block that does not reset. That includes P1's one block and the first block of a resume, after the locked sync and pytest. This follows fab1's note N2.
- **Scratch:** `SCRATCH` must be outside the run tree. A `SCRATCH` inside it stops the phase before the first log line. The nref file, the freeze reference and the done markers live there, outside the repo and outside every exclude.
- **Freeze reference:** When block 1 writes the freeze input file, it also writes that file's own sha256 to the freeze reference and logs it. `in_check` recomputes the file's sha256 and compares it with the reference before `shasum -a 256 -c`. A missing reference or any difference stops the phase. MB1 and B1 run `in_check` at each later block's start, on a resume, before grading and before `scores`. Each `in_check` logs the freeze file's sha256. sem1 ruled this on fab1's point.
- **New pilot:** A `PILOT2` needs its own approval and its own allow-list entry, added in review.
- **SEL:** `SEL` is an array, so its flags pass as separate words. The run step adds `--replicates "$K"`.

### Before the runs

These steps run once per script run.

```bash
clean "script start"
"$T" 900 uv sync --locked < /dev/null || stop "uv sync --locked exit $?"
step "uv sync locked"
CERT="$(.venv/bin/python -I -c 'import certifi; print(certifi.where())' < /dev/null)" || stop "certifi path"
[ -f "$CERT" ] || stop "no cert bundle at $CERT"
[ "$(shasum -a 256 "$CERT" < /dev/null | cut -d' ' -f1)" = "$CERT_SHA" ] || stop "cert bundle hash"
step "cert bundle $CERT, sha256 $CERT_SHA"
E=(env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE -u CAP_USD
   PHARMA_ENV_FILE="$MAIN_ENV" SSL_CERT_FILE="$CERT" PHARMA_NEO4J_INSTANCE=scored)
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
grep -q -- '--max-calls' <<< "$H" && grep -q -- '--run-id' <<< "$H" || stop "grade flags"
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
DSNAP="$(jq -er .layer_snapshot semantic/databricks/snapshot.json < /dev/null)" || stop "arm D hash"
[[ $DSNAP =~ ^sha256:[0123456789abcdef]{64}$ ]] || stop "arm D hash shape"
step "arm D hash $DSNAP"
LPLANH="$(shasum -a 256 data/semantic/databricks/deploy_plan.json < /dev/null | cut -d' ' -f1)" || stop "linked plan hash"
[ "$LPLANH" = "$DEPLOY_PLAN_SHA" ] || stop "linked deploy plan sha256 $LPLANH is not DEPLOY_PLAN_SHA"
LSNAP="$(jq -er .layer_snapshot data/semantic/databricks/snapshot.json < /dev/null)" || stop "linked snapshot"
[ "$LSNAP" = "$DSNAP" ] || stop "linked snapshot $LSNAP is not arm D hash $DSNAP"
step "data links to MAIN_DATA, deploy plan sha256 $LPLANH, linked snapshot matches arm D hash"
GREF="$(jq -er .parts.genie_space semantic/databricks/snapshot.json < /dev/null)" || stop "genie ref"
"${E[@]}" "$T" 300 uv run pharma-dbx genie-export --profile "$DBX_PROFILE" --out "$D/genie-live.json" < /dev/null \
  || stop "genie export exit $?"
"${E[@]}" "$T" 300 uv run pharma-dbx snapshot --dir data/semantic/databricks \
  --serialized-space "$D/genie-live.json" > "$D/genie-live.snapshot.json" < /dev/null || stop "genie hash exit $?"
GLIVE="$(jq -er .parts.genie_space "$D/genie-live.snapshot.json" < /dev/null)" || stop "genie live part"
[ "$GLIVE" = "$GREF" ] || stop "live Genie space is not RUN_SHA's, live $GLIVE, ref $GREF, no-match"
[ "$(jq -er .layer_snapshot "$D/genie-live.snapshot.json" < /dev/null)" = "$DSNAP" ] || stop "live arm D hash no-match"
step "live Genie part $GLIVE, ref $GREF, match"
"${E[@]}" "$T" 300 uv run pharma-eval gateway-check < /dev/null || stop "gateway-check exit $?"
step "gateway-check ok"
if [ "$MULTI" = yes ]; then
  S=(uv run pharma-eval schedule --batch "$BATCH" --arms W D N --seed "$SEED" "${SEL[@]}")
  "${E[@]}" "$T" 300 "${S[@]}" --replicates "$BLOCKS" > "$D/order-all.txt" < /dev/null || stop "schedule"
  for ((k = 1; k <= BLOCKS; k++)); do
    "${E[@]}" "$T" 300 "${S[@]}" --replicates "$k" > "$D/order-$k.txt" < /dev/null || stop "schedule $k"
    [ "$(wc -l < "$D/order-$k.txt" | tr -d ' ')" -eq "$((PLANNED * k))" ] || stop "order count, block $k"
    head -n "$((PLANNED * k))" "$D/order-all.txt" | cmp -s - "$D/order-$k.txt" || stop "order differs, block $k"
  done
  step "order check ok for $BLOCKS blocks"
fi
```

- **Locked sync:** The first `uv` call is `uv sync --locked`. It fails if `uv.lock` does not match `pyproject.toml`, so the lock cannot drift. sem1 ruled this.
- **Cert bundle:** The run venv's Python prints `certifi.where()`. The bundle must exist and match `CERT_SHA`, and the log records its path and hash. Only then is `E` set. The lock pins certifi, so the hash stays the same for every phase on one run commit.
- **Holdout audit flag:** MB1 and B1 check that `holdout-audit` has `--before-report` before any paid call. This is my addition, so a missing flag stops before block 1, not after it. fab1 checks it.
- **Tests:** pytest runs without `E`. It uses `PHARMA_ENV_FILE=.env.sample`, as fab2's test rule says, and drops the shell `NEO4J_*` values.
- **Live Genie check:** To prove arm D's live Genie space is the one at `RUN_SHA`, the script exports the live space and hashes it before the first paid call. It stops unless the Genie part equals `GREF`, the committed part in `semantic/databricks/snapshot.json`. sem1 ruled this.
- **When it runs:** The live Genie check runs once per `phase.sh` run, for every phase. It also runs on every `START_BLOCK` resume. It does not run at each block start. sem1 ruled this.
- **One space id:** `pharma-dbx genie-export` and arm D's tools both read one config value, `PHARMA_GENIE_SPACE_ID`, through `GENIE_SPACE_VAR`. So a matching part proves that the space the tools point at holds `RUN_SHA`'s Genie content. The check reads no id file and logs no id. sem1 ruled this, and it is fab1's G1 option 1.
- **Canonical hash:** `pharma-dbx snapshot --serialized-space` hashes the export with `snapshot_dir`, which hashes canonical JSON. The check never hashes the export's raw bytes. It logs only the two Genie part hashes and the match result.
- **Explicit dir:** The snapshot call passes `--dir data/semantic/databricks`, the compile the redeploy deployed. `--dir` is explicit, so `_compiled_out()` never guesses. The call runs after the plan pin and A2 checks. `DSNAP` and `GREF` still come from the committed `semantic/databricks/snapshot.json`. sem1 ruled this.
- **Data link:** `MAIN_DATA` is a required input and must be an absolute path. Before the first log line, `data` must be a link whose `readlink` is exactly `MAIN_DATA`, and `data/semantic/databricks` must resolve. `redeploy-d.sh` makes the link in its step 7. fab1's B1.
- **Profile:** `DBX_PROFILE` is a required input. The live Genie export passes `--profile "$DBX_PROFILE"`, the profile the redeploy used. This is fab1's S1.
- **Plan pin:** `DEPLOY_PLAN_SHA` is the deploy plan sha256 from the redeploy log and the freeze. It must be 64 lowercase hex. The script stops unless `data/semantic/databricks/deploy_plan.json` has that sha256.
- **A2:** The script stops unless the linked `snapshot.json` `layer_snapshot` equals `DSNAP`. This is fab1's A2.
- **Round-trip risk:** No live export has been compared with the committed part yet. The harness feeds the committed file, so it proves only the plumbing. If `get_space` returns the space normalized, the first real check stops after the redeploy and stalls P0. sem1 ruled G2 as one read-only export in the redeploy dialog, which fab2 handles, after the start tag. The recorded fixture comes from that first real export, with no extra call.
- **Server fields:** If the first live export differs only by fields the server adds, the check stops. The case goes to sem1 as a design question. Nobody filters fields to make it pass.
- **No D deploy:** No arm D deploy runs between the redeploy's check and the end of B1. A redeploy during a batch is not allowed. A need for one stops the phase under the "Change needed" rule.
- **Order check:** To prove the blocks keep one batch's seeded order, the check compares the run ids of `--replicates k` with the first `PLANNED × k` ids of `--replicates BLOCKS`, for every k. `schedule` prints one run id per line and makes no call. For MB1 the count also proves that `--ids` selected H5 and H6.

### Each block

The script repeats this part for blocks `START` to `BLOCKS`. P0 and P1 have one block.

```bash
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
```

- **One reset:** To give every block the same graph with one Aura write, the script resets only at block 1 of a fresh start. Every later block and every resume runs `pharma-neo snapshot` and compares its hash with `NREF`. A mismatch stops the phase. This is the user's choice, and it supersedes sem1's Q5 ruling.
- **Reference file:** Block 1 writes `NREF` to `$D/nref.sha256` right after the hash check. A resume reads it.
- **Reset failure:** A failed reset writes only its stdout and exit code to the phase log. Then the phase stops. It writes no nref file, so a resume also stops. The freeze input file already exists, so a fresh start also stops. Nobody retries the reset. The graph is treated as possibly wiped, and the operator tells sem1 and fab2.
- **Neo check:** `pharma-neo check` runs in every block, so it checks the graph that block uses.
- **Identity line:** The reset's `reset: instance ..., database id ...` line goes in the log, as evidence of the identity gate.
- **No secrets in the log:** The log must never hold the Aura URI, host, user or password. The reset's stdout holds only the identity line, the statement count and the hash line. Its stderr can name the Aura host in a driver error, so stderr stays on the operator's terminal and never goes into a log file. Nobody filters stderr to make it safe.
- **Reset:** Each reset is a live write to Aura instance 1. `pharma-neo reset` refuses before any write unless `db.info()` returns `AURA1_DB_ID`. Then it wipes, builds from the checkout and writes the snapshot, all on one connection. P0, MB1 and B1 each make one reset, and each approval names it. Aura is never paused or deleted.
- **Reset output:** `--out` keeps the snapshot in scratch, off the tracked `semantic/neo4j/snapshot/` path. The hash is on the last output line, as `<sha256>  <path>`.
- **Hash prefix:** `pharma-neo reset` and `snapshot` print the hash as bare hex. `run` stores `--layer-snapshot` as given. So the script checks that each hash it reads is exactly 64 lowercase hex, and only then adds `sha256:`. A value that fails the check stops the phase and is never prefixed. The NREF compare, the after-hash compare and the B1S compare all use the prefixed form, which matches the B1S and arm D format. sem1 ruled this. The user chose to skip the `pharma-neo` prefix change, so the scripts keep adding `sha256:`.
- **Instance id:** `AURA1_DB_ID` is the bare `db.info()` id of instance 1. `pharma-neo reset` compares it exactly with `CALL db.info() YIELD id RETURN id`. `aura-1.id` holds a three-column aura_q result of id, name and creation date. The operator takes only the id column from `aura-1.id`. Never pass the whole file.
- **P0 reference:** P0's reference is the hash its own reset prints. The B1S compare is only logged. It is not a stop, because main's build can give another graph than 620023f's 4264 nodes and 14863 relationships.
- **P1 reference:** P1 sets `NREF` to P0's reset hash. P1 skips the reset, as the runbook's pilot does.
- **MB1 and B1 reference:** Each batch's reference is its own block 1 reset hash. B1's reference is recorded in `docs/freeze/B1.md`. B1 also logs whether its hash equals MB1's. That compare is not a stop.
- **D reference:** The D reference is `DSNAP` at the script start. For MB1 and B1, fab1 checks that it equals the D hash in `docs/freeze/B1.md`.

```bash
  SPENT=0
  if [ -s "$R/runs.jsonl" ]; then
    SPENT="$(jq -s 'map(.cost_usd // 0) | add // 0' "$R/runs.jsonl" < /dev/null)" || stop "spend so far"
  fi
  CAP_TOTAL="$(awk -v s="$SPENT" -v c="$CAP" 'BEGIN { printf "%.4f", s + c }' < /dev/null)"
  step "block $K spend so far $SPENT, watcher cap $CAP_TOTAL"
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
```

- **Exit code kept:** `|| rc=$?` keeps the run's exit code under `set -e`. The after snapshot then runs on every exit, and the log names the stop reason.
- **P0 name:** SMOKE1 and SMOKE2 exist, so P0 is `SMOKE3`. git ignores smoke batches.
- **P0 questions:** P0 uses the same three questions as SMOKE1 and SMOKE2. Its runs can be set beside theirs.
- **P1 command:** P1 is the runbook's step 5 pilot, with the arm N hash added as in `pipeline.md`.
- **Block k:** Block k reruns the full batch command with `--replicates k`. The runner skips every run that already finished. So block k runs only replicate k.
- **Fabric:** Fabric stays up, so no step resumes or suspends it.

```bash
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
```

Then the grader. The script counts the runs to grade with the same rule as `cmd_grade` at 2df17b6. A run needs a grade when its last attempt has no `infra_error`, it is not `context_too_long`, and it has no `grades.jsonl` row. After the first block, that count is the block's completed runs.

```bash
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
step "$PHASE report"
if [ "$PHASE" = MB1 ] || [ "$PHASE" = B1 ]; then
  "${E[@]}" "$T" 300 uv run pharma-score holdout-audit --results-dir "$R" "${KEYS[@]}" \
    > "$D/final-holdout_audit.txt" < /dev/null || stop "holdout audit exit $? after report"
  step "final holdout audit ok, output in final-holdout_audit.txt"
fi
step "$PHASE done"
```

- **Count:** `N` comes from the jq count alone. The script makes no `grade --max-calls 0` call and parses no prose. Then one call grades the first run with `--run-id` and `--max-calls 1`, one call grades the rest with `--max-calls N-1`, and a jq recount must give 0. sem1 ruled this.
- **Grade calls:** The block's calls are one first call and then `N - 1` more, so `--max-calls` equals the block's completed runs. sem1 ruled this. The grader calls count inside the approval figure.
- **Grade timeout:** The 3600 s timeout allows about 61 s per call for 59 calls. C2's per-call time is not recorded in the B1S folder, so this figure is not measured. A short timeout is safe. The step exits 124 and stops the phase, and a resume skips the runs already in `grades.jsonl`.
- **Safe count:** `grade` stops before any call when more runs need a grade than its cap. So a jq count that is too low stops the rest step and spends nothing.
- **Grade rows:** To prove every completed run has a grade, the script recounts the runs to grade after the rest step. Any count above 0 stops the phase.
- **Hash check:** To prove every run used the frozen layers, the script checks the latest attempt of each finished run. Every arm D run has `DSNAP`, and every arm N run has `NREF`. `scores.csv` copies these fields from the same records, so the check covers its rows without parsing the CSV.
- **Hash check cannot pass empty:** fab1 found that the rev 12 check passed with nothing checked. `all()` on an empty list is true, and a null, `unknown` or `dry-run` hash still gives one unique value. So the check now needs these, per fab1's fix R1:
  - **Count:** The finished runs number exactly `PLANNED × K`.
  - **Manifest shape:** Every `manifest_hash` is 64 lowercase hex, the shape `frozen_manifest_hash` returns. This rules out null, `unknown` and `dry-run`. All runs share one value.
  - **Every arm:** Arms D, N and W each have at least one run.
- **Holdout audit:** The audit's three tests are sem1's. Every holdout run has `holdout` true and an id from `holdout.yaml`. Holdout runs are scored but kept out of the eval mean. No holdout-only key value or 6-word holdout shingle appears in any eval run's files, and no holdout table name appears in `scores.csv` or `report.md`.
- **Holdout audit calls:** The call after each block takes `--before-report`. So a missing `report.md` is allowed, and an existing one is still scanned. The final call after `report` takes no flag, so a missing `report.md` exits 2 and stops. sem1 ruled this.
- **Holdout audit output:** Its stdout goes to `$D/b<K>-holdout_audit.txt` and `$D/final-holdout_audit.txt`, never to `log.txt`. For MB1 and B1, `$D` is `$SCRATCH/<BATCH>`. The log gets one pass line per call. sem1 ruled this. The module must still print counts and field paths only, never a value or an id. fab1 checks that in rez's module review.
- **Holdout audit flags:** sem1 ruled the flags `--results-dir`, `--questions`, which repeats, `--key`, `--holdout-key` and `--before-report`. The script passes `--results-dir` and `KEYS`, which hold the other key flags. rez's module must match the ruling.
- **Spend check:** The agent spend after the block must stay under the block's watcher cap. The watcher already stops at the cap, so this check confirms it.
- **Done marker:** To let a resume skip passed blocks, a block that passes every check writes `$D/block-<k>.done`. sem1 ruled this.
- **Warehouse:** Stop the warehouse after the run unless it is the shared warehouse 1ad956697a680c71. Nobody touches that one. It stops by its own auto-stop.
- **Per-block scoring:** Each block is graded and scored when it ends, for operational checks only. Interim scores are not shared as results. sem1 agreed.
- **Report once:** `report` runs once, after the last block. The holdout audit then runs again, so it also scans `report.md`. The last log line is `<PHASE> done`.

## Before P0: arm D redeploy

sem1 ruled that arm D gets one redeploy from `RUN_SHA` before P0. The live Genie check in `phase.sh` then verifies it. sem4 builds the script as `scripts/runs/redeploy-d.sh`, next to `phase.sh`. The reference code below is its spec. The operator runs it once, from a clean checkout of `RUN_SHA`. It logs to `$SCRATCH/redeploy/log.txt`, one line per step.

- **After the start tag:** The user ruled that all code merges and is reviewed, worktrees and branches are cleaned up, and main is tagged before any deploy. The redeploy and every live Genie check run only after that start tag. `RUN_SHA` is the tagged commit.
- **Offline steps first:** Steps 1 to 5 make no live call. They give the delta report and the snapshot check. Nothing runs ahead of time. The real-data compile, the delta report and any read of `data/semantic/` wait for the start tag and their own user dialog. sem1 and fab2 ruled this.
- **Steps:**
  1. Compile into `$SCRATCH/redeploy/compile` from the clean `RUN_SHA` tree, reading `$MAIN_DATA/manifest.json` and `$MAIN_DATA` only.
  2. Check the compile's snapshot against the committed one.
  3. Log the pins.
  4. Write the delta report against the current `$MAIN_DATA/semantic/databricks`.
  5. Dry-run the deploy.
  6. Deploy live, rerun the grants and run the live Genie check.
  7. Swap in the new compile and link `data`.

```bash
set -euo pipefail
export PAGER=cat GIT_EDITOR=true
T=/opt/homebrew/bin/timeout
bad() { echo "redeploy-d.sh: $*. Nothing was logged." >&2; exit 1; }
gate() { echo "redeploy-d.sh: $*. Nothing was logged." >&2; exit 2; }
: "${SCRATCH:?}" "${RUN_SHA:?}" "${APPROVED_REDEPLOY_SHA:?}" "${MAIN_ENV:?}" "${MAIN_DATA:?}" "${MANIFEST_SHA:?}" "${DBX_PROFILE:?}"
MANIFEST_HASH=f9650b5adcc4da9a63370820957fe2004717757728872e69ad968fe9317698f1
HERE="$(cd "$(dirname "$0")" && pwd -P)" || bad "script folder"
[ "$HERE" = "$(pwd -P)/scripts/runs" ] || bad "run scripts/runs/redeploy-d.sh from the run tree root"
[[ $RUN_SHA =~ ^[0123456789abcdef]{40}$ ]] || bad "RUN_SHA is not 40 lowercase hex"
[ "$(git --no-pager rev-parse HEAD < /dev/null)" = "$RUN_SHA" ] || bad "HEAD is not RUN_SHA $RUN_SHA"
[ "$APPROVED_REDEPLOY_SHA" = "$RUN_SHA" ] || gate "APPROVED_REDEPLOY_SHA is not RUN_SHA"
ST="$(git --no-pager status --porcelain --untracked-files=all < /dev/null)" || bad "git status failed"
[ -z "$ST" ] || bad "the run tree is not clean at RUN_SHA"
[ ! -e data ] && [ ! -L data ] || bad "the run tree has a data entry"
[ -f "$MAIN_ENV" ] || bad "no MAIN_ENV file"
[[ $MAIN_DATA == /* ]] || bad "MAIN_DATA is not an absolute path"
[ -f "$MAIN_DATA/manifest.json" ] || bad "no manifest in MAIN_DATA"
[ -f "$MAIN_DATA/semantic/databricks/deploy_plan.json" ] || bad "no current compile in MAIN_DATA"
[[ $MANIFEST_SHA =~ ^[0123456789abcdef]{64}$ ]] || bad "MANIFEST_SHA is not 64 lowercase hex"
R="$SCRATCH/redeploy"; L="$R/log.txt"; C="$R/compile"
[ ! -e "$R" ] || bad "$R exists from an earlier redeploy"
source "$HERE/lib.sh" || bad "lib.sh"
[ -n "${START_TAG:-}" ] || gate "lib.sh sets no START_TAG"
TAGC="$(git --no-pager rev-parse --verify -q "refs/tags/$START_TAG^{commit}" < /dev/null)" || gate "no tag $START_TAG"
[ "$TAGC" = "$RUN_SHA" ] || gate "tag $START_TAG is not RUN_SHA"
mkdir -p "$R" || bad "cannot make $R"
step() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >> "$L"; }
stop() { step "STOP $*"; exit 1; }
sqlh() { find "$1/sql" -maxdepth 1 -type f -name '*.sql' -print0 < /dev/null | LC_ALL=C sort -z | xargs -0 cat \
  | shasum -a 256 | cut -d' ' -f1; }
sqln() { find "$1/sql" -maxdepth 1 -type f -name '*.sql' < /dev/null | wc -l | tr -d ' '; }
planh() { shasum -a 256 "$1/deploy_plan.json" < /dev/null | cut -d' ' -f1; }
treeok() { [ -z "$(git --no-pager status --porcelain --untracked-files=all < /dev/null)" ] || stop "tree changed, $1"; }
step "tree $(pwd -P), HEAD $RUN_SHA, tag $START_TAG, approved sha match, clean, no data entry"
# Step 1: compile from the clean tree.
MSHA="$(shasum -a 256 "$MAIN_DATA/manifest.json" < /dev/null | cut -d' ' -f1)" || stop "manifest sha256"
[ "$MSHA" = "$MANIFEST_SHA" ] || stop "manifest sha256 $MSHA is not MANIFEST_SHA"
MH="$(jq -er .manifest_hash "$MAIN_DATA/manifest.json" < /dev/null)" || stop "manifest_hash"
[ "$MH" = "$MANIFEST_HASH" ] || stop "manifest_hash $MH is not $MANIFEST_HASH"
step "manifest sha256 $MSHA, manifest_hash $MH"
CERT_SHA=bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1
"$T" 900 uv sync --locked < /dev/null || stop "uv sync --locked exit $?"
CERT="$(.venv/bin/python -I -c 'import certifi; print(certifi.where())' < /dev/null)" || stop "certifi path"
[ "$(shasum -a 256 "$CERT" < /dev/null | cut -d' ' -f1)" = "$CERT_SHA" ] || stop "cert bundle hash"
E=(env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE
   PHARMA_ENV_FILE="$MAIN_ENV" SSL_CERT_FILE="$CERT" DATABRICKS_CONFIG_PROFILE="$DBX_PROFILE")
"${E[@]}" "$T" 900 uv run pharma-dbx compile --manifest "$MAIN_DATA/manifest.json" --data "$MAIN_DATA" \
  --out "$C" > "$R/compile.out" 2>&1 < /dev/null || stop "compile exit $?"
treeok "compile"
step "compile ok, compile.out sha256 $(shasum -a 256 "$R/compile.out" | cut -d' ' -f1)"
# Step 2: the compile must match the committed snapshot.
DSNAP="$(jq -er .layer_snapshot semantic/databricks/snapshot.json < /dev/null)" || stop "arm D hash"
GREF="$(jq -er .parts.genie_space semantic/databricks/snapshot.json < /dev/null)" || stop "genie ref"
CSNAP="$(jq -er .layer_snapshot "$C/snapshot.json" < /dev/null)" || stop "compile snapshot"
CGEN="$(jq -er .parts.genie_space "$C/snapshot.json" < /dev/null)" || stop "compile genie part"
[ "$CSNAP" = "$DSNAP" ] && [ "$CGEN" = "$GREF" ] \
  || stop "compile snapshot $CSNAP genie $CGEN, committed $DSNAP genie $GREF, no-match"
step "compile snapshot $CSNAP, genie $CGEN, match"
# Step 3: pins over the real compile.
NSQL="$(sqln "$C")"; [ "$NSQL" -gt 0 ] || stop "no sql files in the compile"
SQLH="$(sqlh "$C")" || stop "sql hash"; PLANH="$(planh "$C")" || stop "plan hash"
step "pins: $NSQL sql files sha256 $SQLH, deploy plan sha256 $PLANH"
# Step 4: delta report against the current compile, hashes and counts only.
O="$MAIN_DATA/semantic/databricks"
OSNAP="$(jq -er .layer_snapshot "$O/snapshot.json" < /dev/null)" || stop "current snapshot"
[[ $OSNAP =~ ^sha256:[0123456789abcdef]{64}$ ]] || stop "current snapshot shape"
OLD8="${OSNAP:7:8}"; OPLANH="$(planh "$O")" || stop "current plan hash"
steps() { jq -r '.steps[] | "\(.section)\t\(.kind // "api")\t\(tojson | @base64)"' "$1" < /dev/null \
  | while IFS=$'\t' read -r s k b; do printf '%s\t%s\t%s\n' "$s" "$k" "$(printf '%s' "$b" | shasum -a 256 | cut -d' ' -f1)"; done \
  | LC_ALL=C sort; }
steps "$O/deploy_plan.json" > "$R/steps-old.tsv" || stop "old steps"
steps "$C/deploy_plan.json" > "$R/steps-new.tsv" || stop "new steps"
{ echo "current snapshot $OSNAP, plan sha256 $OPLANH"; echo "compile snapshot $CSNAP, plan sha256 $PLANH"
  echo "removed or changed steps by section:"; LC_ALL=C comm -23 "$R/steps-old.tsv" "$R/steps-new.tsv" | cut -f1,2 | uniq -c
  echo "added or changed steps by section:"; LC_ALL=C comm -13 "$R/steps-old.tsv" "$R/steps-new.tsv" | cut -f1,2 | uniq -c
  echo "files:"; (cd "$O" && find . -type f -print0; cd "$C" && find . -type f -print0) < /dev/null | LC_ALL=C sort -zu \
  | while IFS= read -r -d '' f; do
    if [ ! -f "$O/$f" ]; then echo "added $f"; elif [ ! -f "$C/$f" ]; then echo "removed $f"
    elif ! cmp -s "$O/$f" "$C/$f"; then echo "changed $f"; fi; done
} > "$R/delta.txt" || stop "delta report"
NSQLD="$(LC_ALL=C comm -3 "$R/steps-old.tsv" "$R/steps-new.tsv" \
  | awk -F'\t' '{ k = ($1 == "" ? $3 : $2) } k == "sql"' | wc -l | tr -d ' ')" || stop "sql step diff"
if [ "$NSQLD" -gt 0 ]; then VALIDATE=yes; else VALIDATE=no; fi
step "delta report delta.txt sha256 $(shasum -a 256 "$R/delta.txt" | cut -d' ' -f1), current $OSNAP, $NSQLD sql step lines differ, validate $VALIDATE"
# Step 5: dry run, with no live call. Pages stay out, as in the current deploy.
SECTIONS=("--only build" "--only metadata" "--section domains" "--section genie")
CFG="$("${E[@]}" "$T" 120 uv run python -I -c 'import hashlib, os
from pharma_settings import load_env
load_env()
v = os.environ.get("PHARMA_GENIE_SPACE_ID", "")
print(hashlib.sha256((v + "\n").encode()).hexdigest() if v else "unset")' < /dev/null)" || stop "configured id hash"
[[ $CFG =~ ^[0123456789abcdef]{64}$ ]] || stop "PHARMA_GENIE_SPACE_ID not set, deploy would create a new space"
step "configured space id set"
if [ "$VALIDATE" = yes ]; then
  "${E[@]}" "$T" 300 uv run pharma-dbx validate --dry-run --plan "$C/deploy_plan.json" \
    >> "$R/dry-run.out" 2>&1 < /dev/null || stop "validate dry run exit $?"
fi
for s in "${SECTIONS[@]}"; do
  # shellcheck disable=SC2086
  "${E[@]}" "$T" 300 uv run pharma-dbx deploy --dry-run --plan "$C/deploy_plan.json" $s \
    >> "$R/dry-run.out" 2>&1 < /dev/null || stop "dry run $s exit $?"
done
treeok "dry run"
step "dry run ok, dry-run.out sha256 $(shasum -a 256 "$R/dry-run.out" | cut -d' ' -f1)"
# Step 6: live, from the RUN_SHA tree with no data entry.
[ ! -e data ] && [ ! -L data ] || stop "data entry before the live steps"
step "no data entry, grants will read the committed Genie space"
if [ "$VALIDATE" = yes ]; then
  "${E[@]}" "$T" 1800 uv run pharma-dbx validate --plan "$C/deploy_plan.json" --profile "$DBX_PROFILE" \
    >> "$R/deploy.out" 2>> "$R/deploy.err" < /dev/null || stop "validate exit $?"
  step "validate ok"
fi
for s in "${SECTIONS[@]}"; do
  # shellcheck disable=SC2086
  "${E[@]}" "$T" 1800 uv run pharma-dbx deploy --plan "$C/deploy_plan.json" --profile "$DBX_PROFILE" $s \
    >> "$R/deploy.out" 2>> "$R/deploy.err" < /dev/null || stop "deploy $s exit $?"
  step "deploy $s ok"
done
CR=0; grep -qF "Genie space created" "$R/deploy.out" < /dev/null || CR=$?
[ "$CR" -eq 1 ] || stop "deploy.out has a created Genie line, or grep exit $CR"
treeok "deploy"
step "deploy ok, no created Genie line, deploy.out sha256 $(shasum -a 256 "$R/deploy.out" | cut -d' ' -f1)"
"${E[@]}" "$T" 1800 uv run pharma-infra databricks grants > "$R/grants.out" 2>&1 < /dev/null || stop "grants exit $?"
treeok "grants"
step "grants ok, grants.out sha256 $(shasum -a 256 "$R/grants.out" | cut -d' ' -f1)"
"${E[@]}" "$T" 300 uv run pharma-dbx genie-export --profile "$DBX_PROFILE" --out "$R/genie-live.json" < /dev/null || stop "genie export exit $?"
"${E[@]}" "$T" 300 uv run pharma-dbx snapshot --dir "$C" \
  --serialized-space "$R/genie-live.json" > "$R/genie-live.snapshot.json" < /dev/null || stop "genie hash exit $?"
GLIVE="$(jq -er .parts.genie_space "$R/genie-live.snapshot.json" < /dev/null)" || stop "genie live part"
[ "$GLIVE" = "$GREF" ] || stop "live part $GLIVE, ref $GREF, no-match"
step "live part $GLIVE, ref $GREF, match"
# Step 7: back up the current compile, swap in the new one, link data.
B="$R/before-$OLD8"
[ ! -e "$MAIN_DATA/semantic/.databricks.new" ] || stop "MAIN_DATA has a .databricks.new from an earlier swap"
cp -Rp "$C" "$MAIN_DATA/semantic/.databricks.new" || stop "copy compile into MAIN_DATA"
mv "$O" "$B" || stop "back up current compile"
mv "$MAIN_DATA/semantic/.databricks.new" "$O" || stop "swap in new compile, backup at $B"
step "backup $B, snapshot $OSNAP, plan sha256 $OPLANH"
ln -s "$MAIN_DATA" data || stop "data link"
# No treeok after this line: the untracked data link shows as "?? data" and would trip it.
[ -L data ] && [ "$(readlink data)" = "$MAIN_DATA" ] || stop "data link target"
[ "$(planh data/semantic/databricks)" = "$PLANH" ] || stop "linked plan sha256 is not the pin"
[ "$(sqlh data/semantic/databricks)" = "$SQLH" ] || stop "linked sql sha256 is not the pin"
[ "$(jq -er .layer_snapshot data/semantic/databricks/snapshot.json < /dev/null)" = "$DSNAP" ] || stop "linked snapshot"
printf '%s\n' "$CFG" > "$R/space-id.sha256" || stop "space id hash file"
step "data linked to MAIN_DATA, plan, sql and snapshot pins match"
```

- **Start gate:** `APPROVED_REDEPLOY_SHA` is the commit the user approves in the redeploy dialog. It must equal `RUN_SHA`. The commit of tag `b1-start-2026-11-26` must equal both. sem1 ruled this gate. `START_TAG` comes from `lib.sh`, shared with `phase.sh`, so the tag check runs right after `lib.sh` is sourced. The whole tree is already checked clean at `RUN_SHA` by then, so `lib.sh` is the tagged one. A gate failure prints one line and exits 2. It runs before the first log line, so no step runs before the tag, not even the offline compile.
- **Checks before the log:** The location, `RUN_SHA`, start gate, whole-tree clean, no `data` entry, `MAIN_ENV`, `MAIN_DATA`, `MANIFEST_SHA` and folder checks run before `lib.sh` is sourced and before the first log line, as in `phase.sh`. A changed `lib.sh` therefore never runs. The reference code shows the shared functions inline.
- **Inputs:** `MAIN_DATA` is the absolute path of the main checkout's `data/`. `MANIFEST_SHA` is the manifest's sha256, from the user's redeploy dialog. `MANIFEST_HASH` is fixed in the script. Both go in the freeze.
- **Clean checkout:** The redeploy stops unless HEAD is `RUN_SHA` and the whole tree is clean. It checks the tree again after the compile, the dry run, the deploy and the grants. The first log line gives the tree path and HEAD.
- **Explicit plan:** Every deploy and validate call passes `--plan "$C/deploy_plan.json"`, so `_compiled_out()` cannot pick a plan under `data/`. `_load_plan` also refuses a plan whose resource names differ from the active environment.
- **Read only:** Steps 1 to 6 only read `$MAIN_DATA`. The compile writes to `$SCRATCH/redeploy/compile`. The script checks the tree after each step that runs a tool.
- **Snapshot check:** Step 2 stops unless the compile's `layer_snapshot` equals `DSNAP` and its Genie part equals `GREF`. Both come from the committed `semantic/databricks/snapshot.json`. Any difference goes to sem1.
- **Pins:** The pins are the manifest sha256, `manifest_hash`, the compile's `deploy_plan.json` sha256 and the SQL pin over the compile's `sql/*.sql`. The SQL pin sorts the file names with `LC_ALL=C`. The script stops on zero SQL files. The pins go in the log lines and the freeze.
- **Deploy input:** The deploy runs the SQL embedded in `deploy_plan.json`. It does not read `sql/*.sql`. So the plan pin pins the real deploy input. The SQL pin stays too. sem1 ruled both.
- **Delta report:** `delta.txt` compares the compile with the current `$MAIN_DATA/semantic/databricks`. It gives step counts by section and kind, from one sha256 per plan step, and the names of added, removed and changed files. It holds no SQL text and no reference-row value. When any SQL step differs, `pharma-dbx validate` joins the dry run and the live steps, before the deploy.
- **Pages:** Pages stay out, as in the current deploy. `select_steps` in `deploy.py:166-202` has no exclude filter. So the script runs `--only build`, `--only metadata`, `--section domains` and `--section genie`. That is the list in `docs/runbooks/fabric-databricks.md` step 15 and `docs/pipeline.md:100`. The knowledge phase holds the 56 page steps, 7 domain steps and the one Genie step.
- **One identity:** `E` sets `DATABRICKS_CONFIG_PROFILE="$DBX_PROFILE"`, and the shell value wins over `load_env`. So the grants rerun uses the same profile as the deploy. `genie-export` also gets `--profile "$DBX_PROFILE"`. Every live step then runs as the catalog owner the runbook expects. This is fab1's S1.
- **Runbook vars:** The dry run and the deploy take `WAREHOUSE_ID`, `PARENT_PATH` and `GENIE_SPACE_ID` from `MAIN_ENV`. `cli.py:55-60` maps `DATABRICKS_WAREHOUSE_ID`, `GENIE_PARENT_PATH` and `PHARMA_GENIE_SPACE_ID` to them. No `--var` is passed. `PAGE_OWNER_ID` is only for pages.
- **Configured id:** The script reads `PHARMA_GENIE_SPACE_ID` through `pharma_settings.load_env`, the same loader every console script uses. It prints only the id's sha256, or `unset`. An unset id stops before the dry run, with "PHARMA_GENIE_SPACE_ID not set, deploy would create a new space". It never prints the value.
- **Same space:** At 266c29f, `_upsert_genie` in `deploy_live.py:334-347` updates the space that `GENIE_SPACE_VAR` names when it is set. The script parses no id from `deploy.out`. Parsing prose output is what `CLAUDE.md` bars. sem1 ruled this.
- **Id proof:** The live check after the grants exports the configured space and hashes it. If the deploy had written any other space, the configured space would still hold the old content, and the check would stop.
- **Created guard:** The script stops when `deploy.out` holds the fixed string `Genie space created`, or when grep fails. It reads no value. fab1 and sem1 kept it, with no pin test.
- **Grants:** Step 13 of `docs/runbooks/setup-databricks.md` reruns `pharma-infra databricks grants` after the Genie deploy. `grants.py:48-50` prefers `data/semantic/databricks/genie/serialized_space.json` and then the committed copy. Step 6 runs with no `data` entry, so grants reads the committed file. Step 2 proved that file has the same canonical hash as the deployed one. `grants.out` prints the space id, so it stays in scratch. This is fab1's A1.
- **Export format:** `genie-export` writes `{"serialized_space": "<json string>"}` and nothing else. It reads `PHARMA_GENIE_SPACE_ID` through `GENIE_SPACE_VAR`, the value arm D's tools read. So a matching part proves that the space the tools point at holds `RUN_SHA`'s Genie content. sem1 ruled this.
- **Live check dir:** The snapshot call passes `--dir "$C"`, the deployed compile. `--dir` is explicit, so `_compiled_out()` never guesses. sem1 ruled this.
- **Swap:** Step 7 runs only after step 6 matches. It copies the compile next to the current one, moves the current one to `$SCRATCH/redeploy/before-<8 hex>`, then moves the copy into place. Only `$MAIN_DATA/semantic/databricks` changes. Nothing runs `rm -rf`. The script computes the 8 hex characters at run time from the `snapshot.json` it is about to replace. sem1 ruled this. sem1 expects `4a8003c3` today. The run confirms it, and no script holds it.
- **Data link:** Step 7 then runs `ln -s "$MAIN_DATA" data` in the run tree. It checks the link target and the plan, SQL and snapshot pins through the link. sem1 ruled this as fab1's option (a).
- **Space id hash:** `space-id.sha256` holds the configured id's sha256, for the freeze only. It is written last, after the link pins match. No log holds the id.
- **Deploy output:** `deploy.out`, `deploy.err`, `dry-run.out`, `compile.out` and `grants.out` stay in scratch. They can hold the host, the space id or SQL text. The log and the freeze give only their sha256.
- **Tests:** sem4's tests use a stub `uv` and make no live call. They cover each stop, the delta report on a changed and an unchanged plan, the `validate` switch and the swap.
- **Commit:** `redeploy-d.sh` is its own commit after the `phase.sh` commits. fab1 reviews it. It merges to main as code only, before the start tag. The user ruled that the tag waits for it. Nobody runs it before the tag.
- **Approval:** The compile reads real data, the deploy and the grants are live writes, and the export is a live read. The user approves them through fab2 in one dialog after the start tag. Only the operator runs the script.

## P0: smoke on the merged main

P0 proves that the whole Stage 1 path runs on main. The path is the arm N reset, the run, `grade`, `audit`, `scores` and `report`.

- **Starts when:** Every merge has been reviewed, worktrees and branches are cleaned up, main is tagged `b1-start-2026-11-26`, `RUN_SHA` is the tag commit, and the user has approved P0. The arm D redeploy has also ended with "data linked to MAIN_DATA, plan, sql and snapshot pins match" in its log.
- **Export tool first:** `pharma-dbx genie-export` merges to main before `RUN_SHA` is set. sem3 builds it, with a recorded-fixture test first, and fab1 reviews it. sem1 ruled this.
- **Reported as:** The results report gives P0 one pass or fail line. Its scores are not reported.
- **P0 approval text:** "P0: 9 runs, Q1, Q7 and Q8 × arms W, D and N, once, on main. Spend cap $6 per block by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 9 grader calls, $6.20 in all at the default cap. It includes one live write to Aura instance 1: `pharma-neo reset --expect-db-id`, which wipes and rebuilds the scored graph. Aura is not paused or deleted. It also makes one live read-only Genie export before the first paid call."
- **Size:** P0 has 9 runs: Q1, Q7 and Q8, times arms W, D and N, once.
- **Who runs it:** P0 includes a reset, and only the operator runs a reset. So the operator runs `phase.sh` with `PHASE=P0`, not a session. The same holds for MB1 and B1.
- **Go:** fab2 gives the go to P1 when every P0 go rule holds and fab1's check passes.

## P1: pilot

P1 is the runbook's pilot. It runs all 14 eval questions on every arm once, for 42 runs. Its purpose is to find infra and contract bugs.

- **Starts when:** fab2 has given the go after P0, and the user has approved P1. The operator fills `docs/freeze/PILOT.md` before the first pilot call. It stays uncommitted during the phases. The "2026-11-25, run commit" change-log entry is already in main, in `docs/analysis-plan.md`.
- **P1 approval text:** "P1: the 42-run pilot, 14 eval questions × arms W, D and N, once. Spend cap $22 per block by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 42 grader calls, $22.92 in all at the default cap. This approval covers only the infra re-runs inside this batch. A whole new pilot, such as one after a layer fix, needs its own approval. It also makes one live read-only Genie export before the first paid call."
- **Fixes:** A fix found in P1 applies to every arm. It goes in the analysis-plan change log. A new pilot then runs as `PILOT2`, after its own approval.
- **Layer change:** If the pilot forces a layer change, the holdout set is rewritten before B1, and the new pilot needs its own approval. If the pilot forces no layer change, nothing is rewritten.
- **Reported as:** P1 scores do not go in the results report. The report names the pilot as a tuning step and gives its run count and infra counts only.
- **Demo:** Whether the pilot also serves as the demo is the user's call. fab2 brings it in the next dialog. Until the user answers, the pilot is not a demo.
- **Freeze fields:** `docs/freeze/PILOT.md` and `docs/freeze/B1.md` hold the same fields, so the two can be compared field by field. No field may hold a secret value.
  - **Run commit:** The file gives the full main commit sha.
  - **Grader:** The file gives the grader pin, 2df17b6, and the main commit it is ported into. It also says the flags check passed. That check covers `grade --max-calls` and `grade --run-id`, and `--key`, `--holdout-key` and `--questions` on both `grade` and `scores`.
  - **Key and question files:** The file gives the sha256 of `KEY`, `HKEY`, `QS` and `HQS` from `inputs.sha256`. It gives hashes only, never contents.
  - **Arm D hash:** The file gives `layer_snapshot` from `semantic/databricks/snapshot.json` at the run commit.
  - **Arm N reference:** The file gives the post-reset arm N hash the phases compare against.
  - **TLS:** The file gives the certifi version, the bundle path from the log, the bundle sha256 and the scope. `SSL_CERT_FILE` is set process-wide for every step, as sem1's TLS ruling says.
  - **Script and watcher:** The file gives the repo paths and the exact command lines of `scripts/runs/phase.sh` and the watcher.
  - **Arm D deploy:** The file gives the deploy commit, which must equal the run commit. It gives the deploy log path in scratch and the sha256 of `log.txt` and `deploy.out`.
  - **SQL and plan pins:** The file gives the SQL pin and the `deploy_plan.json` sha256 from the redeploy log, with the SQL pin's one-line command.
  - **Genie space:** The file gives the sha256 of the Genie space id, from `space-id.sha256`. It gives the live Genie part and says it matched the committed part. The id itself stays in `MAIN_ENV`, unless sem1 rules that the id is not sensitive.
- **Pilot freeze:** Before the first pilot call, the operator records `docs/freeze/PILOT.md` with the freeze fields. Its arm N reference is P0's post-reset hash. The "Flags or certificate" stop rule checks P1 against this file.
- **Freeze:** After a clean pilot and before MB1, the operator records `docs/freeze/B1.md` with the freeze fields, at the main commit. Its arm N reference is B1 block 1's post-reset hash, added from the B1 log. B1.md also has a per-block table, filled from the B1 log after the script ends. No freeze file and no MB1 or B1 result is committed during the phases. Committing them is one step after B1 ends, and it needs its own user approval. sem1 ruled this. If the pilot forces a layer change, the layer change rules below apply. The new pilot then gets its own file, `docs/freeze/PILOT2.md`, under the Q2 and S3 rules. Step 8 checks the holdout set.
  - **Layer change:** A layer change found by the pilot is a code change. It goes through a branch, fab1 review, a merge to main and its own user-approved push.
  - **New run commit:** The new pushed commit becomes `RUN_SHA` in a new plan revision, under the Q2 and S3 rules. B1.md names it. HEAD then equals the new `RUN_SHA` for every later phase.
  - **Only before B1:** This is allowed only before the first scored B1 call. After that, a layer change is not allowed mid-B1. The phase stops, and the case goes to sem1 and then the user.
  - **One commit per batch:** Mixed `RUN_SHA` values inside one batch are never allowed.
- **B1-slice record:** `docs/freeze/B1-slice.md` stays as the B1S slice record. It gains one dated line: the rule that nothing merges before the pilot and full benchmark are scored is superseded by the Stage 1 move to main, per sem1's ruling.
- **Go:** fab2 gives the go to MB1 when every P1 go rule holds, the freeze is recorded, and fab1's check passes.

## MB1: mini-B1

MB1 tests the B1 path at small size before the paid B1 runs. It runs 6 questions on every arm in 2 blocks of one replicate, for 36 runs. Its scores are not reported.

- **Purpose:** MB1 tests the holdout path, the holdout audit, the multi-block steps and scoring across repeats. The multi-block steps are the hash match, the order check and the input-hash check.
- **Questions:** MB1 runs Q1, Q8, Q11, Q14, H5 and H6. sem1 approved them. Together they run every scoring path at least once.
  - **Numeric tolerance:** Q1 is a parity question with a numeric tolerance.
  - **Governance refusal and SQL cap:** Q8 is a governance question, so it tests the refusal and the SQL cap.
  - **Fact grading on wording:** Q11 is a deep-traversal question that is graded on its facts.
  - **Memory:** Q14 is the memory question.
  - **Cross-platform and holdout:** H5 is a cross-platform holdout question. H6 is a governance-subtle holdout question.
  - **No holdout SQL cap:** A holdout run with a SQL cap is not required, because rez's synthetic tests cover the redaction. Nobody reads the holdout key to check.
- **Size:** Each block has 18 runs: 6 questions × arms W, D and N. Two blocks give 36 runs.
- **Seed:** MB1 uses seed 7, the B1 seed, so it runs the same schedule code as B1. This is my choice, and fab1 checks it.
- **Reset:** MB1 resets once, before block 1. Block 2 checks the arm N hash against block 1's and makes no write.
- **Inputs file:** MB1 writes its own `docs/freeze/MB1.inputs.sha256`. It does not reuse B1's file.
- **Starts when:** fab2 has given the go after P1, `docs/freeze/B1.md` is recorded, and the user has approved MB1.
- **MB1 approval text:** "MB1: 36 runs in 2 blocks, Q1, Q8, Q11, Q14, H5 and H6 × arms W, D and N, one replicate per block. Spend cap $15 per block above the spend so far by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 36 grader calls, $30.79 in all at the default cap. Block 1 starts with one live write to Aura instance 1: `pharma-neo reset --expect-db-id`, which wipes and rebuilds the scored graph. Block 2 checks the graph hash and makes no write. Aura is not paused or deleted. It also makes one live read-only Genie export before the first paid call. A resume makes one more."
- **Reported as:** The results report gives MB1 one pass or fail line, its run count and its infra counts. Its scores are not reported.
- **Fix after MB1:** A fix found in MB1 is a code change, so it changes the run commit. What must rerun after such a fix is a design point for sem1.
- **Go:** fab2 gives the go to B1 when `phase.sh` with `PHASE=MB1` exits 0 and fab1's check passes.

## B1: one script, five blocks

Each block runs one replicate of all 20 questions on every arm, for 60 runs. Five blocks give the 300 runs of B1. One script run does all five.

- **Order:** The schedule seeds each replicate block on its own, with the string `"<seed>:<replicate>"`. So `--replicates k` gives the same first k blocks as `--replicates 5`. The block runs therefore keep the exact seeded order of one 300-run batch. Only the time gaps between blocks change.
- **Order check:** The code already guarantees the order. The script's offline order check confirms it for all five blocks before block 1.
- **Reset:** `pharma-neo reset --expect-db-id` runs once, before block 1. Blocks 2 to 5 run `pharma-neo snapshot` first and stop if the hash differs from block 1's post-reset hash. This is the user's choice.
- **Self-checks:** After each block, the script checks the go rules itself and stops on any failure. They cover the run exit code, the finished count, the infra count, the grade rows, the hashes, the holdout audit and the spend.
- **Freeze table:** After the script ends, the operator fills the table in `docs/freeze/B1.md` from the log. Each row gives the block, commit, start and end time in UTC, and the arm N hashes.
- **No change between blocks:** No layer, prompt, key, config or code change happens between blocks, for any reason. If something seems to need one, the phase stops and the point goes to sem1.
- **Drift:** The drift table still compares early replicates with late ones. Its window is the full block span. The report gives each block's start and end time in UTC, and the drift table says so.
- **Starts when:** The user has approved the B1 total, $156.60 at the default cap, and fab2 has given the go after MB1.
- **B1 approval text:** "B1: five blocks of 60 runs, 20 questions × arms W, D and N, one replicate per block, in one script run. Spend cap $30 per block above the spend so far by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 60 grader calls per block, $156.60 in all at the default cap. Block 1 starts with one live write to Aura instance 1: `pharma-neo reset --expect-db-id`, which wipes and rebuilds the scored graph. Blocks 2 to 5 check the graph hash and make no write. Aura is not paused or deleted. It also makes one live read-only Genie export before the first paid call. A resume makes one more."
- **Stop inside B1:** A stop ends the script. The next step waits for fab2's go, and a resume uses `START_BLOCK`.
- **After block 5:** `report` on all 300 runs gives the B1 result.
- **Results format:** The results stay JSONL and CSV. An analysis export comes after B1. The user picks its format then.

### Guards removed in revision 12

The user asked to drop the guards that existed only for hand-started blocks. These are gone:

- **Block phases:** The phase names P2 to P6 are gone. So is the `K` input and the check that paired `BATCH` with `K`. The script sets `K` itself.
- **NREF for blocks:** Blocks 2 to 5 no longer take `NREF` as an input, so its input shape check for them is gone. The script holds `NREF` from block 1. A resume reads it from the nref file and checks its shape there.
- **Reset per block:** The reset before blocks 2 to 5 is gone, with its "before reset" clean and `in_check`. The block-start clean and `in_check` take their place.
- **P2 rerun branch:** The branch that let a P2 rerun find the freeze input file and check it is gone. A fresh start now needs no freeze file, and a resume uses `START_BLOCK`.
- **Go between blocks:** fab2's and fab1's go between blocks is gone. The script's checks after each block replace it.
- **Operator row per block:** The operator's freeze-table row after each block is gone. The operator fills the rows from the log after the script.
- **Phase values as inputs:** `BATCH`, `PLANNED`, `CAP`, `TIMEOUT`, `SEED` and `SELECT` are no longer inputs. The phase `case` sets them. This is my change, not a ruling, and fab1 reviews it. Revision 23 adds `CAP_USD` back as an optional override of the default cap, per the user.

### Removed in revision 13

sem1's rulings on revision 12 remove these:

- **Run commit line:** The `RUN_SHA` placeholder line is gone. `RUN_SHA` is a required input.
- **Cert input:** The `CERT` input is gone. The script takes the path from the run venv.
- **Count step:** The `grade --max-calls 0` call and its grep on the count line are gone. The jq count replaces them.
- **Reset wrapper:** The reset wrapper is gone from the script list. `phase.sh` calls `uv run pharma-neo reset` directly.
- **Module call:** `python -m pharma_eval.scoring.holdout_audit` is gone. The script calls `pharma-score holdout-audit`.
- **Audit output in the log:** The holdout audit's stdout no longer goes to `log.txt`. It goes to one file per call in `$D`.
- **Separate phase scripts:** P0, P1, MB1 and B1 no longer have their own scripts. `doq-scratch/p0/p0.sh` is superseded by `phase.sh` with `PHASE=P0`.

## Go rules for every phase

All of these must hold before the next phase starts. For MB1 and B1, the script checks them after each block.

- **Run exit:** The runner exits 0. The block's finished runs equal `PLANNED`.
- **Infra:** No run ends as `infra_error` after its retries. Infra attempts stay at or under 10% of the block's runs. That allows 0 in P0, 4 in P1, 1 in an MB1 block and 6 in a B1 block. An infra attempt that a retry passed is valid data. It is logged and counted, and the report lists every infra attempt.
- **Grades:** `grades.jsonl` holds one row for each completed run, and every `grade` step exits 0.
- **Scores:** `scores` writes one row for each run. The finished runs number `PLANNED × K`, every arm has a run, and every `manifest_hash` is one 64-hex value. Every arm D and arm N `layer_snapshot` equals the phase reference.
- **Report:** `report` writes `report.md` after the last block.
- **Arm N graph:** Each block's before hash equals `NREF`, and its after hash equals its before hash.
- **Spend:** The spend stays under each block's cap.
- **Holdout audit:** The holdout audit passes after each MB1 and B1 block and after the report. P0 and P1 pass no `--holdout-questions`, so they run no holdout question and have no holdout audit.
- **Context too long:** Each `context_too_long` run is counted in the log and listed in the phase note. It is a result, not a stop.

## Stop rules for every phase

Any one of these stops the phase. The next step waits for a ruling from fab2, or from sem1 on a design point.

- **Infra error:** A run ends as `infra_error` after its retries, so the runner exits 3. Or infra attempts exceed 10% of the block's runs.
- **Batch stop:** The runner exits 2, as on a refused model request or an expired login.
- **TLS error:** Any call fails on a TLS error. Nobody retries it with `--rerun-infra`. This is the rule in the certificate notes.
- **Cost:** The watcher sends SIGINT because the spend reached the cap.
- **Timeout:** A step exits 124.
- **Grader failure:** A `grade` step exits non-zero, a reply does not parse, or a grade row is missing.
- **Holdout:** The holdout audit fails, or `grade` or `scores` stops on a holdout flag mismatch.
- **Arm N hash:** The before hash differs from `NREF`, or the after hash differs from the before hash. A hash that differs from the B1S or MB1 reference is logged, not a stop.
- **Reset failure:** `pharma-neo reset` exits non-zero. Nobody retries it. The graph is treated as possibly wiped, and sem1 and fab2 are told.
- **Phase name:** The phase name is not on the allow-list.
- **Start or resume:** A fresh start finds state from an earlier start. Or a resume finds no nref file, a bad nref shape, a missing done marker or a done marker for its own block. Or `NREF` or `CERT` is set against the phase's rule, or `RUN_SHA` is not HEAD. A bad nref file or a resume hash mismatch never leads to a second reset. The operator starts a new batch after a ruling.
- **Change needed:** Something between blocks seems to need a layer, prompt, key, config or code change.
- **Freeze hashes:** A run's hashes do not equal the phase reference.
- **Flags or certificate:** The `grade`, `scores` or `holdout-audit` flags are missing, a key or question file is missing, or the certifi bundle's hash is wrong.
- **Inputs changed:** An MB1 or B1 check against its `docs/freeze/<BATCH>.inputs.sha256` fails.
- **Redeploy:** A redeploy gate, manifest pin, snapshot check, dry run, deploy, grants or link pin stops. A compile whose snapshot differs from the committed one goes to sem1. Nobody edits the compile, the manifest or the committed snapshot to make it pass.
- **Data link:** `phase.sh` finds no `data` link to `MAIN_DATA`, a deploy plan sha256 other than `DEPLOY_PLAN_SHA`, or a linked snapshot other than `DSNAP`.
- **Live Genie:** The live Genie part differs from the committed part, at the redeploy or at a `phase.sh` start. Or the redeploy finds `PHARMA_GENIE_SPACE_ID` unset, or `deploy.out` has a created Genie line. Nobody redeploys arm D or repoints the config to clear it during a batch. The case goes to fab2, and to sem1 on a design point.

## Who approves what

- **Paid spend:** The user approves P0, P1, MB1 and the B1 total, through fab2. Each approval uses the text and figure in its phase section. An approval with a typed `CAP_USD` covers the figure at that cap. No ruling in this plan is an approval.
- **Aura write:** The P0, MB1 and B1 approvals each name one live Aura write.
- **Go between phases:** fab2 gives each go after fab1 checks the phase output.
- **Stops and resumes:** fab2 rules on an infra or grader stop and gives the go for a resume. sem1 rules on a design stop.
- **Writes to Aura:** Only the operator runs a reset. Aura is never paused or deleted.
- **Arm D redeploy:** The user approves the redeploy through fab2, in one dialog after the start tag. The dialog covers the real-data compile, the read of `data/semantic/`, the live deploy, the grants rerun and the live Genie export. It names `APPROVED_REDEPLOY_SHA` and `MANIFEST_SHA`. Only the operator runs the redeploy.

## Rulings

- **fab2 rulings:** sem1 confirmed fab2's S2, S3 and S4 rulings as written. S2 is the infra rule in the go and stop rules. S3 is the line in the P1 approval text. S4 makes `pharma-neo reset --expect-db-id` the reset on main, named as a live Aura write in each approval.
- **Q1, run commit:** sem1 chose Option B. Every phase runs from the merged main tip, because 620023f cannot run the Stage 1 grader. `docs/freeze/B1.md` is recorded at the main commit. `docs/freeze/B1-slice.md` stays as the B1S record, with one dated superseded line.
- **Q2, holdout rewrite:** The rule still applies. A layer change forced by the pilot means a holdout rewrite before B1 and a new pilot approval.
- **Q3, pilot scores:** P1 and P0 scores are not reported. The report names the pilot as a tuning step with its run and infra counts, and gives P0 one pass or fail line. The demo question is the user's.
- **Q4, interleave and drift:** The seeded blocks stay. The drift window is the full block span, and the report gives each block's UTC start and end. Per-block scoring is for operational checks only. Nothing changes between blocks. The report is built once, after block 5.
- **Pilot freeze file:** sem1 ruled that the pilot gets its own file, `docs/freeze/PILOT.md`, written before the first pilot call. `docs/freeze/B1.md` is written after a clean pilot and before MB1.
- **Q5, reset:** The user's one-reset rule supersedes sem1's ruling that the reset runs before every block. Each batch resets once, before block 1. Every later block's hash must equal block 1's.
- **Q6, wrapper:** The user chose to move the reset wrapper and the watcher into the repo, with the phase scripts. This supersedes the ruling that they stay with the operator. sem4 builds them. sem1's rev 13 ruling then drops the reset wrapper, because `phase.sh` calls `pharma-neo reset` directly.
- **User, about 20:30Z:** No run starts until everything is merged and reviewed. The phase order is P0, P1, MB1 and B1. Each batch resets once. One script runs all B1 blocks and checks the go rules itself. The caps stay, and MB1 has its own.
- **Rev 12 rulings by sem1:** sem1 approved the MB1 questions, the holdout audit and its path, `START_BLOCK` with the nref file and done markers, one inputs file per batch, the MB1 cap and timeout, and grading after each block.
- **fab1 on rev 12:** fab1 approved rev 12 in design. Final approval waits on four fixes and on `RUN_SHA`. R1 is the empty hash check, R2 the fab2-docs-a-rb source, R3 the b1-run source and R4 the holdout audit module. Revision 13 makes all four. It also takes notes N1 and N2. Note N3, a scripted D hash compare with `B1.md`, is not taken. That compare stays fab1's manual check.
- **Rev 13 rulings by sem1:** sem1 ruled one `scripts/runs/phase.sh` chosen by `PHASE`, `RUN_SHA` as a required input, the cert from `certifi.where()`, no count step, `pharma-score holdout-audit` with its output in files, and no reset wrapper. sem1 also ruled the `START_BLOCK=1` conditions and the `--before-report` flag.
- **fab1 on rev 13:** fab1 approved rev 13 in design. P1 moves the `AURA1_DB_ID` check into the input block for a fresh start that resets. P2 pins the watcher path. Revision 14 makes both. It also takes the `MAIN_ENV` file nit. sem4's gateway amount check covers the number nit. The early `mkdir -p "$SCRATCH"` nit is not taken, because fab1 found it harmless. Final approval waits on `RUN_SHA` and rez's holdout-audit module.
- **fab1 on rev 14:** fab1 approved rev 14 and template v8 in design. P3 checks `scripts/runs` is clean at `RUN_SHA` before `lib.sh` is sourced, with the `RUN_SHA` checks moved above it. Revision 15 makes it. sem4 carries P3 in commit 2. Final approval waits on `RUN_SHA` and rez's holdout-audit module.
- **fab1 on rev 15:** fab1 approved rev 15 in design and has no more design findings. Revision 16 takes the optional nit, so a failed `git status` on `scripts/runs` stops the script, not passes as clean. Final approval waits on `RUN_SHA` and rez's holdout-audit module.
- **Watcher path:** sem1's Q2 ruling fixes the watcher at `scripts/runs/watch.sh`. sem4 named the path on 2026-11-25. The watcher is commit f4ddd21 plus fab1's F1 fix 1e09f87, on sem4's local branch `sem4-run-scripts`.
- **Rev 17 rulings by sem1:** sem1 approved a live Genie check before the first paid call, once per `phase.sh` run and on every resume. The export tool is `pharma-dbx genie-export --out <file>`, built by sem3 on the SDK's `genie.get_space`. Arm D gets one redeploy from `RUN_SHA` before P0. No D deploy runs from that check to the end of B1. Server-added fields stop the run as a design question.
- **fab1's additions, approved by sem1:** The freeze pins the SQL files at `RUN_SHA`. The check and the tools read one space id config value. The hash is canonical JSON through `snapshot_dir`, never raw bytes.
- **fab1 on rev 17:** fab1 approved rev 17 and template v9 in design. Revision 18 takes G1 option 1 for `phase.sh`, as sem1 also ruled, and nits N1, N3 and N4. N2 is moot. G1's CLI line test and the G2 round-trip risk wait on sem1 and fab2.
- **Rev 18 rulings by sem1:** sem1 kept the plan pin and the SQL pin. sem1 struck `space_id` from the export, so it stays `{"serialized_space": ...}`. The redeploy compares the deployed id with `PHARMA_GENIE_SPACE_ID` and stops on a no-match. sem4 builds `scripts/runs/redeploy-d.sh` in its own commit, fab1 reviews it, and it goes in the third push. The freeze keeps only the id's sha256.
- **Rev 19 ruling by sem1:** sem1 dropped the parse of the `cli.py:208` Genie line, so no CLI format test is needed. This replaces the rev 18 id compare. The redeploy requires `PHARMA_GENIE_SPACE_ID` before the deploy. The live part check after the deploy proves the configured space holds `RUN_SHA`'s content. A fixed-string guard stops on any created Genie line, and fab1 may drop it. G2 stands as one read-only export in the redeploy dialog, which fab2 handles. The recorded fixture comes from that first real export, with no extra call.
- **Rev 20 rulings by sem1:** sem1 ruled the seven-step redeploy: compile from the clean tree into scratch with `data/` read only, the snapshot check against `DSNAP` and `GREF`, the pins in the log and the freeze, the delta report against the current compile, the dry run, the live steps from the tree with no `data` entry, and the swap with a backup. Pages stay out, through the four split deploy calls. `pharma-dbx validate` joins only when a SQL step differs. The grants rerun reads the committed Genie file. `phase.sh` takes `MAIN_DATA`, checks the link and A2, and passes `--dir data/semantic/databricks`. sem1 also ruled the start gate: `APPROVED_REDEPLOY_SHA` equals `RUN_SHA`, and both equal the commit of tag `b1-start-2026-11-26`. The delta report and the snapshot check come from the redeploy's offline steps, run before the live steps, with nothing run ahead of time.
- **User, start tag:** The user ruled that all code merges and is reviewed, and worktrees and branches are cleaned up, before main is tagged. No deploy runs before the tag. The tag waits for `redeploy-d.sh`, built, fab1-approved and merged as code only. The arm D redeploy and every live Genie check come after the tag.
- **Rev 21 rulings by sem1:** `START_TAG=b1-start-2026-11-26` lives in `lib.sh`, used by both scripts. `phase.sh` requires `RUN_SHA` == HEAD == the tag commit and exits 2 otherwise. `redeploy-d.sh` computes `before-<8 hex>` at run time from the snapshot it replaces. Gate failures exit 2 in both scripts. Other checks before the log exit 1.
- **fab1 on rev 20:** fab1 approved rev 20 and template v12 in design. Revision 21 takes N2, exit 2 on the gate. Revision 22 takes S1, one Databricks profile for every live step in both scripts, and nits N1, the exact file loop, and N4, the no-treeok comment. N3, the literal tag name in the tag dialog, is fab2's.
- **Pinned at the tag:** sem1 ruled that this plan and the freeze template go in the repo, in doq's last merge, so the tag pins them. Any later revision is a new commit after the tag, with its own review.
- **User, run-time cap:** The user asked for an optional cap at run time that can raise or lower the default. The user trusts the operator to type the value. The results stay JSONL and CSV, and the user picks an analysis export format after B1.
- **Rev 23 rulings by sem1:** sem1 named the input `CAP_USD`. It replaces the per-block cap of any phase. Unset or empty, the default applies. A set value that is not a positive decimal with at most 2 places exits 2. The check runs after the tag gate through `gate`, before `mkdir -p "$SCRATCH"` and before any log line. The cap used is logged as `cap_usd=<value> source=<default|CAP_USD> start_block=<START>`, written to `$D/cap.txt` and copied into the freeze file. A resume appends a line to `cap.txt`. A leftover `cap.txt` on a fresh start exits 1 through `bad`. `E` runs every child with `-u CAP_USD`. `<BATCH>.inputs.sha256` does not change. fab1 added that the cap is one block total, applies the same to every arm, is never passed to the agents and is read once per run. sem4 builds it in `phase.sh`.
- **Approvals:** None of these rulings is an approval. P0, P1, MB1 and B1 each need the user, through fab2.
