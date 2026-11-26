# Runbook: MB1 and B1

This file is the checklist the operator follows for MB1 and B1, step by step. [b1-plan.md](b1-plan.md) is the full reference and explains why each step exists. [run-log.md](run-log.md) records what happened. If this file and `b1-plan.md` disagree, stop and ask the user.

- **Order:** Do the sections in order. Tick nothing in your head. Each step that has a result goes in `run-log.md`.
- **One phase at a time:** MB1 runs only after P1 passed. B1 runs only after MB1 passed and the user approved B1 in its own dialog.
- **Stop rule:** Stop and ask the user on any `STOP` line, a non-zero exit, a cap hit, a failed go rule or anything unexpected. Do not fix, retry or resume without a ruling.

## Names used below

- **`S`:** `S` is the scratch folder, `/Users/ryanknight/projects/neo4j-field/semantic-pharma-langgraph/fab2-scratch`.
- **`MAIN`:** `MAIN` is the main checkout, `/Users/ryanknight/projects/neo4j-field/semantic-pharma`.
- **Run tree:** The run tree is `$S/run-413ab6a`. It is a detached checkout of the tag commit. Every phase runs from its root.
- **`RUN_SHA`:** `RUN_SHA` is the commit of tag `b1-start-2026-11-26`. Read it with `git -C "$S/run-413ab6a" rev-parse 'refs/tags/b1-start-2026-11-26^{commit}'`.
- **`SCRATCH`:** `SCRATCH` is the phase scratch folder. MB1 and B1 use the same one as P1, `$S/phases-3`. B1 compares its graph hash with MB1's only when both use the same `SCRATCH`.

## Rules for every step

- **No stalls:** End every command with `< /dev/null`. Wrap long runs in `/opt/homebrew/bin/timeout`. Exit code 124 means the run timed out, so report it.
- **No prompts:** Use `git --no-pager`, `PAGER=cat` and `GIT_EDITOR=true`.
- **Secrets:** Never print `.env` values, the Aura URI, host, user or password, the Aura database id, the Genie space id or the warehouse id. The Aura database id lives in `$S/aura1-db-id.txt` and is passed only as `$(cat ...)`.
- **Holdout:** Never print holdout questions, holdout answers or key values.
- **Run tree:** Write nothing in the run tree except the freeze files named below. Any other file makes the clean check stop the phase.
- **Aura and Fabric:** Never pause or delete Aura. Leave Fabric running. Never touch warehouse `1ad956697a680c71`.

## Before MB1

1. **P1 record:** Fill the P1 section of `run-log.md` from `$S/phases-3/P1/log.txt`, `cap.txt` and the watcher log `b1-watch.log`.
2. **PILOT.md:** `docs/freeze/PILOT.md` must exist in the run tree. It uses the fields of [TEMPLATE.md](../freeze/TEMPLATE.md), without the Blocks table. It stays uncommitted until after B1.
3. **B1.md:** Write `docs/freeze/B1.md` in the run tree from `TEMPLATE.md`. Fill every field known now. Leave the arm N reference, the cap and the Blocks table as `<fill>`, because they come from the B1 log. It stays uncommitted until after B1.
4. **Tree check:** Run `git -C "$S/run-413ab6a" --no-pager status --porcelain --untracked-files=all`. It may list only `data`, `eval/results/PILOT`, `docs/freeze/PILOT.md` and `docs/freeze/B1.md`. The P0 results in `eval/results/SMOKE3` are git-ignored, so they do not show. Anything else stops MB1 at its first clean check.
5. **Commit check:** HEAD of the run tree must equal `RUN_SHA`. A docs commit on main after the tag is fine, because the run tree stays on the tag commit.
6. **No NREF:** Run `env | grep -c '^NREF='`. It must print 0. MB1 refuses a set `NREF`.
7. **Fresh folder:** `$S/phases-3/MB1` must not exist, and `eval/results/MB1` must not exist in the run tree.
8. **Approval:** The user's run approval at 14:11:12 UTC on 2026-11-26 covers MB1. Its cap is $15 per block, $30.79 in all. Any other cap needs the user.
9. **Go:** fab2 gives the go when every P1 go rule holds and the freeze is recorded. The plan also asks for fab1's check. fab1 is shut down, and the user said fab2 runs everything.
10. **Demo question:** Ask the user whether the pilot also serves as the demo, if not yet asked.

## Start MB1

Run this from the run tree root, in the background:

```bash
S=/Users/ryanknight/projects/neo4j-field/semantic-pharma-langgraph/fab2-scratch
MAIN=/Users/ryanknight/projects/neo4j-field/semantic-pharma
cd "$S/run-413ab6a"
rc=0; env -u NREF -u START_BLOCK AURA1_DB_ID="$(cat "$S/aura1-db-id.txt")" \
  PHASE=MB1 SCRATCH="$S/phases-3" RUN_SHA=<RUN_SHA> \
  MAIN_ENV="$MAIN/.env" MAIN_DATA="$MAIN/data" \
  DEPLOY_PLAN_SHA=09528468016bbcbabd5725608a8e373d289efe70361aaea9d2e65d599af0fbce \
  DBX_PROFILE=azure-rk-knight GATEWAY_CHECK_USD=0.0002 \
  /opt/homebrew/bin/timeout 30000 scripts/runs/benchmark-phase.sh \
  > "$S/phases-3-MB1.console" 2>&1 < /dev/null || rc=$?; echo "exit $rc"
```

- **Outer timeout:** 30000 seconds is longer than every inner timeout added up, so an inner timeout always fires first. Each block has a 5400 second run step, up to 4500 seconds of grading and snapshot steps of up to 900 seconds each.
- **Reset:** Block 1 resets Aura instance 1 once. This is the one Aura write that MB1's approval names.

## Watch a running phase

- **Two logs:** The phase log is `$SCRATCH/<PHASE>/log.txt`. The watcher log is `$SCRATCH/<PHASE>/b<K>-watch.log`, one per block.
- **Quiet phase log:** The phase log writes no line while a block's runs are going. The watcher log writes one line per run, every few minutes. Watch both.
- **Stall:** If neither log gains a line for 10 minutes, check with `ps -o pid,etime,stat,command`. Report it to the user before stopping anything.
- **Spend:** Each watcher line shows `total`, which is run cost plus clock time at $3.36 per hour. The watcher stops the block when `total` reaches the block's cap.

## Check MB1 when it ends

The console must print `exit 0`, and the last log line must end in `done`. Each block's log must show these lines:

- **Start:** `HEAD is <RUN_SHA> and the tree is clean`, then `live Genie content matches the linked compile` and `gateway-check ok`, once per script run.
- **Freeze file:** `freeze input hashes written, freeze file sha256 ...`, once, before block 1.
- **Block 1:** The `reset: ...` identity line, the arm N hash line and `neo check ok, block 1`.
- **Block 2:** `inputs match block 1, block 2 start`, then the arm N hash line. The hash must equal block 1's.
- **Every block:** `run exit 0`, `after hash matches`, `infra attempts 0 of 18` or 1 at most, `finished 18 runs`, `graded N runs, none left`, `hashes match`, `holdout audit ok` and `go rules pass`.
- **End:** `report`, then `final holdout audit ok`, then `done`.

Then:

1. **Run log:** Fill the MB1 section of `run-log.md`, with one row per block and every stop or resume.
2. **Commit:** Commit `run-log.md` docs-only on main. The push needs the user.
3. **Results:** Do not commit `eval/results/MB1` or any freeze file. They stay in the run tree until after B1.

## Before B1

1. **MB1 passed:** MB1 printed `exit 0` and `done`, and the MB1 run log section is filled.
2. **Own approval:** B1 is not approved yet. Ask the user in a dialog, using the "B1 approval text" in `b1-plan.md`. The default cap is $30 per block, $156.60 in all. Note the UTC time of the answer for the run log.
3. **Tree check:** As before MB1. The list may now also hold `eval/results/MB1` and `docs/freeze/MB1.inputs.sha256`.
4. **No NREF:** `env | grep -c '^NREF='` prints 0.
5. **MB1 reference:** `$S/phases-3/MB1/nref.sha256` exists. B1 logs whether its graph hash equals MB1's.
6. **Fresh folder:** `$S/phases-3/B1` and `eval/results/B1` do not exist.

## Start B1

Use the MB1 command with three changes:

- **Phase:** Set `PHASE=B1`.
- **Console:** Write to `"$S/phases-3-B1.console"`.
- **Outer timeout:** Use `/opt/homebrew/bin/timeout 120000`. This is longer than every inner timeout added up. Each of the 5 blocks has a 14400 second run step, up to 4500 seconds of grading and snapshot steps of up to 900 seconds each.

B1 runs 300 runs in 5 blocks of 60, in one script run. It resets Aura once, before block 1.

## Check B1 when it ends

- **Lines:** Each block shows the same lines as an MB1 block, with 60 runs. Blocks 2 to 5 show `inputs match block 1` at their start. Every block shows `arm N hash equals MB1 reference: yes` or `no`. A `no` is logged, not a stop, but report it.
- **Infra limit:** At most 6 infra attempts per block.
- **B1.md:** Fill the arm N reference, the cap and the Blocks table in `docs/freeze/B1.md` from the B1 log.
- **Run log:** Fill the B1 section of `run-log.md`.
- **Commit approval:** Committing `docs/freeze/*`, `eval/results/MB1` and `eval/results/B1` is one step after B1. It needs its own user dialog with the exact paths.

## Resume after a stop

Resume only after the user rules on the stop.

- **Same folder:** Use the same `SCRATCH`. Add `START_BLOCK=<k>`, the first block without a `block-<k>.done` file in `$SCRATCH/<PHASE>`.
- **No reset:** A resume never resets. It needs no `AURA1_DB_ID`. It reads `NREF` from `nref.sha256`.
- **Extra calls:** A resume makes one more live Genie export and one more gateway check.
- **Cap line:** A resume adds one line to `cap.txt`. Record every line in the run log.
- **New batch:** If the stop was a reset failure or a graph hash mismatch, do not resume. A new batch needs a new `SCRATCH` and a user ruling.
