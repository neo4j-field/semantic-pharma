# Run log: start tag to B1

This log records what happened in each phase, for audit. Section 8 of [benchmark-overview.md](../benchmark-overview.md#8-run-plan) gives each phase's plan. [b1-plan.md](../archive/b1/b1-plan.md) gives the exact steps. [runbook.md](../archive/b1/runbook.md) is the checklist to follow for MB1 and B1.

- **Who fills it:** fab2 fills each section from the phase log, `cap.txt` and the results files. fab2 shows the filled section to the user with the next phase's approval.
- **Where it is committed:** Each section is committed in a docs-only commit on main after the start tag. It is never committed under `eval/results/`.
- **What it may hold:** No value may be a secret, an Aura URI, a host, a user, a password, the Genie space id, the warehouse id or `dry-run.out` text.
- **Freeze fields:** An item that matches a freeze record field points at that field. It does not copy the value.
- **Freeze links:** The freeze records `PILOT.md` and `B1.md` are archived in `docs/archive/b1/`, and the links point there.
- **Blanks:** `<fill>` marks a value to fill. Tick a box when its item is checked.

## Setup

The plan is in [Setup](../benchmark-overview.md#setup).

- [x] **Start tag:** Main is tagged `b1-start-2026-11-26` at commit `91e07ce8ffe6601427a9a19e30a767b084e3df2c`. That commit is `RUN_SHA`. The tag first pointed at `413ab6a`, then at `9ad91a4`. Each move followed a deploy stop and its fix, as the stops table shows.
- [x] **Tag push:** The user approved the tag push at 16:10:23 UTC. The tag was made at 16:10:42 UTC and pushed by name in the same command.
- [ ] **Prep dialog:** The user's run approval at 14:11:12 UTC covered the dry runs and the live deploy. The user approved redeploy-3 in the push dialog at 16:10:23 UTC. `APPROVED_REDEPLOY_SHA` is `91e07ce8ffe6601427a9a19e30a767b084e3df2c`, and it equals `RUN_SHA`.
- [x] **Run commit:** `RUN_SHA`, HEAD and the tag commit are equal for both scripts. Both scripts check this before their first step.
- [x] **Dry run:** `databricks-layer-dryrun.sh` started at 16:11:21 UTC and ended at 16:11:35 UTC, with `SCRATCH` `fab2-scratch/redeploy-3`.
- [ ] **Live deploy dialog:** fab2 did not show `delta.txt` to the user before redeploy-3. fab2 checked that `delta.txt` and `dry-run.out` have the same sha256 as in redeploy-1 and redeploy-2. fab2 also checked that `pins.txt` differs from redeploy-2's only in `run_sha`. The user approved the live deploy in the push dialog at 16:10:23 UTC.
- [x] **Live deploy:** `databricks-layer-deploy.sh` started at 16:12:03 UTC and ended at 16:18:18 UTC. Its log has 22 lines, with sha256 `ed36ebeef0ddb46d28c5e82e8cb7e2a8679b1ec51413e6f5f80d82023e751ce1`. The "Arm D deploy" field of [PILOT.md](../archive/b1/PILOT.md) will give the deploy commit and log hashes.
- [x] **Grants rerun:** The grants rerun after the Genie deploy finished at 16:18:14 UTC.
- [x] **Genie check:** `pharma-dbx genie-check` found the live Genie content equal to the compile's. `genie-check.out` has sha256 `4ea2fad61704e69a68f9c58d00daf53107d3d0ffacbea41116313b33b795608e`. The user chose a content check over a hash check at 15:28:51 UTC. The "Genie space" field of [PILOT.md](../archive/b1/PILOT.md) will record it.
- [x] **Data link:** The compile swap backed up the old compile, snapshot `4a8003c3`, to `redeploy-3/redeploy/before-4a8003c3`. The run tree's `data` now links to `MAIN_DATA`, and the plan, SQL and snapshot pins match.
- [x] **Env fix:** `.env` held a stale Databricks profile. fab2 fixed it with a script that the user approved. The scripts now also set `DATABRICKS_CONFIG_PROFILE="$DBX_PROFILE"`, which beats `.env`.
- [x] **Aura id:** fab2 read the Aura instance 1 database id with a script into scratch, for the P0 reset. No log holds the id.
- [x] **Stops:** The stops table lists each stop with its ruling and its new `SCRATCH`.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| UTC | Script | Stop | Ruling | New `SCRATCH` |
|---|---|---|---|---|
| 14:20:45 | `databricks-layer-deploy.sh` | `grants exit 1`. Grants asked for a confirmation, and stdin was `/dev/null`. | At 14:28:13 UTC the user chose to fix the script, move the tag and redo. Commit `9ad91a4` passes `--yes` to grants and pins the Databricks profile. | `redeploy-2` |
| 15:16:38 | `databricks-layer-deploy.sh` | The live Genie part did not match. The Genie server stores the space in its own form, so its hash never equals the compile's. | At 15:28:51 UTC the user chose a content check. Commit `91e07ce` adds `pharma-dbx genie-check`. At 16:07:59 UTC the user also approved a fix for a test that would have stopped P0's pytest step. | `redeploy-3` |

## P0

The plan is in [P0](../benchmark-overview.md#p0). The batch is `SMOKE3`.

- [x] **Approval dialog:** The user's run approval at 14:11:12 UTC covered P0, at the default cap of 6 USD. Each rerun followed a user dialog, as the stops table shows.
- [x] **Cap:** `cap.txt` reads `cap_usd=6 source=default start_block=1`. The cap source is `default`, and the cap is 6 USD.
- [x] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `88e4797324cd6a37df9f0e8bb8b0da6469b8ca6e` for the passing run. The tag moved to that commit at 18:33:12 UTC, after the user approved the push.
- [x] **Times:** The passing run started at 18:40:34 UTC and ended at 18:57:49 UTC, with `SCRATCH` `fab2-scratch/phases-3`.
- [x] **Reset:** The reset ran once, before block 1. Its post-reset hash is `sha256:1ee3af8f497081ed470b47901b3156dffe5ecd1d06467fab661db4c3815d5c9c`, and it equals the B1S reference. The "Arm N reference" field of [PILOT.md](../archive/b1/PILOT.md) will record it.
- [x] **Runs:** 9 runs were planned, and 9 completed.
- [x] **Infra attempts:** There were 0 infra attempts. The go rule allows at most 10% of the block's runs.
- [x] **Grades:** Every completed run has one grade, except a `context_too_long` run, which scores 0 with no grade. There are 9 grades and 0 `context_too_long` runs.
- [x] **Hashes:** Every run's hashes equal the frozen ones. The arm D hash is `sha256:4ff4b40882021b2de0a6a44e133fcef4aa16a1a507e46f00b8fddb173f97b7e4`. The arm N after hash equals the before hash.
- [x] **Holdout check:** P0 runs no holdout check. MB1 and B1 run it.
- [x] **Spend:** The spend was 2.149 USD against the cap of 6 USD.
- [x] **Stops:** The stops table lists each stop with its ruling.
- [x] **Results:** The results are in `eval/results/SMOKE3/` in the run tree.
- [x] **Freeze record:** P0 has no freeze record of its own. Its reset hash goes in [PILOT.md](../archive/b1/PILOT.md).
- [x] **Scores reported:** P0 scores are not reported.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| UTC | Stop | Ruling |
|---|---|---|
| 16:45:50 | `env check exit 1`, in `fab2-scratch/phases` at `91e07ce`. The env check failed on a git-ignore check. | At 16:48:25 UTC the user removed that check. The user also removed the repeated setup checks. Commit `69594aa` has both. The user approved its push and the tag move at 17:27:15 UTC. The rerun used `fab2-scratch/phases-2`. |
| 17:28:52 | `gateway-check exit 2`, in `fab2-scratch/phases-2` at `69594aa`. Every step set `PHARMA_NEO4J_INSTANCE=scored`, and `pharma-eval` refuses to start when it is set. | At 17:31:54 UTC the user chose to set it on the reset call only. Commit `88e4797` has the fix. The user approved its push and the tag move at 18:33:12 UTC. The rerun used `fab2-scratch/phases-3` and passed. |

## P1

The plan is in [P1](../benchmark-overview.md#p1). The batch is `PILOT`.

- [x] **Approval dialog:** The user's run approval at 14:11:12 UTC covered P1, at the default cap of 22 USD. After the `097ed82` push, the user chose "Move tag, then P1" in a dialog.
- [x] **Cap:** `cap.txt` reads `cap_usd=22 source=default start_block=1`. The cap source is `default`, and the cap is 22 USD.
- [x] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `097ed82fcb6a4a9468770b5b83b11328a233e973`.
- [x] **Times:** The phase started at 19:52:11 UTC and ended at 21:03:34 UTC, with `SCRATCH` `fab2-scratch/phases-3`.
- [x] **No reset:** P1 made no reset. Its before hash, `sha256:1ee3af8f497081ed470b47901b3156dffe5ecd1d06467fab661db4c3815d5c9c`, equals P0's post-reset hash, the arm N reference in [PILOT.md](../archive/b1/PILOT.md).
- [x] **Runs:** 42 runs were planned, and 42 completed.
- [x] **Infra attempts:** There were 0 infra attempts. The go rule allows at most 10% of the block's runs.
- [x] **Grades:** Every completed run has one grade, except a `context_too_long` run, which scores 0 with no grade. There are 42 grades and 0 `context_too_long` runs.
- [x] **Hashes:** Every run's hashes equal the frozen ones. The arm N after hash equals the before hash.
- [x] **Holdout check:** P1 runs no holdout check. MB1 and B1 run it.
- [x] **Spend:** The spend was 11.30 USD against the cap of 22 USD. The watcher ended with `finished=42 spend=11.302499999999998 signalled=0`.
- [x] **Stops:** There was no stop.
- [x] **Results:** The results are in `eval/results/PILOT/` in the run tree.
- [x] **Freeze record:** The freeze record is [PILOT.md](../archive/b1/PILOT.md). The plan says to fill it before the first pilot call. fab2 missed that step and filled it at 21:39 UTC, after P1, from the P1 log and scratch files. The user chose this in a dialog after P1.
- [x] **Scores reported:** P1 scores are not reported.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| UTC | Stop | Ruling |
|---|---|---|
| none | | |

## MB1

The plan is in [MB1](../benchmark-overview.md#mb1). The batch is `MB1`, in 2 blocks.

- [ ] **Approval dialog:** The user approved MB1 at `<fill>` UTC, for `<fill>` USD.
- [ ] **Cap:** `cap.txt` has one line per start or resume. They read `<fill>`. The cap source is `<fill>`, and the cap is `<fill>` USD per block.
- [x] **Tag move:** At 02:50:11 UTC on 2026-11-27, the user approved the push and the tag move after the full `tests/scripts` suite passed. The suite passed 1027 tests at `d5c337c`. The later commits up to `d4944e9` change `docs/` only. Main was pushed from `097ed82` to `d4944e9`. The tag `b1-start-2026-11-26` was made again at 02:59:48 UTC as an annotated tag on `d4944e945e12fc85ab82afaf06678d666741166e` and pushed by name with a force push. P0 and P1 ran at `097ed82`. From `097ed82` to `d4944e9`, the diff changes `.gitignore`, `docs/`, `scripts/runs/`, `src/pharma_eval/`, `tests/pharma_eval/` and `tests/scripts/` only.
- [ ] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `<fill>`.
- [ ] **Times:** The phase started at `<fill>` UTC and ended at `<fill>` UTC.
- [ ] **Reset:** The reset ran once, before block 1. The arm N reference hash is `<fill>`, from `$SCRATCH/MB1/nref.sha256`.
- [ ] **Blocks:** The block table gives each block's runs, infra attempts, grades, `context_too_long` runs, checks and spend.
- [ ] **Stops and resumes:** The stops table lists each stop and each `START_BLOCK` resume with its ruling. It says none when there was no stop.
- [ ] **Results:** The results are in `runs-local/set-<fill>/results/MB1/`, which git ignores.
- [ ] **Freeze record:** The freeze record is [B1.md](../archive/b1/B1.md).
- [ ] **Scores reported:** MB1 scores are not reported.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| Block | Start UTC | End UTC | Runs planned | Runs completed | Infra attempts | Grades | `context_too_long` | Hashes equal frozen | Arm N hash unchanged | Holdout check | Spend USD | Cap USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | | | | |
| 2 | | | | | | | | | | | | |

| UTC | Stop or resume | Block | Ruling |
|---|---|---|---|
| 22:07:13 | `STOP holdout audit exit 1, block 1`, in `fab2-scratch/phases-3` at `097ed82`. The audit flagged a phrase from a public key as holdout-only. | 1 | At 23:13:43 UTC the user chose to drop public key phrases from the audit's shingles. Commit `8adf048` has the fix. MB1 starts again as a fresh attempt in `runs-local/set-<fill>`, with a new reset. |
| `<fill>` | | | |

## B1

The plan is in [B1](../benchmark-overview.md#b1). The batch is `B1`, in 3 blocks of 60 runs, 180 runs in all. Commit `c7a0e7b` cut B1 from 5 blocks to 3. The report is [b1-report.md](b1-report.md).

- [ ] **Approval dialog:** The approval time and amount are not recorded.
- [x] **Cap:** `cap.txt` has one line per start or resume. They read `cap_usd=30 source=default start_block=1` and `cap_usd=30 source=default start_block=2`. The cap source is `default`, and the cap is 30 USD per block.
- [x] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `c7a0e7b8fe8a4de5c7a5034acdf668f25cd38eaa`. The log found 0 docs-only commits after `RUN_SHA` at each start.
- [x] **Times:** The phase started at 06:05:40 UTC and ended at 19:07:19 UTC on 2026-11-27, with `SCRATCH` `runs-local/set-1`. That is 13 h 1 min 39 s of wall time. The three blocks ran for 4 h 57 min 14 s. The rest is the stop.
- [x] **Reset:** The reset ran once, before block 1. Its post-reset hash is the arm N reference in [B1.md](../archive/b1/B1.md). The resume's start line reads `reset yes`, but the resume wrote no reset line.
- [x] **Blocks:** The block table gives each block's runs, infra attempts, grades, `context_too_long` runs, checks and spend.
- [x] **Stops and resumes:** The stops table lists each stop and each `START_BLOCK` resume with its ruling. It says none when there was no stop.
- [ ] **Phase check:** The `phase-check.sh` output is not recorded.
- [x] **Results:** The results are in `runs-local/set-1/results/B1/`, which git ignores.
- [x] **Freeze record:** The freeze record is [B1.md](../archive/b1/B1.md).
- [x] **Scores reported:** B1 scores are reported. Its report, [b1-report.md](b1-report.md), is the benchmark result.
- [ ] **Filled by:** This section was filled on 2026-11-27 from `b1-report.md`. Its commit is not recorded.

| Block | Start UTC | End UTC | Runs planned | Runs completed | Infra attempts | Grades | `context_too_long` | Hashes equal frozen | Arm N hash unchanged | Holdout check | Spend USD | Cap USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 06:05:53 | 07:44:20 | 60 | 60 | 0 | 60 | 0 | yes | yes | pass | 15.37 | 30 |
| 2 | 15:48:31 | 17:25:06 | 60 | 60 | 0 | 60 | 0 | yes | yes | pass | 15.08 | 30 |
| 3 | 17:25:06 | 19:07:18 | 60 | 60 | 0 | 60 | 0 | yes | yes | pass | 15.25 | 30 |

- **Block times:** Block 1's times include the reset. Block 1 ended at the stop. Block 2 started after the resume.
- **Spend:** Spend is each block's agent run spend. The watcher's caps were 30.0000, 45.3730 and 60.4489 USD. Each was $30 above the spend so far. The batch spend was 45.7009 USD.
- **Arm N hash:** Every block's before and after hash was `sha256:1ee3af8f497081ed470b47901b3156dffe5ecd1d06467fab661db4c3815d5c9c`. It equals the B1S and MB1 references.

| UTC | Stop or resume | Block | Ruling |
|---|---|---|---|
| 07:44:20 | Stop: `tree is not clean, block 2 start`, after block 1 passed. The file that made the tree unclean is not recorded. The stop left B1 idle for 8 h 3 min 58 s. | 2 | not recorded |
| 15:48:18 | Resume with `START_BLOCK=2`. The tree was clean, and the inputs matched block 1. Blocks 2 and 3 then ran. | 2 | not recorded |

## After B1

- [ ] **Export command:** The user picked the analysis export format at `<fill>` UTC. The export command is `<fill>`.
- [ ] **Fabric:** Fabric was left running.
- [ ] **Aura:** Aura was left running. It is never paused or deleted.
- [ ] **Filled by:** This section was filled in commit `<fill>`.
