# Run log: start tag to B1

This log records what happened in each phase, for audit. Section 8 of [benchmark-overview.md](../benchmark-overview.md#8-run-plan) gives each phase's plan. [b1-plan.md](b1-plan.md) gives the exact steps.

- **Who fills it:** fab2 fills each section from the phase log, `cap.txt` and the results files. fab2 shows the filled section to the user with the next phase's approval.
- **Where it is committed:** Each section is committed in a docs-only commit on main after the start tag. It is never committed under `eval/results/`.
- **What it may hold:** No value may be a secret, an Aura URI, a host, a user, a password, the Genie space id, the warehouse id or `dry-run.out` text.
- **Freeze fields:** An item that matches a freeze record field points at that field. It does not copy the value.
- **Freeze links:** The links to `PILOT.md` and `B1.md` resolve once those freeze records are committed.
- **Blanks:** `<fill>` marks a value to fill. Tick a box when its item is checked.

## Setup

The plan is in [Setup](../benchmark-overview.md#setup).

- [ ] **Start tag:** Main is tagged `b1-start-2026-11-26` at commit `<fill>`. That commit is `RUN_SHA`.
- [ ] **Tag push:** The user approved the tag push at `<fill>` UTC. The push finished at `<fill>` UTC.
- [ ] **Prep dialog:** The user approved the dry run at `<fill>` UTC. `APPROVED_REDEPLOY_SHA` is `<fill>`, and it equals `RUN_SHA`.
- [ ] **Run commit:** `RUN_SHA`, HEAD and the tag commit are equal for both scripts.
- [ ] **Dry run:** `databricks-layer-dryrun.sh` started at `<fill>` UTC and ended at `<fill>` UTC.
- [ ] **Live deploy dialog:** fab2 showed the user `delta.txt` and the dry-run result. The user approved the live deploy at `<fill>` UTC.
- [ ] **Live deploy:** `databricks-layer-deploy.sh` started at `<fill>` UTC and ended at `<fill>` UTC. The "Arm D deploy" field of [PILOT.md](../freeze/PILOT.md) gives the deploy commit and log hashes.
- [ ] **Grants rerun:** The grants rerun after the Genie deploy finished at `<fill>` UTC.
- [ ] **Genie check:** The live Genie part matched the committed part. The "Genie space" field of [PILOT.md](../freeze/PILOT.md) records it.
- [ ] **Stops:** The stops table lists each stop with its ruling and its new `SCRATCH`. It says none when there was no stop.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| UTC | Script | Stop | Ruling | New `SCRATCH` |
|---|---|---|---|---|
| `<fill>` | | | | |

## P0

The plan is in [P0](../benchmark-overview.md#p0). The batch is `SMOKE3`.

- [ ] **Approval dialog:** The user approved P0 at `<fill>` UTC, for `<fill>` USD.
- [ ] **Cap:** `cap.txt` reads `<fill>`. The cap source is `<fill>`, and the cap is `<fill>` USD.
- [ ] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `<fill>`.
- [ ] **Times:** The phase started at `<fill>` UTC and ended at `<fill>` UTC.
- [ ] **Reset:** The reset ran once, before block 1. Its post-reset hash is the arm N reference in [PILOT.md](../freeze/PILOT.md).
- [ ] **Runs:** `<fill>` runs were planned, and `<fill>` completed.
- [ ] **Infra attempts:** There were `<fill>` infra attempts. The go rule allows at most 10% of the block's runs.
- [ ] **Grades:** Every completed run has one grade, except a `context_too_long` run, which scores 0 with no grade. There are `<fill>` grades and `<fill>` `context_too_long` runs.
- [ ] **Hashes:** Every run's hashes equal the frozen ones. The arm N graph hash did not change.
- [ ] **Holdout check:** The holdout check passed.
- [ ] **Spend:** The spend was `<fill>` USD against the cap of `<fill>` USD.
- [ ] **Stops:** The stops table lists each stop with its ruling. It says none when there was no stop.
- [ ] **Results:** The results are in `eval/results/SMOKE3/`.
- [ ] **Freeze record:** P0 has no freeze record of its own. Its reset hash goes in [PILOT.md](../freeze/PILOT.md).
- [ ] **Scores reported:** P0 scores are not reported.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| UTC | Stop | Ruling |
|---|---|---|
| `<fill>` | | |

## P1

The plan is in [P1](../benchmark-overview.md#p1). The batch is `PILOT`.

- [ ] **Approval dialog:** The user approved P1 at `<fill>` UTC, for `<fill>` USD.
- [ ] **Cap:** `cap.txt` reads `<fill>`. The cap source is `<fill>`, and the cap is `<fill>` USD.
- [ ] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `<fill>`.
- [ ] **Times:** The phase started at `<fill>` UTC and ended at `<fill>` UTC.
- [ ] **No reset:** P1 made no reset. It compares against P0's post-reset hash, the arm N reference in [PILOT.md](../freeze/PILOT.md).
- [ ] **Runs:** `<fill>` runs were planned, and `<fill>` completed.
- [ ] **Infra attempts:** There were `<fill>` infra attempts. The go rule allows at most 10% of the block's runs.
- [ ] **Grades:** Every completed run has one grade, except a `context_too_long` run, which scores 0 with no grade. There are `<fill>` grades and `<fill>` `context_too_long` runs.
- [ ] **Hashes:** Every run's hashes equal the frozen ones. The arm N graph hash did not change.
- [ ] **Holdout check:** The holdout check passed.
- [ ] **Spend:** The spend was `<fill>` USD against the cap of `<fill>` USD.
- [ ] **Stops:** The stops table lists each stop with its ruling. It says none when there was no stop.
- [ ] **Results:** The results are in `eval/results/PILOT/`.
- [ ] **Freeze record:** The freeze record is [PILOT.md](../freeze/PILOT.md).
- [ ] **Scores reported:** P1 scores are not reported.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| UTC | Stop | Ruling |
|---|---|---|
| `<fill>` | | |

## MB1

The plan is in [MB1](../benchmark-overview.md#mb1). The batch is `MB1`, in 2 blocks.

- [ ] **Approval dialog:** The user approved MB1 at `<fill>` UTC, for `<fill>` USD.
- [ ] **Cap:** `cap.txt` has one line per start or resume. They read `<fill>`. The cap source is `<fill>`, and the cap is `<fill>` USD per block.
- [ ] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `<fill>`.
- [ ] **Times:** The phase started at `<fill>` UTC and ended at `<fill>` UTC.
- [ ] **Reset:** The reset ran once, before block 1. The arm N reference hash is `<fill>`, from `$SCRATCH/MB1/nref.sha256`.
- [ ] **Blocks:** The block table gives each block's runs, infra attempts, grades, `context_too_long` runs, checks and spend.
- [ ] **Stops and resumes:** The stops table lists each stop and each `START_BLOCK` resume with its ruling. It says none when there was no stop.
- [ ] **Results:** The results are in `eval/results/MB1/`.
- [ ] **Freeze record:** The freeze record is [B1.md](../freeze/B1.md).
- [ ] **Scores reported:** MB1 scores are not reported.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| Block | Start UTC | End UTC | Runs planned | Runs completed | Infra attempts | Grades | `context_too_long` | Hashes equal frozen | Arm N hash unchanged | Holdout check | Spend USD | Cap USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | | | | |
| 2 | | | | | | | | | | | | |

| UTC | Stop or resume | Block | Ruling |
|---|---|---|---|
| `<fill>` | | | |

## B1

The plan is in [B1](../benchmark-overview.md#b1). The batch is `B1`, in 5 blocks.

- [ ] **Approval dialog:** The user approved B1 at `<fill>` UTC, for `<fill>` USD.
- [ ] **Cap:** `cap.txt` has one line per start or resume. They read `<fill>`. The cap source is `<fill>`, and the cap is `<fill>` USD per block.
- [ ] **Run commit:** `RUN_SHA`, HEAD and the tag commit are all `<fill>`.
- [ ] **Times:** The phase started at `<fill>` UTC and ended at `<fill>` UTC.
- [ ] **Reset:** The reset ran once, before block 1. Its post-reset hash is the arm N reference in [B1.md](../freeze/B1.md).
- [ ] **Blocks:** The block table gives each block's runs, infra attempts, grades, `context_too_long` runs, checks and spend.
- [ ] **Stops and resumes:** The stops table lists each stop and each `START_BLOCK` resume with its ruling. It says none when there was no stop.
- [ ] **Results:** The results are in `eval/results/B1/`.
- [ ] **Freeze record:** The freeze record is [B1.md](../freeze/B1.md).
- [ ] **Scores reported:** B1 scores are reported. Its report is the benchmark result.
- [ ] **Filled by:** This section was filled in commit `<fill>`.

| Block | Start UTC | End UTC | Runs planned | Runs completed | Infra attempts | Grades | `context_too_long` | Hashes equal frozen | Arm N hash unchanged | Holdout check | Spend USD | Cap USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | | | | |
| 2 | | | | | | | | | | | | |
| 3 | | | | | | | | | | | | |
| 4 | | | | | | | | | | | | |
| 5 | | | | | | | | | | | | |

| UTC | Stop or resume | Block | Ruling |
|---|---|---|---|
| `<fill>` | | | |

## After B1

- [ ] **Export command:** The user picked the analysis export format at `<fill>` UTC. The export command is `<fill>`.
- [ ] **Fabric:** Fabric was left running.
- [ ] **Aura:** Aura was left running. It is never paused or deleted.
- [ ] **Filled by:** This section was filled in commit `<fill>`.
