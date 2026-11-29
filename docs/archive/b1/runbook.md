# Runbook: MB1 and B1

B2 removed the `scripts/runs/` scripts that this runbook names. They are still at the B1 tag `b1-start-2026-11-26`.

This file is the checklist the operator follows for MB1 and B1, step by step. [b1-plan.md](b1-plan.md) is the full reference and explains why each step exists. [run-log.md](../../runs/run-log.md) records what happened. If this file and `b1-plan.md` disagree, stop and ask the user.

- **Order:** Do the sections in order. Tick nothing in your head. Each step that has a result goes in `run-log.md`.
- **One phase at a time:** MB1 runs only after P1 passed. B1 runs only after MB1 passed and the user approved B1 in its own dialog.
- **Stop rule:** Stop and ask the user on any `STOP` line, a non-zero exit, a cap hit, a failed go rule or anything unexpected. Do not fix, retry or resume without a ruling.
- **Who runs what:** The operator runs every command in this file in their own terminal, outside the Claude sandbox. That covers the preflight, the phase, the watch and the check. Each command is a code block to copy and paste. Claude reads the logs and the helper output, and fills the run log.

## Names used below

- **`MAIN`:** `MAIN` is the main checkout, `/Users/ryanknight/projects/neo4j-field/semantic-pharma`. Every phase and every helper runs from its root.
- **`S`:** `S` is the old scratch folder, `/Users/ryanknight/projects/neo4j-field/semantic-pharma-langgraph/fab2-scratch`. It holds the P0 and P1 outputs. No command below reads or writes it.
- **Aura id file:** The Aura database id file is `runs-local/aura1-db-id.txt`, relative to `MAIN`. It is git-ignored. fab2 copied it from `S` on 2026-11-27.
- **`RUN_SHA`:** `RUN_SHA` is the commit of the tag that `START_TAG` names in `scripts/runs/benchmark-checks.sh`. The commands below read it with `git rev-parse`. HEAD may be `RUN_SHA` or a docs-only commit after it.
- **`SCRATCH`:** `SCRATCH` is one attempt folder, `runs-local/set-<N>`, relative to `MAIN`. `runs-local/` is git-ignored. Each fresh attempt gets a new `N`. A resume keeps the same folder. MB1 and B1 share one folder, because B1 compares its graph hash with the MB1 reference in it. This set of runs uses `runs-local/set-1`, so the commands below say `set-1`. A future fresh attempt picks a new number and changes `set-1` in each command.
- **Folder layout:** Inside `SCRATCH`, the phase log and watcher logs are in `<PHASE>/`. The results are in `results/<BATCH>/`. The freeze input file is `freeze/<BATCH>.inputs.sha256`. The console output is `<PHASE>.console`.

## Rules for every step

- **No stalls:** End every command with `< /dev/null`. Wrap long runs in `/opt/homebrew/bin/timeout`. Exit code 124 means the run timed out, so report it.
- **No prompts:** Use `git --no-pager`, `PAGER=cat` and `GIT_EDITOR=true`.
- **Secrets:** Never print `.env` values, the Aura URI, host, user or password, the Aura database id, the Genie space id or the warehouse id. The Aura database id lives in `runs-local/aura1-db-id.txt` and is passed only as `$(cat ...)`. Never print a `reset: ...` log line, because it holds the Aura database id.
- **Holdout:** Never print holdout questions, holdout answers or key values.
- **Clean tree:** Outside `docs/` and `.claude/settings.json`, the checkout must match `RUN_SHA` with no untracked file. Any other change makes the clean check stop the phase.
- **Aura and Fabric:** Never pause or delete Aura. Leave Fabric running. Never touch warehouse `1ad956697a680c71`.
- **Settings file:** Never stage `.claude/settings.json`. It is the user's file, and the clean check skips it.

## The three helpers

Each helper only reads files and git. None makes a live call or prints a secret.

- **`phase-preflight.sh`:** It checks a fresh start before the operator starts a phase. It checks the same settings as the phase command, including `DBX_PROFILE`, `GATEWAY_CHECK_USD`, any `CAP_USD` and the key and question files. It prints `PASS` or `FAIL` per item, then `READY` with exit 0 or `NOT READY` with exit 1. `READY` means the phase gets past its input checks. It refuses a set `START_BLOCK`.
- **`phase-watch.sh`:** It shows a running phase. It prints the last log line, the block, the runs finished, the run cost and the last spend line. It reads only the lines after the last `start, phase` line, so a resume shows its own run. It exits 1 on a `STOP` line, a 10-minute stall, a missing phase process, or no log and no process. With `INTERVAL=<seconds>`, it repeats until the log ends in `done` or one of those exits happens.
- **`phase-check.sh`:** It checks a finished phase against the "Check when it ends" lists below, and prints the values the run log needs. It prints `ALL PASS` with exit 0 or `CHECK FAILED` with exit 1. A `NOTE` line is not a failure, but the operator reports each one to the user.

## Setup before MB1

1. **Code commit:** The three helpers, the `phase_table` change in `benchmark-checks.sh`, the `nref.sha256` order fix in `benchmark-phase.sh` and their tests are committed on main and reviewed. The phase script stops while `scripts/runs` has a change or an untracked file.
2. **Tag:** The tag `b1-start-2026-11-26` must point at the last code commit. Moving it needs a user dialog. Check it with `git --no-pager rev-parse "refs/tags/b1-start-2026-11-26^{commit}" < /dev/null`.
3. **P1 record:** The P1 section of `run-log.md` is filled.
4. **MB1 stop record:** The MB1 stop of 2026-11-26 is in `run-log.md`, with its fix commit, 8adf048.
5. **Freeze records:** `docs/archive/b1/PILOT.md` and `docs/archive/b1/B1.md` exist in `MAIN`, uncommitted. B1.md names the moved tag's commit and the main checkout. B1.md keeps the arm N reference, the cap and the Blocks table as `<fill>`, because they come from the B1 log. Both stay uncommitted until after B1.
6. **Approval:** A fresh MB1 needs its own user dialog, with the "MB1 approval text" in `b1-plan.md`. The default cap is $15 per block, $30.79 in all. Any other cap needs the user. Note the UTC time of the answer for the run log.
7. **Fresh folder:** Pick a new `runs-local/set-<N>` that does not exist yet.
8. **No redeploy:** The phase's Genie check compares the live space with `data/semantic/databricks` in `MAIN`. That is the folder the last deploy linked, so MB1 and B1 need no redeploy.
9. **Layer scripts:** The databricks-layer gate, dryrun and deploy scripts do not run from `MAIN`. If a redeploy is ever needed, it needs its own ruling.

## Preflight and start MB1

- **Stray settings:** Every command below unsets `CAP_USD`, `CERT` and `WATCHER`, so a value left in the shell cannot reach the phase. If the user approves another cap, replace `-u CAP_USD` with `CAP_USD=<cap>` in the preflight, start and resume commands of that phase.

The operator runs this from `MAIN`, in their own terminal. Set `N` first.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
SCRATCH=runs-local/set-1
RUN_SHA="$(git --no-pager rev-parse 'refs/tags/b1-start-2026-11-26^{commit}' < /dev/null)"
PLAN=09528468016bbcbabd5725608a8e373d289efe70361aaea9d2e65d599af0fbce
env -u NREF -u START_BLOCK -u CAP_USD -u CERT -u WATCHER AURA1_DB_ID="$(cat runs-local/aura1-db-id.txt)" \
  PHASE=MB1 SCRATCH="$SCRATCH" RUN_SHA="$RUN_SHA" \
  MAIN_ENV="$PWD/.env" MAIN_DATA="$PWD/data" DEPLOY_PLAN_SHA="$PLAN" \
  DBX_PROFILE=azure-rk-knight GATEWAY_CHECK_USD=0.0002 \
  scripts/runs/phase-preflight.sh < /dev/null
```

It must print `READY`. Run the preflight as its own command. In one command with the phase, its process check would match the phase command line. Then, in the same shell:

```bash
mkdir -p "$SCRATCH"
rc=0; env -u NREF -u START_BLOCK -u CAP_USD -u CERT -u WATCHER AURA1_DB_ID="$(cat runs-local/aura1-db-id.txt)" \
  PHASE=MB1 SCRATCH="$SCRATCH" RUN_SHA="$RUN_SHA" \
  MAIN_ENV="$PWD/.env" MAIN_DATA="$PWD/data" DEPLOY_PLAN_SHA="$PLAN" \
  DBX_PROFILE=azure-rk-knight GATEWAY_CHECK_USD=0.0002 \
  /opt/homebrew/bin/timeout 36000 scripts/runs/benchmark-phase.sh \
  > "$SCRATCH/MB1.console" 2>&1 < /dev/null || rc=$?
echo "exit $rc" >> "$SCRATCH/MB1.console"
```

- **Console:** The last line of `MB1.console` is `exit <rc>`. `phase-check.sh` needs `exit 0` there. Nothing in `benchmark-phase.sh` writes this line, so the operator command writes it. Do not run `set -e` in that shell, or the `echo` never runs after a failure.
- **Outer timeout:** The inner timeouts of a fresh MB1 add up to 30000 seconds in the worst case. The outer timeout of 36000 seconds leaves 6000 seconds for the steps without their own timeout. Each block has a 5400 second run step, up to 4500 seconds of grading and snapshot steps of up to 900 seconds each.
- **Reset:** Block 1 resets Aura instance 1 once. This is the one Aura write that MB1's approval names. A fresh MB1 after the stopped attempt of 2026-11-26 resets Aura again, so the MB1 dialog names that reset.

## Watch a running phase

The operator runs the watch in a second terminal, while the phase runs in the first. It prints a status every 5 minutes.

For MB1:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
PHASE=MB1 SCRATCH=runs-local/set-1 INTERVAL=300 /opt/homebrew/bin/timeout 36000 scripts/runs/phase-watch.sh < /dev/null
```

For B1:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
PHASE=B1 SCRATCH=runs-local/set-1 INTERVAL=300 /opt/homebrew/bin/timeout 120000 scripts/runs/phase-watch.sh < /dev/null
```

- **Loop ends:** The loop ends with exit 0 on `done`. It ends with exit 1 on a `STOP` line, a `STALL` line or a missing process `WARNING`. Report every exit 1 to the user.
- **Killed phase:** An outer timeout kills the phase without a `STOP` line. The console then ends in `exit 124`, and the watch shows `WARNING: no benchmark-phase.sh process`. Report it.
- **Two logs:** The phase log is `$SCRATCH/<PHASE>/log.txt`. The watcher log is `$SCRATCH/<PHASE>/b<K>-watch.log`, one per block.
- **Quiet phase log:** The phase log writes no line while a block's runs are going. The watcher log writes one line per run, every few minutes. The helper watches both.
- **Stall:** If neither log gains a line for 10 minutes, the watch exits with a `STALL` line. Check the phase processes with the block below. It shows each process's run time and program name, but not its command line, because the reset command line holds the Aura database id. Report it to the user before stopping anything.

```bash
pids="$(pgrep -d, -f 'scripts/runs/benchmark-phase.sh|pharma-neo|pharma-eval|pharma-score' < /dev/null || true)"
if [ -n "$pids" ]; then ps -o pid,etime,stat,comm -p "$pids" < /dev/null; else echo "no phase process"; fi
```

- **Slow block 1 start:** The reset and the neo check write no line while they run, for up to 1800 and 900 seconds. A `STALL` exit in that window can be a slow step on a healthy phase. Run the stall check block before you act on it. If the phase is still running, paste the watch block again.
- **No test runs:** Do not run the `tests/scripts` suite while a phase runs. The watch helper's `pgrep` would see the test fixtures' fake phase processes.
- **Spend:** Each watcher line shows `total`, which is run cost plus clock time at $3.36 per hour. The watcher stops the block when `total` reaches the block's cap.

## Check MB1 when it ends

The operator runs this after the phase ends.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
PHASE=MB1 SCRATCH=runs-local/set-1 scripts/runs/phase-check.sh < /dev/null
```

It checks every line below and must print `ALL PASS`.

- **Console:** `MB1.console` ends in `exit 0`, and the last log line is `done`.
- **Start:** The log shows `HEAD is <sha>, <n> docs-only commits after RUN_SHA, and the tree is clean, script start`. Then it shows `live Genie content matches the linked compile` and `gateway-check ok`, once per script run.
- **Freeze file:** The log shows `freeze input hashes written, freeze file sha256 ...` once, before block 1.
- **Block 1:** The log shows the reset identity line, the arm N hash line and `neo check ok, block 1`.
- **Block 2:** The log shows `inputs match block 1, block 2 start`, then the arm N hash line. The hash must equal block 1's.
- **Every block:** The log shows `run exit 0`, `after hash matches`, `infra attempts <n> of 18 runs` with `<n>` at most 1, `finished 18 runs`, `graded <n> runs, none left`, `hashes match`, `holdout audit ok` and `go rules pass`.
- **End:** The log shows `report`, then `final holdout audit ok`, then `done`.

Then:

1. **Run log:** Fill the MB1 section of `run-log.md` from the helper's values, with one row per block and every stop or resume. `commit.txt` holds only the last script run's HEAD, so take each run's HEAD from the helper's `script run <i>: HEAD` lines. Write the results path as `runs-local/set-1/results/MB1`.
2. **Commit:** Commit `run-log.md` docs-only on main. The push needs the user.
3. **Results:** The results stay in `$SCRATCH/results/MB1`, which git ignores. Nothing from `runs-local/` is committed until the step after B1.
4. **Go:** fab2 gives the go to B1 after olliz's read-only check of the MB1 results and run log passes.

## Before B1

1. **MB1 passed:** `phase-check.sh` printed `ALL PASS` for MB1, the MB1 run log section is filled, and fab2 gave the go.
2. **Own approval:** B1 is not approved yet. Ask the user in a dialog, with the "B1 approval text" in `b1-plan.md`. The default cap is $30 per block, $156.60 in all. Any other cap needs the user. Note the UTC time of the answer for the run log.
3. **Same tag:** The tag still points at `RUN_SHA`. HEAD is `RUN_SHA` or a docs-only commit after it.
4. **Same folder:** B1 uses the MB1 `SCRATCH`, so `$SCRATCH/MB1/nref.sha256` is the MB1 reference.

## Preflight and start B1

The operator runs this from `MAIN`, in their own terminal. `N` is the MB1 folder number.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
SCRATCH=runs-local/set-1
RUN_SHA="$(git --no-pager rev-parse 'refs/tags/b1-start-2026-11-26^{commit}' < /dev/null)"
PLAN=09528468016bbcbabd5725608a8e373d289efe70361aaea9d2e65d599af0fbce
env -u NREF -u START_BLOCK -u CAP_USD -u CERT -u WATCHER AURA1_DB_ID="$(cat runs-local/aura1-db-id.txt)" \
  PHASE=B1 SCRATCH="$SCRATCH" RUN_SHA="$RUN_SHA" \
  MAIN_ENV="$PWD/.env" MAIN_DATA="$PWD/data" DEPLOY_PLAN_SHA="$PLAN" \
  DBX_PROFILE=azure-rk-knight GATEWAY_CHECK_USD=0.0002 \
  scripts/runs/phase-preflight.sh < /dev/null
```

It checks the MB1 reference, the MB1 `done` line and that `$SCRATCH/B1` holds no file from an earlier start. It must print `READY`. Then, in the same shell:

```bash
rc=0; env -u NREF -u START_BLOCK -u CAP_USD -u CERT -u WATCHER AURA1_DB_ID="$(cat runs-local/aura1-db-id.txt)" \
  PHASE=B1 SCRATCH="$SCRATCH" RUN_SHA="$RUN_SHA" \
  MAIN_ENV="$PWD/.env" MAIN_DATA="$PWD/data" DEPLOY_PLAN_SHA="$PLAN" \
  DBX_PROFILE=azure-rk-knight GATEWAY_CHECK_USD=0.0002 \
  /opt/homebrew/bin/timeout 120000 scripts/runs/benchmark-phase.sh \
  > "$SCRATCH/B1.console" 2>&1 < /dev/null || rc=$?
echo "exit $rc" >> "$SCRATCH/B1.console"
```

- **What it runs:** B1 runs 300 runs in 5 blocks of 60, in one script run. It resets Aura once, before block 1.
- **Outer timeout:** The inner timeouts of a fresh B1 add up to 113700 seconds in the worst case, under the outer 120000. Each block has a 14400 second run step, up to 4500 seconds of grading and snapshot steps of up to 900 seconds each.
- **Watch:** Paste the B1 watch block from "Watch a running phase" in a second terminal.

## Check B1 when it ends

The operator runs this after the phase ends.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
PHASE=B1 SCRATCH=runs-local/set-1 scripts/runs/phase-check.sh < /dev/null
```

It must print `ALL PASS`.

- **Lines:** Each block shows the same lines as an MB1 block, with 60 runs. Blocks 2 to 5 show `inputs match block 1, block <k> start` at their start.
- **MB1 compare:** Every block shows `arm N hash equals MB1 reference: yes` or `no`. The phase script logs a `no` and goes on. `phase-check.sh` prints a `NOTE` for a `no` and a `FAIL` when the line is missing. Report a `no` to the user before you fill anything.
- **Infra limit:** At most 6 infra attempts per block.

Then:

1. **B1.md:** Fill the arm N reference in `docs/archive/b1/B1.md` from the `block 1 arm N hash` line. Fill the cap with every line of `$SCRATCH/B1/cap.txt`. Fill the Blocks table with each block's start and end time in UTC from the B1 log.
2. **Run log:** Fill the B1 section of `run-log.md` from the helper's values. Write the results path as `runs-local/set-1/results/B1`.
3. **Run log commit:** Commit `run-log.md` docs-only on main. The push needs the user.
4. **Commit dialog:** Committing `docs/archive/b1/PILOT.md`, `docs/archive/b1/B1.md` and the MB1 and B1 results is one step after B1. Ask the user in a dialog with the exact source and target paths. The target path for the results is not ruled yet, so ask sem1 or the user for it first.

## Resume after a stop

Resume only after the user rules on the stop and fab2 gives the go.

- **Pick the block:** Set `k` to the first block without a `block-<k>.done` file in `$SCRATCH/<PHASE>/`. A block 1 that passed its neo check and then stopped resumes at `k=1`. A block 1 that stopped at or before its neo check has no `nref.sha256`, so it cannot resume and needs a new attempt.
- **No preflight:** `phase-preflight.sh` checks fresh starts only, so it refuses a set `START_BLOCK`.
- **No reset:** A resume never resets. It needs no `AURA1_DB_ID`. It reads `NREF` from `nref.sha256`.
- **Extra calls:** A resume makes one more live Genie export and one more gateway check.
- **Cap line:** A resume adds one line to `cap.txt`. Record every line in the run log.
- **Infra limit:** A resume does not clear a stop for too many infra attempts. The count keeps every earlier attempt of the block's runs, so each resume stops at the same check. Stop and ask the user.
- **Check after resume:** For each block after block 1, `phase-check.sh` takes either `inputs match block 1, block <k> start` or `inputs match block 1, resume at block <k>`. A resume logs the second one for its first block.
- **Start lines per run:** Each script run that reached a `block <k> of <M> starts` line needs its own clean, Genie and gateway lines. A script run that stopped before any block gets a `NOTE` only.

The B1 resume command is below. It sets `SCRATCH`, `RUN_SHA` and `PLAN` itself, so it works in a new terminal. Replace `<k>` with the block. A resume does not read the earlier cap. It uses the phase default unless the command sets `CAP_USD`, so a phase that started with `CAP_USD=<cap>` resumes with the same `CAP_USD=<cap>` in place of `-u CAP_USD`. For MB1, use `PHASE=MB1`, `MB1.console` and `timeout 36000`.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma
SCRATCH=runs-local/set-1
RUN_SHA="$(git --no-pager rev-parse 'refs/tags/b1-start-2026-11-26^{commit}' < /dev/null)"
PLAN=09528468016bbcbabd5725608a8e373d289efe70361aaea9d2e65d599af0fbce
rc=0; env -u NREF -u AURA1_DB_ID -u CAP_USD -u CERT -u WATCHER START_BLOCK=<k> \
  PHASE=B1 SCRATCH="$SCRATCH" RUN_SHA="$RUN_SHA" \
  MAIN_ENV="$PWD/.env" MAIN_DATA="$PWD/data" DEPLOY_PLAN_SHA="$PLAN" \
  DBX_PROFILE=azure-rk-knight GATEWAY_CHECK_USD=0.0002 \
  /opt/homebrew/bin/timeout 120000 scripts/runs/benchmark-phase.sh \
  >> "$SCRATCH/B1.console" 2>&1 < /dev/null || rc=$?
echo "exit $rc" >> "$SCRATCH/B1.console"
```

- **Console:** The `>>` appends to the same console file, so the last line is the exit line of the last script run.
- **Watch again:** The old watch exited 1 on the stop. Paste the watch block from "Watch a running phase" again in the second terminal.

## New attempt

- **When:** A reset failure, a graph hash mismatch or a bad `nref.sha256` rules out a resume. Never run a second reset in the same folder.
- **How:** After a user ruling, start again from "Setup before MB1" step 6 with a new `runs-local/set-<N>`.
- **New B1 attempt:** The B1 preflight needs a passed MB1 in the same folder. How a new B1 attempt meets that needs a ruling.
