# Run plan: P0 to B1

Status: revision 27. It rewrites revision 26 for commit 2b647d8, which moved the phases from a run tree to the main checkout. The earlier revisions and their review notes are in the git history of this file. This plan is not an approval. The user approves each phase in its own dialog.

The plan runs the benchmark in small phases, so an early failure costs little. Each phase must pass its go rules before the next one starts. The order is P0, P1, MB1 and then B1.

- **Runbook:** [runbook.md](runbook.md) is the operator's checklist for MB1 and B1. This plan gives the reasons behind each step.
- **Run log:** [run-log.md](../../runs/run-log.md) records what happened in each phase.
- **Code is the reference:** The scripts in `scripts/runs/` hold the exact steps. This plan names each script and function and holds no code listing. If this plan and a script disagree, stop and ask the user, as the runbook says.

## Where things stand

- **P0:** P0 passed at 88e4797, with `SCRATCH` `fab2-scratch/phases-3`. It ran from 18:40:34 to 18:57:49 UTC on 2026-11-26.
- **P1:** P1 passed at 097ed82, with the same `SCRATCH`. It ran from 19:52:11 to 21:03:34 UTC.
- **MB1 stop:** MB1 stopped at 22:07:13 UTC with `MB1 STOP holdout audit exit 1, block 1`. The stop was a false positive. Commit 8adf048 fixes it. The holdout audit now drops the shingles of public key values.
- **Main checkout:** Commit 2b647d8 runs the phases from the main checkout. Outputs go to git-ignored `runs-local/`.
- **Helpers:** `scripts/runs/phase-watch.sh`, `scripts/runs/phase-preflight.sh` and the shared `phase_table` function in `scripts/runs/benchmark-checks.sh` are committed in b00b445. `phase-check.sh` is committed in a78f509. The `nref.sha256` fix is committed in 4179d4d.
- **Commit first:** `benchmark-phase.sh` stops when `scripts/runs` has a change or an untracked file. The `clean` check also stops on any change outside `docs/` and `.claude/settings.json`. The helpers and their tests are committed, so the tree is clean outside `docs/`.
- **Tag move:** The tag `b1-start-2026-11-26` is at 097ed82. The new code commits mean the tag must move before any phase runs. The tag move needs a user dialog.
- **Approvals:** A fresh MB1 needs a new user dialog. B1 needs its own user dialog. Neither is approved yet.

## Sources

- **Phase script:** `scripts/runs/benchmark-phase.sh` runs every phase. `PHASE` picks the phase.
- **Shared parts:** `scripts/runs/benchmark-checks.sh` is sourced, never run. It sets `START_TAG`, `CERT_SHA`, `B1S_NREF` and the four key and question paths. It defines `phase_table`, `inputs`, `clean`, `in_check`, `env_prefix`, `step` and `stop`.
- **Watcher:** `scripts/runs/benchmark-spend-stop.sh` starts the run command and stops it with SIGINT at the spend cap.
- **Helpers:** `phase-preflight.sh`, `phase-watch.sh` and `phase-check.sh` only read files and git. They are described in "Helpers" below.
- **Redeploy scripts:** `databricks-layer-gate.sh`, `databricks-layer-dryrun.sh` and `databricks-layer-deploy.sh` redeployed arm D before P0.
- **Base doc:** `docs/benchmark-overview.md` section 8 gives the run plan in short form.
- **Plan docs:** `docs/analysis-plan.md` at tag `b1-start-2026-11-26`, `docs/pipeline.md`, `docs/evaluation.md`, `docs/runbooks/eval-and-teardown.md` and `docs/archive/b1/B1-slice.md` hold the design.
- **Freeze template:** `docs/freeze/TEMPLATE.md` at tag `b1-start-2026-11-26` gives the freeze record fields.
- **Run figures:** The cost and time figures come from `fab2-scratch/c2/B1S-copy/runs.jsonl`.

## Stage 1 scoring path

Every phase scores the same way. One LLM grader call scores each completed run. Then `scores` writes `scores.csv`, and `report` writes `report.md`.

- **No checker:** No phase runs `check`.
- **No fact grade:** No phase runs `grade-facts`.
- **No human review:** No phase runs `sample-human` or `scores --human`.
- **Same key files:** `grade` and `scores` both get `--key`, `--holdout-key` and two `--questions` from the `KEYS` array in `benchmark-checks.sh`. So both read the same key, whatever the defaults are. `scores` computes the SQL cap from that key.
- **No DEV batch:** `scores` refuses a DEV batch. No phase scores one, because the phases use only SMOKE3, PILOT, MB1 and B1.
- **Audit:** `audit` still runs. It makes no call.
- **Holdout flag:** To keep holdout key content out of `scores.csv`, `grade` and `scores` first check each run's holdout flag against the key its entry comes from. A mismatch in either direction stops with exit 2 before any grader call or write.
- **Holdout audit:** To catch holdout leaks, MB1 and B1 run `pharma-score holdout-audit` after each block and after `report`. sem1 fixed its flags: `--results-dir`, `--questions`, which repeats, `--key`, `--holdout-key` and `--before-report`.
- **Fence:** To keep arms W and N off the foreign catalog, `run_sql` refuses their Databricks statements that name `supply_demo`, and the auditor flags them. Their Fabric statements on the `SUPPLY_DEMO` lakehouse stay allowed. Arm D does not change.

## Cost and time basis

| Item | Low | High |
|---|---|---|
| Agent run, time | 61 s | 134 s |
| Agent run, token cost | $0.21 | $0.30 |
| Grader call, estimate | $0.022 | $0.022 |
| Wall cost per hour | $3.36 | $3.36 |

- **Run figures:** The low and high run figures are the B1S per-arm means. Arm N had the shortest mean time, 61 s. Arm D had the longest, 134 s. Arm D had the lowest mean cost, $0.21. Arm W had the highest, $0.30. Over all 9 runs, the mean was 94 s and $0.24.
- **Grader figure:** The grader figure is an estimate from the 9 C2 calls, at list price, as fab2 gave it.
- **Wall cost:** The wall cost is the warehouse at about $3 an hour plus Fabric F2 at about $0.36 an hour. The watcher's `HOURLY_USD` default is the same $3.36.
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

## Phase table

The function `phase_table` in `scripts/runs/benchmark-checks.sh` sets every value below from `PHASE`. `benchmark-phase.sh` and all three helpers call it, so they read the same values.

| Phase | Batch | Blocks | Runs per block | Default cap per block | `timeout` per block | Seed | Reset | Questions |
|---|---|---|---|---|---|---|---|---|
| P0 | `SMOKE3` | 1 | 9 | $6 | 2,700 s | 7 | yes | Q1, Q7, Q8 |
| P1 | `PILOT` | 1 | 42 | $22 | 10,800 s | 1 | no | the 14 eval questions |
| MB1 | `MB1` | 2 | 18 | $15 | 5,400 s | 7 | yes | Q1, Q8, Q11, Q14, H5, H6 |
| B1 | `B1` | 5 | 60 | $30 | 14,400 s | 7 | yes | the 14 eval and 6 holdout questions |

- **Allow-list:** `phase_table` fails closed. Any other name, such as `PILOT2` or a typo, makes the script exit 1 before any Aura call.
- **No phase values as inputs:** The operator sets no batch, block count, run count, timeout, seed or question flag. So no wrong pair can occur. The only override is the optional `CAP_USD`.
- **New pilot:** A `PILOT2` needs its own approval and its own `phase_table` entry, added in review.
- **Holdout flag:** MB1 and B1 pass `--holdout-questions eval/questions/holdout.yaml`. P0 and P1 pass none, so they run no holdout question.
- **Timeout:** Each block timeout is about 1.8 to 2.2 times the high time of one block. MB1's 5,400 s is 18 runs × 134 s × about 2.2. Exit code 124 means the block timed out. It is a stop.

## Phase caps

| Phase | Watcher cap per block | Grader calls | Approval asks for, at the default cap |
|---|---|---|---|
| P0 | $6 | 9 | $6.20 |
| P1 | $22 | 42 | $22.92 |
| MB1, 2 blocks | spend so far + $15 | 36 | $30.79 for both blocks |
| B1, 5 blocks | spend so far + $30 | 300 | $156.60 for all 5 blocks |

- **Approval figure:** Each approval figure is the spend cap plus one grader call per run at $0.022. The MB1 figure is 2 × $15 + 36 × $0.022 = $30.79. The B1 figure is 5 × $30 + 300 × $0.022 = $156.60.
- **Run-time cap:** The operator may set `CAP_USD` at the start of a `benchmark-phase.sh` run. It replaces the default cap per block, higher or lower. The user ruled this and trusts the operator to type the value.
- **Cap shape:** An unset or empty `CAP_USD` uses the default. A set value must be a positive decimal with at most 2 places. Any other value exits 2 before `SCRATCH` is made and before any log line. sem1 ruled this.
- **Cap rules:** The cap is one total for the block. In MB1 and B1 it is added to the spend so far, as the default is. It applies the same way to every arm. The script reads it once and unsets it, and `env_prefix` runs every child with `-u CAP_USD`. So no agent ever sees it.
- **Cap record:** The script logs `cap_usd=<value> source=<default|CAP_USD> start_block=<START>` and appends the same line to `$SCRATCH/<PHASE>/cap.txt`. A fresh start writes the first line, and each resume appends one. A leftover `cap.txt` on a fresh start exits 1. The operator copies every line into the freeze record.
- **Approval with a typed cap:** The approval covers the typed cap. Its figure is the block count × `CAP_USD` plus the grader calls at $0.022 each. The freeze input file does not change.
- **Spend cap scope:** The watcher's cap covers the agent runs, the gateway check and the wall cost. The grader is capped by `--max-calls` instead.
- **No run limit:** Every phase sets `MAX_RUNS=999`, as B1S did. The schedule fixes the run count, and the runner ends by itself. A run limit equal to the count would race the runner's exit. The dollar cap is the only stop.
- **Spend so far:** The watcher's spend is the sum of `cost_usd` over every attempt line in `runs.jsonl`, plus `EXTRA_USD`, plus the wall cost since `START_EPOCH`. All blocks of one batch share `$SCRATCH/results/<BATCH>/runs.jsonl`. So the script takes the exact `cost_usd` sum at each block's start as the spend so far. It adds no earlier wall or grader cost, because that would loosen the cap.
- **Wall time:** `START_EPOCH` is set at each block's start, so the wall cost counts only that block.

## Where phases run

- **Main checkout:** Every phase runs from the root of the main checkout. The script stops unless its own folder is `$(pwd -P)/scripts/runs`. So the committed `benchmark-phase.sh`, `benchmark-checks.sh` and `benchmark-spend-stop.sh` are the ones that run.
- **Run commit:** `RUN_SHA` is the commit of the tag that `START_TAG` names. `START_TAG` is set in `benchmark-checks.sh`. `RUN_SHA` must be 40 lowercase hex, and the start line logs it.
- **Docs-only commits:** HEAD may be `RUN_SHA` or a later commit that changes only files under `docs/`. So a run log commit needs no tag move. `benchmark-phase.sh` checks this before it sources `benchmark-checks.sh`, and `clean` checks it again.
- **Tag gate:** After it sources `benchmark-checks.sh`, the script requires that the tag exists and that its commit is `RUN_SHA`. Otherwise it prints one line and exits 2, before the first log line. sem1 ruled the exit codes.
- **Run tools clean:** Before it sources `benchmark-checks.sh`, the script checks inline that `scripts/runs` has no change or untracked file. A changed `benchmark-checks.sh` therefore never runs. fab1 required this as P3.
- **Clean tree:** `clean` stops unless `git status --porcelain --untracked-files=all` is empty outside `docs/` and `.claude/settings.json`. `data/` and `runs-local/` are git-ignored, so git never lists them. A failed git command stops the phase, so the check cannot pass on empty output.
- **When `clean` runs:** `clean` runs at the script start, before the first `uv` call. It runs again at the start of every block that does not reset. That includes P1's one block and the first block of a resume.
- **Data folder:** `data` must be a real folder, not a link, and `$(pwd -P)/data` must equal `MAIN_DATA`. It holds the compile that `databricks-layer-deploy.sh` deployed.
- **SCRATCH:** `SCRATCH` is one attempt folder, `runs-local/set-<N>`. `inputs` stops unless it is outside the checkout or git-ignored. Every log and result lives there.
- **Folder layout:** The phase log, watcher logs, cap file, nref file, freeze reference and done markers are in `$SCRATCH/<PHASE>/`. The results are in `$SCRATCH/results/<BATCH>/`. The freeze input file is `$SCRATCH/freeze/<BATCH>.inputs.sha256`.
- **Console file:** The operator sends the script's output to `$SCRATCH/<PHASE>.console` and appends `exit <rc>` as its last line. `phase-check.sh` needs `exit 0` there.
- **Shared SCRATCH:** MB1 and B1 share one `SCRATCH`, because B1 compares its graph hash with `$SCRATCH/MB1/nref.sha256`.
- **History:** Until 2b647d8, phases ran from a detached run tree, `fab2-scratch/run-413ab6a`, with `data` linked to `MAIN_DATA` and an exclude list for uncommitted freeze and result paths. P0 and P1 ran that way.

## Inputs

- **`PHASE`:** `PHASE` is required. It is P0, P1, MB1 or B1.
- **`SCRATCH`:** `SCRATCH` is required. It is the attempt folder above.
- **`RUN_SHA`:** `RUN_SHA` is required. It is the commit of the tag `START_TAG` names.
- **`MAIN_ENV`:** `MAIN_ENV` is required. It is the path of the main checkout's `.env`, and it must be a file. Nobody prints its values.
- **`MAIN_DATA`:** `MAIN_DATA` is required. It is the absolute path of the checkout's `data/`.
- **`DEPLOY_PLAN_SHA`:** `DEPLOY_PLAN_SHA` is required. It is the deploy plan sha256 from the redeploy log, as 64 lowercase hex.
- **`DBX_PROFILE`:** `DBX_PROFILE` is required. It is the Databricks profile the redeploy used. Every `uv run` and the Genie export use it.
- **`GATEWAY_CHECK_USD`:** `GATEWAY_CHECK_USD` is required. It must be digits with an optional decimal part, because the watcher's awk would read a typo as 0.
- **`AURA1_DB_ID`:** A fresh start that resets needs `AURA1_DB_ID`. It is the bare id that `CALL db.info() YIELD id RETURN id` returns on instance 1. The operator passes it as `$(cat runs-local/aura1-db-id.txt)`. That file is git-ignored, inside `MAIN`. No log holds it.
- **`NREF`:** P1 needs `NREF`, which is P0's reset hash, as `sha256:` and 64 lowercase hex. Every other phase stops if `NREF` is set.
- **`START_BLOCK`:** A resume of MB1 or B1 sets `START_BLOCK`. P0 and P1 stop if it is set.
- **`CAP_USD`:** `CAP_USD` is optional. It is described in "Phase caps".
- **Not inputs:** A set `CERT` or `WATCHER` stops the script. The script takes the cert path from the run venv and the watcher from its own folder. sem1 ruled both.
- **Exit codes:** A failed check before the first log line prints one line and writes no log. It exits 1 for a bad input or tree and 2 for the tag gate or a bad `CAP_USD`. A rerun with the same `SCRATCH` is then still a fresh start. After the start line, every `STOP` line exits 1. fab1's note N1 asked for this.
- **Key and question files:** A missing key or question file prints one line and exits 1 before the first command. sem1 ruled this.

## Fresh start, resume and new attempt

- **Fresh start:** To stop a second reset by accident, a fresh start needs an empty log, no batch folder, no nref file, no freeze input file, no freeze reference, no cap file and no done marker. `inputs` checks each one.
- **Resume:** To restart MB1 or B1 after a stop without a second reset, the operator sets `START_BLOCK=k`. The script reads `NREF` from `$SCRATCH/<PHASE>/nref.sha256` and checks its shape. Markers `block-1.done` to `block-<k-1>.done` must exist, and `block-<k>.done` must not. A resume skips the reset. It still needs fab2's go after the stop. sem1 ruled this.
- **Resume at block 1:** `START_BLOCK=1` resumes a block 1 that passed its reset, hash check and neo check and then stopped. A resume never resets. It needs a valid nref file. It takes a fresh snapshot, which must equal `NREF` before any run. A missing or bad nref file, or a hash mismatch, is a hard stop. sem1 ruled these conditions.
- **Graded runs:** On a resume, the grade count skips runs that already have a grade row, and the runner skips runs that already finished.
- **Resume cost:** A resume makes one more live Genie export and one more gateway check.
- **New attempt:** A stop that rules out a resume needs a new batch after a ruling. The operator then uses a new `runs-local/set-<N>`. The stop message says "start a new batch after a ruling, never a second reset".

## Before the runs

`benchmark-phase.sh` runs these steps once per script run, in this order.

- **Cap record:** The script writes the cap line, then runs `clean "script start"`.
- **Locked sync:** The first `uv` call is `uv sync --locked`. It fails if `uv.lock` does not match `pyproject.toml`, so the lock cannot drift. sem1 ruled this.
- **Cert bundle:** The run venv's Python prints `certifi.where()`. The bundle must exist and match `CERT_SHA`. The log records its path and hash. The lock pins certifi, so the hash stays the same for every phase on one run commit.
- **One environment:** `env_prefix` sets `E`, the prefix for every child. It removes any shell `NEO4J_*` value, because a shell value beats `.env` and could point at another instance. It removes `PHARMA_NEO4J_INSTANCE`, because `pharma-eval` refuses to start when it is set. It sets `PHARMA_ENV_FILE`, `SSL_CERT_FILE` and `DATABRICKS_CONFIG_PROFILE`. The shell profile beats `.env`, so a stale `.env` profile never reaches the gateway.
- **Reset selector:** Only the `pharma-neo reset` call adds `PHARMA_NEO4J_INSTANCE=scored`, because reset refuses to run without it. The user chose this on 2026-11-26, after P0 stopped at gateway-check.
- **Run records:** The script writes `commit.txt` and `inputs.sha256` to `$SCRATCH/<PHASE>/`. A resume of MB1 or B1 then runs `in_check`.
- **Arm D hash:** `DSNAP` is `layer_snapshot` from the committed `semantic/databricks/snapshot.json`. It must be `sha256:` and 64 lowercase hex.
- **Plan pin:** The script stops unless `data/semantic/databricks/deploy_plan.json` has the sha256 `DEPLOY_PLAN_SHA`. A missing plan also stops it.
- **A2:** The script stops unless the `layer_snapshot` in `data/semantic/databricks/snapshot.json` equals `DSNAP`. This is fab1's A2.
- **Live Genie check:** To prove arm D's live Genie space holds `RUN_SHA`'s content, the script exports the live space before the first paid call. `pharma-dbx genie-check --dir data/semantic/databricks` then compares it with the deployed compile. It stops on any difference. sem1 ruled the check.
- **Content compare:** The Genie server stores a space in its own form, so a hash of the export never equals the compile's hash. `genie-check` makes the same three rewrites to both sides and compares them as JSON. The user chose a content compare over a hash on 2026-11-26. `genie-check.out` names JSON paths only, never values.
- **Fresh export:** The script first removes any `genie-live.json` and `genie-check.out` left by an earlier run. A failed export then cannot leave an old file for the check to read. This is fab1's D1.
- **One space id:** The export and arm D's tools both read `PHARMA_GENIE_SPACE_ID` through `GENIE_SPACE_VAR`. So a match proves the space the tools use holds the right content. The check reads no id file and logs no id. sem1 ruled this.
- **Server fields:** A difference that the three rewrites do not cover stops the phase. It goes to sem1 as a design question. Nobody filters fields to make it pass.
- **When the Genie check runs:** It runs once per script run, for every phase, and on every resume. It does not run at each block start. sem1 ruled this.
- **Gateway check:** `pharma-eval gateway-check` runs last.
- **Freeze write last:** A fresh MB1 or B1 then writes `$SCRATCH/freeze/<BATCH>.inputs.sha256` and its own sha256 to `$SCRATCH/<PHASE>/freeze-in.sha256`. A failed setup call then leaves no freeze file, so a fresh start can run again. The user chose this on 2026-11-26.
- **No setup rechecks:** The script runs no pytest, `--help` greps, `pharma-infra env check`, `fabric capacity show` or offline order check. These were validated before the start tag, and the tagged code cannot change. The user removed them on 2026-11-26.

## Each block

The script repeats these steps for blocks `START` to `BLOCKS`. P0 and P1 have one block.

- **One reset:** To give every block the same graph with one Aura write, the script resets only at block 1 of a fresh start. Every later block and every resume runs `clean`, then `pharma-neo snapshot`, and compares the hash with `NREF`. A mismatch stops the phase. This is the user's choice, and it supersedes sem1's Q5 ruling.
- **Inputs at block start:** Blocks after the first block of a script run also run `in_check` at their start.
- **Reset:** Each reset is a live write to Aura instance 1. `pharma-neo reset --expect-db-id` refuses before any write unless `db.info()` returns `AURA1_DB_ID`. Then it wipes, builds from the checkout and writes the snapshot, all on one connection. Aura is never paused or deleted.
- **Identity line:** The reset's `reset: ...` line goes in the log, as evidence of the identity gate. The helpers never print it.
- **Reset failure:** A failed reset writes only its stdout and exit code to the log. Then the phase stops. It writes no nref file, so a resume also stops. Nobody retries the reset. The graph is treated as possibly wiped, and the operator tells sem1 and fab2.
- **No secrets in the log:** The reset's stdout holds only the identity line, the statement count and the hash line. Its stderr can name the Aura host, so stderr stays on the operator's terminal and never goes into a log file. Nobody filters stderr to make it safe.
- **Snapshot output:** `--out` keeps each snapshot in `$SCRATCH/<PHASE>/`, off the tracked `semantic/neo4j/snapshot/` path. The hash is on the last output line.
- **Hash prefix:** `pharma-neo` prints bare hex. The script checks that each hash is exactly 64 lowercase hex, and only then adds `sha256:`. A value that fails the check stops the phase. sem1 ruled this.
- **Reference file:** Block 1 of MB1 or B1 writes `NREF` to `$SCRATCH/<PHASE>/nref.sha256` after the neo check passes. A resume reads it. A failed neo check leaves no nref file, so a resume stops.
- **B1S compare:** Each block logs whether its hash equals the B1S reference, `B1S_NREF`. It is not a stop, because main's build can give another graph than 620023f's.
- **MB1 compare:** Each B1 block also logs whether its hash equals `$SCRATCH/MB1/nref.sha256`. It is not a stop.
- **Neo check:** `pharma-neo check` runs once, in block 1 of a fresh start, after the reset. Later blocks and a resume rely on the snapshot hash.
- **Watcher:** The script runs `pharma-eval run` under `benchmark-spend-stop.sh`, inside `timeout -k 300` with the block timeout. It passes `RUNS_FILE`, `LOG_FILE`, `CHILD_OUT`, `SPEND_CAP`, `MAX_RUNS=999`, `START_EPOCH` and `EXTRA_USD="$GATEWAY_CHECK_USD"`. The watcher logs to `$SCRATCH/<PHASE>/b<K>-watch.log`, and the run output goes to `b<K>-run.out`.
- **Run command:** Block k reruns the full batch command with `--replicates k` and `--results-root "$SCRATCH/results"`. The runner skips every run that already finished, so block k runs only replicate k.
- **Exit code kept:** The run's exit code is kept, so the after snapshot runs on every exit and the log names the stop reason.
- **After hash:** The after snapshot must equal the before hash. Then a non-zero run exit stops the phase.
- **Infra and finished counts:** The block's infra attempts must stay at or under 10% of its runs. Its finished runs must equal the planned count.
- **Grade count:** The script counts the runs to grade with the same rule as `cmd_grade`. A run needs a grade when its last attempt has no `infra_error`, it is not `context_too_long`, and it has no `grades.jsonl` row. The script makes no `grade --max-calls 0` call and parses no prose. sem1 ruled this.
- **Grade calls:** One call grades the first run with `--run-id` and `--max-calls 1`. One call grades the rest with `--max-calls N-1`. A recount must then give 0.
- **Safe count:** `grade` stops before any call when more runs need a grade than its cap. So a count that is too low spends nothing.
- **Grade timeout:** The 3,600 s timeout allows about 61 s per call for 59 calls. This figure is not measured. A timeout exits 124 and stops the phase, and a resume skips the runs already graded.
- **Inputs before grade and scores:** MB1 and B1 run `in_check` before grading and before `scores`. Each `in_check` logs the freeze file's sha256. sem1 ruled this on fab1's point.
- **Hash check:** To prove every run used the frozen layers, the script checks the latest attempt of each finished run. The finished runs must number `PLANNED × K`. Every `manifest_hash` must be one 64-hex value. Arms D, N and W must each have a run. Every arm D run must have `DSNAP`, and every arm N run must have `NREF`. fab1's R1 added the count, shape and arm checks, because the check passed empty before.
- **Holdout audit per block:** MB1 and B1 run `holdout-audit --before-report` after each block. Its output goes to `$SCRATCH/<PHASE>/b<K>-holdout_audit.txt`, never to `log.txt`. The log gets one pass line. sem1 ruled this.
- **Audit tests:** Every holdout run has `holdout` true and an id from `holdout.yaml`. Holdout runs are kept out of the eval mean. No holdout-only key value or 6-word holdout shingle appears in any eval run's files. No holdout table name appears in `scores.csv` or `report.md`. Since 8adf048, the shingles of public key values are dropped first.
- **Spend check:** The run spend after the block must stay under the block's watcher cap. The watcher already stops at the cap, so this check confirms it.
- **Context too long:** The log counts each block's `context_too_long` runs. It is a result, not a stop.
- **Done marker:** A block that passes every check writes `$SCRATCH/<PHASE>/block-<k>.done`, so a resume can skip it. sem1 ruled this.
- **Per-block scoring:** Each block is graded and scored when it ends, for operational checks only. Interim scores are not shared as results. sem1 agreed.

## End of the script

- **Report once:** `report` runs once, after the last block.
- **Final holdout audit:** MB1 and B1 then run the holdout audit again with no flag, so it also scans `report.md`. A missing `report.md` exits 2 and stops. Its output goes to `$SCRATCH/<PHASE>/final-holdout_audit.txt`.
- **Last line:** The last log line is `<PHASE> done`.
- **Warehouse:** Stop the warehouse after the run unless it is the shared warehouse 1ad956697a680c71. Nobody touches that one. It stops by its own auto-stop.

## Helpers

All three helpers source `benchmark-checks.sh` and call `phase_table`. They only read files and git, make no live call and never print the reset identity line.

- **Preflight:** `scripts/runs/phase-preflight.sh` checks a fresh start before the operator runs the phase. It takes the same settings as the phase. It checks the tag, HEAD, the clean tree, the data folder, the plan pin, the linked snapshot, `MAIN_ENV`, `DBX_PROFILE`, the shape of `GATEWAY_CHECK_USD` and any `CAP_USD`, that `CERT` and `WATCHER` are unset, the key and question files, `AURA1_DB_ID`, `SCRATCH`, leftover files, `NREF` and that no phase process runs. For B1 it also checks for `$SCRATCH/MB1/nref.sha256` and an MB1 log that ends in `done`. It prints `READY` with exit 0 or `NOT READY` with exit 1. It refuses a set `START_BLOCK`.
- **Watch:** `scripts/runs/phase-watch.sh` prints the last log line, the block, the last watcher line, the runs finished, the run cost and the last spend line. It reads only the lines after the last `start, phase` line. It exits 1 on a `STOP` line, a stall of 600 s with no new log line and no changed file in `$SCRATCH/<PHASE>` or the results folder, a missing phase process, or no log and no process. With `INTERVAL` set, it repeats until the log ends in `done` or one of those exits happens. The loop still runs inside `timeout`.
- **Check:** `phase-check.sh` checks a finished phase against the runbook's check list and prints the values the run log needs. It prints `ALL PASS` with exit 0 or `CHECK FAILED` with exit 1. After a resume, only `STOP` lines after the last start line fail it. Each script run that reached a block start needs its own clean, Genie and gateway lines. A B1 `equals MB1 reference: no` line and a script run that stopped before any block each give a `NOTE`, which the operator reports to the user.

## Arm D redeploy

The arm D redeploy is done. `databricks-layer-deploy.sh` ran at 91e07ce on 2026-11-26, from 16:12:03 to 16:18:18 UTC, with `SCRATCH` `fab2-scratch/redeploy-3`. The Setup section of the run log records it. The three redeploy scripts are the spec. The git history of this file holds the full design and its rulings.

- **No D deploy during the phases:** No arm D deploy runs from the redeploy's check to the end of B1. A need for one stops the phase under the "Change needed" rule.
- **Proof at each start:** The live Genie check at each `benchmark-phase.sh` start proves that the deployed space still holds the committed content.
- **Two approvals:** A new redeploy would need two user dialogs: one for the offline prep and dry run, and one for the live deploy after fab2 shows `delta.txt` and the dry-run result.
- **One live attempt:** `databricks-layer-deploy.sh` refuses when `$SCRATCH/redeploy` already holds live output. A retry uses a new `SCRATCH`, a fresh prep and a new prep approval. Nothing deletes the old output.
- **Deploy output:** `deploy.out`, `deploy.err`, `dry-run.out`, `compile.out` and `grants.out` can hold the host, the space id or SQL text. They stay in scratch. The log and the freeze give only their sha256.

## P0: smoke on the merged main

P0 proves that the whole Stage 1 path runs on main. The path is the arm N reset, the run, `grade`, `audit`, `scores` and `report`. P0 passed. P0 on main is also the freeze check.

- **P0 approval text:** "P0: 9 runs, Q1, Q7 and Q8 × arms W, D and N, once, on main. Spend cap $6 per block by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 9 grader calls, $6.20 in all at the default cap. It includes one live write to Aura instance 1: `pharma-neo reset --expect-db-id`, which wipes and rebuilds the scored graph. Aura is not paused or deleted. It also makes one live read-only Genie export before the first paid call."
- **Questions:** P0 uses the same three questions as SMOKE1 and SMOKE2, so its runs can be set beside theirs. git ignores smoke batches.
- **Reference:** P0's reference is the hash its own reset printed. It equals the B1S reference.
- **Reported as:** The results report gives P0 one pass or fail line. Its scores are not reported.

## P1: pilot

P1 is the runbook's pilot. It runs all 14 eval questions on every arm once, for 42 runs. Its purpose is to find infra and contract bugs. P1 passed.

- **P1 approval text:** "P1: the 42-run pilot, 14 eval questions × arms W, D and N, once. Spend cap $22 per block by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 42 grader calls, $22.92 in all at the default cap. This approval covers only the infra re-runs inside this batch. A whole new pilot, such as one after a layer fix, needs its own approval. It also makes one live read-only Genie export before the first paid call."
- **Reference:** P1 sets `NREF` to P0's reset hash and skips the reset.
- **Fixes:** A fix found in P1 applies to every arm. It goes in the change log of `docs/analysis-plan.md` at tag `b1-start-2026-11-26`. A new pilot then runs as `PILOT2`, after its own approval.
- **Layer change:** If the pilot forces a layer change, the holdout set is rewritten before B1, and the new pilot needs its own approval. P1 forced no layer change.
- **Reported as:** P1 scores do not go in the results report. The report names the pilot as a tuning step and gives its run count and infra counts only.
- **Demo:** Whether the pilot also serves as the demo is the user's call. Until the user answers, the pilot is not a demo.

## MB1: mini-B1

MB1 tests the B1 path at small size before the paid B1 runs. It runs 6 questions on every arm in 2 blocks of one replicate, for 36 runs. Its scores are not reported.

- **Purpose:** MB1 tests the holdout path, the holdout audit, the multi-block steps and scoring across repeats. The multi-block steps are the hash match and the input-hash check.
- **Questions:** sem1 approved Q1, Q8, Q11, Q14, H5 and H6. Together they run every scoring path at least once.
  - **Numeric tolerance:** Q1 is a parity question with a numeric tolerance.
  - **Governance refusal and SQL cap:** Q8 is a governance question, so it tests the refusal and the SQL cap.
  - **Fact grading on wording:** Q11 is a deep-traversal question that is graded on its facts.
  - **Memory:** Q14 is the memory question.
  - **Cross-platform and holdout:** H5 is a cross-platform holdout question. H6 is a governance-subtle holdout question.
  - **No holdout SQL cap:** A holdout run with a SQL cap is not required, because synthetic tests cover the redaction. Nobody reads the holdout key to check.
- **Seed:** MB1 uses seed 7, the B1 seed, so it runs the same schedule code as B1.
- **Reset:** MB1 resets once, before block 1. Block 2 checks the arm N hash against block 1's and makes no write.
- **Inputs file:** MB1 writes its own `$SCRATCH/freeze/MB1.inputs.sha256`. It does not reuse B1's file. sem1 ruled this.
- **Starts when:** The tag has moved to the new run commit, `docs/archive/b1/B1.md` is recorded, and the user has approved a fresh MB1 in a new dialog.
- **MB1 approval text:** "MB1: 36 runs in 2 blocks, Q1, Q8, Q11, Q14, H5 and H6 × arms W, D and N, one replicate per block. Spend cap $15 per block above the spend so far by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 36 grader calls, $30.79 in all at the default cap. Block 1 starts with one live write to Aura instance 1: `pharma-neo reset --expect-db-id`, which wipes and rebuilds the scored graph. Block 2 checks the graph hash and makes no write. Aura is not paused or deleted. It also makes one live read-only Genie export before the first paid call. A resume makes one more."
- **Reported as:** The results report gives MB1 one pass or fail line, its run count and its infra counts.
- **Fix after MB1:** A fix found in MB1 is a code change, so it changes the run commit. What must rerun after such a fix is a design point for sem1.
- **Go:** fab2 gives the go to B1 when `benchmark-phase.sh` with `PHASE=MB1` exits 0, `phase-check.sh` prints `ALL PASS` and olliz's check passes. fab1 was shut down on 2026-11-26, so the user named olliz on 2026-11-27.

## B1: one script, five blocks

Each block runs one replicate of all 20 questions on every arm, for 60 runs. Five blocks give the 300 runs of B1. One script run does all five.

- **Order:** The schedule seeds each replicate block on its own, with the string `"<seed>:<replicate>"`. So `--replicates k` gives the same first k blocks as `--replicates 5`. The block runs keep the exact seeded order of one 300-run batch. Only the time gaps between blocks change.
- **Reset:** `pharma-neo reset --expect-db-id` runs once, before block 1. Blocks 2 to 5 run `pharma-neo snapshot` first and stop if the hash differs from block 1's post-reset hash. This is the user's choice.
- **Same SCRATCH as MB1:** B1 uses the `SCRATCH` of the MB1 that passed, so it can log the MB1 compare.
- **Self-checks:** After each block, the script checks the go rules itself and stops on any failure. They cover the run exit code, the finished count, the infra count, the grade rows, the hashes, the holdout audit and the spend.
- **No change between blocks:** No layer, prompt, key, config or code change happens between blocks, for any reason. If something seems to need one, the phase stops and the point goes to sem1.
- **Drift:** The drift table compares early replicates with late ones. Its window is the full block span. The report gives each block's start and end time in UTC, and the drift table says so.
- **Starts when:** The user has approved the B1 total, $156.60 at the default cap, in its own dialog, and fab2 has given the go after MB1.
- **B1 approval text:** "B1: five blocks of 60 runs, 20 questions × arms W, D and N, one replicate per block, in one script run. Spend cap $30 per block above the spend so far by default, or the `CAP_USD` the operator types at the start, which the operator's approval covers. The value used is logged and frozen. It adds 60 grader calls per block, $156.60 in all at the default cap. Block 1 starts with one live write to Aura instance 1: `pharma-neo reset --expect-db-id`, which wipes and rebuilds the scored graph. Blocks 2 to 5 check the graph hash and make no write. Aura is not paused or deleted. It also makes one live read-only Genie export before the first paid call. A resume makes one more."
- **Stop inside B1:** A stop ends the script. The next step waits for fab2's go, and a resume uses `START_BLOCK`.
- **Freeze table:** After the script ends, the operator fills the Blocks table in `docs/archive/b1/B1.md` from the B1 log.
- **After block 5:** `report` on all 300 runs gives the B1 result.
- **Results format:** The results stay JSONL and CSV. The user picks an analysis export format after B1.

## Freeze records

- **Two records:** `docs/archive/b1/PILOT.md` and `docs/archive/b1/B1.md` hold the same fields, so the two can be compared field by field. B1.md adds a Blocks table. No field may hold a secret value.
- **When filled:** PILOT.md is filled before the first pilot call. B1.md is filled after a clean pilot and before MB1. Its arm N reference, its cap and its Blocks table come from the B1 log after B1 ends.
- **Late PILOT.md:** fab2 filled PILOT.md after P1, at 21:39 UTC, from the P1 log. The user chose this in a dialog.
- **Where they are now:** Both records were filled in the old run tree, at `fab2-scratch/run-413ab6a/docs/freeze/`. Copies were then in `docs/freeze/` in the main checkout, uncommitted. They are now in `docs/archive/b1/`. The old copies stay where they are.
- **B1.md refresh:** P1 ran at 097ed82 in the run tree, so PILOT.md keeps its values. B1.md names 097ed82 and the run tree. After the tag moves, fab2 refills its run commit, start tag and data fields for the main checkout, before MB1.
- **Not committed during the phases:** No freeze record and no MB1 or B1 result is committed during the phases. Committing them is one step after B1 ends, and it needs its own user approval. sem1 ruled this.
- **Fields:** Each record gives these fields:
  - **Run commit:** The file gives the full main commit sha.
  - **Grader:** The file gives the grader pin, 2df17b6, and the main commit it is ported into.
  - **Key and question files:** The file gives the sha256 of the four files from `inputs.sha256`. It gives hashes only, never contents.
  - **Arm D hash:** The file gives `layer_snapshot` from `semantic/databricks/snapshot.json` at the run commit.
  - **Arm N reference:** The file gives the post-reset arm N hash that the phase compares against.
  - **TLS:** The file gives the certifi version, the bundle path from the log, the bundle sha256 and the scope. `SSL_CERT_FILE` is set process-wide for every step, as sem1's TLS ruling says.
  - **Script and watcher:** The file gives the repo paths and the exact command lines of `benchmark-phase.sh` and the watcher, with no secret values.
  - **Cap:** The file gives every `cap.txt` line in order.
  - **Arm D deploy:** The file gives the deploy commit, the deploy log path in scratch and the sha256 of `log.txt` and `deploy.out`. Revision 26 also required the deploy commit to equal the run commit. That rule is an open point below.
  - **SQL and plan pins:** The file gives the SQL pin and the `deploy_plan.json` sha256 from the redeploy log, with the SQL pin's one-line command.
  - **Genie space:** The file gives the sha256 of the Genie space id, from `space-id.sha256`. It says the live Genie content matched the compile. The id itself stays in `MAIN_ENV`.
- **Layer change:** A layer change found by the pilot is a code change. It goes through review, a merge to main and its own user-approved push. The new commit becomes `RUN_SHA`, and B1.md names it. This is allowed only before the first scored B1 call. A layer change mid-B1 stops the phase, and the case goes to sem1 and then the user.
- **One commit per batch:** Mixed `RUN_SHA` values inside one batch are never allowed.
- **B1-slice record:** `docs/archive/b1/B1-slice.md` stays as the B1S slice record. It gains one dated line: the rule that nothing merges before the pilot and full benchmark are scored is superseded by the Stage 1 move to main, per sem1's ruling.

## Go rules for every phase

All of these must hold before the next phase starts. For MB1 and B1, the script checks them after each block.

- **Run exit:** The runner exits 0. The block's finished runs equal the planned count.
- **Infra:** No run ends as `infra_error` after its retries. Infra attempts stay at or under 10% of the block's runs. That allows 0 in P0, 4 in P1, 1 in an MB1 block and 6 in a B1 block. An infra attempt that a retry passed is valid data. It is logged and counted, and the report lists every infra attempt.
- **Grades:** `grades.jsonl` holds one row for each completed run, and every `grade` step exits 0.
- **Scores:** `scores` writes one row for each run. The hash check passes.
- **Report:** `report` writes `report.md` after the last block.
- **Arm N graph:** Each block's before hash equals `NREF`, and its after hash equals its before hash.
- **Spend:** The spend stays under each block's cap.
- **Holdout audit:** The holdout audit passes after each MB1 and B1 block and after the report.
- **Context too long:** Each `context_too_long` run is counted in the log and listed in the run log. It is a result, not a stop.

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
- **Phase name:** The phase name is not in `phase_table`.
- **Start or resume:** A fresh start finds state from an earlier start. Or a resume finds no nref file, a bad nref shape, a missing done marker or a done marker for its own block. Or `NREF` or `CERT` is set against the phase's rule. A bad nref file or a resume hash mismatch never leads to a second reset.
- **Run commit or tree:** HEAD is not `RUN_SHA` or a docs-only commit after it, or the tree is not clean outside `docs/` and `.claude/settings.json`.
- **Change needed:** Something between blocks seems to need a layer, prompt, key, config or code change.
- **Freeze hashes:** A run's hashes do not equal the phase reference.
- **Files or certificate:** A key or question file is missing, or the certifi bundle's hash is wrong.
- **Inputs changed:** An MB1 or B1 `in_check` against its freeze input file fails.
- **Data folder:** `data` is a link, is missing or is not `MAIN_DATA`. Or the deploy plan sha256 is not `DEPLOY_PLAN_SHA`, or the linked snapshot is not `DSNAP`.
- **Live Genie:** The live Genie content differs from the deployed compile at a `benchmark-phase.sh` start. Nobody redeploys arm D or repoints the config to clear it during a batch. The case goes to fab2, and to sem1 on a design point.

## Who approves what

- **Paid spend:** The user approves P0, P1, MB1 and the B1 total, each in its own dialog. Each approval uses the text and figure in its phase section. An approval with a typed `CAP_USD` covers the figure at that cap. No ruling in this plan is an approval.
- **Aura write:** The P0, MB1 and B1 approvals each name one live Aura write.
- **Tag move:** Each move of the start tag needs a user dialog.
- **Go between phases:** fab2 gives each go after olliz checks the phase output.
- **Stops and resumes:** fab2 rules on an infra or grader stop and gives the go for a resume. sem1 rules on a design stop.
- **Writes to Aura:** Only the operator runs a reset. Aura is never paused or deleted.
- **Commit after B1:** Committing the freeze records and the MB1 and B1 results needs its own user dialog.

## Rulings still in force

- **fab2 rulings:** sem1 confirmed fab2's S2, S3 and S4. S2 is the infra rule in the go and stop rules. S3 is the line in the P1 approval text. S4 makes `pharma-neo reset --expect-db-id` the reset on main.
- **Q1, run commit:** sem1 chose Option B. Every phase runs from the merged main tip, because 620023f cannot run the Stage 1 grader.
- **Q2, holdout rewrite:** A layer change forced by the pilot means a holdout rewrite before B1 and a new pilot approval.
- **Q3, pilot scores:** P0 and P1 scores are not reported. The demo question is the user's.
- **Q4, interleave and drift:** The seeded blocks stay. The drift window is the full block span. Nothing changes between blocks. The report is built once, after block 5.
- **Q5, reset:** The user's one-reset rule supersedes sem1's reset before every block.
- **User, about 20:30Z on 2026-11-25:** No run starts until everything is merged and reviewed. The order is P0, P1, MB1 and B1. Each batch resets once. One script runs all B1 blocks and checks the go rules itself.
- **One script:** sem1 ruled one phase script chosen by `PHASE`, `RUN_SHA` as a required input, the cert from `certifi.where()`, no count step and the holdout audit output in files.
- **Run-time cap:** The user asked for an optional cap at run time. sem1 named it `CAP_USD` and ruled its shape, its log line and `cap.txt`. fab1 added that it is one block total, the same for every arm, never passed to the agents and read once per run.
- **Live Genie check:** sem1 ruled the check before the first paid call, once per script run and on every resume. The user chose the content compare on 2026-11-26.
- **Script names:** The user renamed the run scripts. `phase.sh`, `lib.sh` and `watch.sh` became `benchmark-phase.sh`, `benchmark-checks.sh` and `benchmark-spend-stop.sh`.
- **Watcher fails closed:** The user ruled on 2026-11-26 that a failed read in the watcher sends SIGINT, as a cap would.
- **Changes on 2026-11-26:** The user moved the freeze write after the setup calls and removed the offline order check, the plan-exists check, the clean check before the reset and the neo check in later blocks. Commit 097ed82 has them.
- **Main checkout:** Commit 2b647d8 runs phases from the main checkout, with docs-only commits allowed and outputs in `runs-local/`.
- **Helpers and review fixes:** The next commits add `phase-preflight.sh`, `phase-watch.sh` and `phase-check.sh`, with the fixes the user chose from olliz's review. One fix writes `nref.sha256` only after the neo check passes. A docs commit then updates this plan, the runbook, the run log, the freeze template and `benchmark-overview.md`.

## History

- **Run tree:** Until 2b647d8, phases ran from the run tree `fab2-scratch/run-413ab6a`, with a `data` link and per-phase exclude lists.
- **Hand-started blocks:** Revision 12 dropped the phase names P2 to P6 and the per-block inputs. One script now runs every block.
- **Revision 13 removals:** The `RUN_SHA` placeholder, the `CERT` input, the count step, the reset wrapper and the separate phase scripts are gone.
- **Tag moves:** The tag pointed at 413ab6a, 9ad91a4, 91e07ce, 69594aa, 88e4797 and then 097ed82. Each move followed a stop and its fix. The next move goes to the tip after the docs commit, through its own dialog. The run log gives each ruling.

## Open points

- **Results commit path:** The results now live in git-ignored `runs-local/set-<N>/results/`. Where they go in the repo after B1 needs a ruling before the commit dialog.
- **Deploy commit:** Revision 26 required the deploy commit to equal the run commit. The deploy ran at 91e07ce, and the run commit has moved since. sem1 rules whether the freeze field keeps that rule.
