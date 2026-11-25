# Runbook: run the evaluation, then stop cost and tear down

This runbook runs the agent evaluation from pilot to report. It then stops the cloud bill each day and deletes every resource at the end. Run every command from the repository root.

![One eval run](../images/eval-run.svg)

Related docs:

- [Evaluation design](../evaluation.md)
- [Architecture](../architecture.md)
- [Pipeline](../pipeline.md)
- [Knowledge layers](../knowledge-layers.md)
- [Local development](local-dev.md)
- [Fabric and Databricks setup](fabric-databricks.md)
- [Neo4j Aura setup](neo4j-aura.md)
- [Fabric commands](fabric-commands.md)
- [Analysis plan](../analysis-plan.md)

## Key terms

- **Arm:** An arm is one agent setup. W uses the warehouse only, D adds the Databricks semantic layer and Genie, and N adds the Neo4j graph.
- **Batch:** A batch is one named set of runs. Its files land in `eval/results/<batch>/`.
- **Smoke batch:** A smoke batch is a short test batch. Name it `SMOKE<n>`, for example `SMOKE2`. git ignores `eval/results/SMOKE*/`, so smoke batches stay out of git. Use capital letters, because git on Linux matches the name by case.
- **Run:** A run is one arm answering one question once. Its id is `<batch>_<arm>_<question>_r<replicate>`, for example `B1_D_Q7_r3`.
- **Replicate:** A replicate is one repeat of a run. The full batch uses 5 replicates.
- **Pilot:** The pilot is one replicate per arm per eval question. It finds infra and contract bugs. Pilot scores are never reported.
- **Freeze:** The freeze fixes both layers and the harness before the full batch. After the freeze, nothing in the layers or the harness changes.
- **Holdout set:** The holdout set is six questions by an author who never read the semantic layers. The layers take no changes based on them. It tests whether a layer was tuned to the eval set.
- **Infra failure:** An infra failure is a run that a platform or network problem ended. Only infra failures are re-run.
- **Role principal:** A role principal is the service principal for one business role. Every tool call in a run uses the principal for the question's role.

## What lands where

`pharma-eval run` and `pharma-score` write everything under `eval/results/<batch>/`.

| File | Written by | What it holds |
|---|---|---|
| `runs.jsonl` | `pharma-eval run` | One C4 record per attempt. Retries append new lines. |
| `transcripts/<run_id>.json` | `pharma-eval run` | The full run: system prompt, messages, tool calls and their envelopes. |
| `raw/<run_id>.jsonl` | `pharma-eval run` | The run log: start, model, tool and end events. |
| `transcripts/<run_id>.attempt<n>.json` | `pharma-eval run` | A retry's transcript. The first attempt has no suffix. |
| `checks.jsonl` | `pharma-score check` | Checker parts and deferred facts per run. |
| `fact_grades.jsonl` | `pharma-score grade-facts` | Fact grader scores for each run's deferred facts. |
| `fact_grade_failures.jsonl` | `pharma-score grade-facts` | Fact grader replies that did not parse. A reply can quote the key. |
| `grades.jsonl` | `pharma-score grade` | Blind LLM grader scores. |
| `audit.jsonl` | `pharma-score audit` | Governance violations, blocked calls, fairness flags and ungraded notes per run. |
| `human_review.csv` | `pharma-score sample-human` | The blind sample for the human reviewer. |
| `human_review_key.csv` | `pharma-score sample-human` | The map from review id to run id and arm. Keep it from the reviewer. git ignores it until the review ends. |
| `scores.csv` | `pharma-score scores` | One row per run. The first 17 columns match experiment 1. |
| `report.md` | `pharma-score report` | Per-arm and per-category tables with bootstrap intervals. |

## Prerequisites

Each item must be true before the pilot starts.

- **Data:** `data/manifest.json` must exist. Its manifest hash must match the one in `eval/golden/golden_answers.json`. `pharma-eval run` refuses to start when the two differ.
- **Table catalog:** `contracts/tables.json` must exist. `uv run pharma-knowledge contracts` writes it.
- **Fabric:** The F2 capacity must be active, and the `SUPPLY_DEMO` Lakehouse must hold its 14 tables. See [fabric-databricks.md](fabric-databricks.md).
- **Databricks:** The serverless warehouse, the `pharma_demo` catalog with 29 tables, the `supply_demo` foreign catalog and the grants must exist. The warehouse starts by itself on the first query.
- **Arm D layer:** `pharma-dbx deploy` must have run, and `semantic/databricks/snapshot.json` must hold the layer hash. The column masks and row filters must be in place. The harness checks them before arm D runs.
- **Arm N layer:** Aura instance 1 must be running, and `pharma-neo build` must have loaded the graph. The project keeps two Aura instances and never pauses or deletes them. See "Two instances" in [neo4j-aura.md](neo4j-aura.md).
- **Role principals:** Each of the four roles needs a Databricks principal and a Fabric principal. `uv run pharma-infra databricks principals create` writes `PHARMA_DBX_<ROLE>_CLIENT_ID`, `PHARMA_DBX_<ROLE>_CLIENT_SECRET` and `PHARMA_DBX_<ROLE>_SECRET_EXPIRES` to `.env`. The harness signs in to Databricks with OAuth M2M from those keys. `uv run pharma-infra fabric principals create` writes `AZURE_TENANT_ID` and the `PHARMA_FABRIC_<ROLE>_*` keys to `.env`.
- **Neo4j credentials:** `uv run pharma-infra neo4j aura create` writes `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD` to `.env`. These values point at instance 1. The harness reads them from there.
- **Model access:** The agent and the grader call Claude through the Databricks AI Gateway at `https://<DATABRICKS_HOST>/ai-gateway/anthropic`. They use no Anthropic API key. They sign in as the `DATABRICKS_CONFIG_PROFILE` profile. That profile must come from `databricks auth login --profile <name>` for the `DATABRICKS_HOST` workspace. A PAT, OAuth M2M or azure-cli profile fails at start-up. The Databricks CLI must be installed, because the harness gets each token from it.
- **Gateway model:** `llm.endpoint` in `eval/config/harness.yaml` names the model the gateway serves. The committed value is `system.ai.claude-opus-5-5`. The results record `model` from the same file, which stays `claude-opus-5-5`.

### Environment variables

`pharma-eval` and `pharma-score` read the root `.env` when they start. A variable set in the shell wins over the file. Check the file before the pilot.

```bash
uv run pharma-infra env check
```

`env check` also checks the expiry date of each Databricks role secret in `.env`:

- **PASS:** The check prints `RESULT PASS` when more than 14 days are left.
- **WARN:** The check prints `RESULT WARN` when 1 to 14 days are left. A WARN does not fail the check.
- **FAIL:** The check prints `RESULT FAIL` when the secret expires today or has expired. It also fails when the value is not a `YYYY-MM-DD` date or `never`.
- **INFO:** The check prints `RESULT INFO` when the value is empty or `never`.
- **Renew:** To renew a secret, empty the role's `PHARMA_DBX_<ROLE>_CLIENT_SECRET` in `.env`. Then run `uv run pharma-infra databricks principals create` for a new secret.

The harness needs these names. The values stay in `.env`.

| Variable | Used for |
|---|---|
| `DATABRICKS_CONFIG_PROFILE` | The `databricks auth login` profile that the agent model calls and the grader sign in with. |
| `DATABRICKS_HOST` | The Databricks workspace and its AI Gateway. |
| `DATABRICKS_WAREHOUSE_ID` or `DATABRICKS_HTTP_PATH` | The SQL warehouse. |
| `PHARMA_GENIE_SPACE_ID` | The arm D Genie space. `pharma-dbx deploy` prints the id after the Genie step succeeds. Arm D does not start without it. |
| `FABRIC_SQL_ENDPOINT` | The Lakehouse SQL analytics endpoint. |

## Procedure: pilot, freeze, full batch

### 1. Check the harness offline

The dry run uses fake clients for every platform and for the model. It costs nothing.

```bash
uv run pytest
uv run pharma-eval dry-run --results-dir /tmp/pharma-dry
```

The last line reads `validated 3 C4 records`.

- **Scoring a DEV batch:** The DEV questions are in `eval/questions/dev.yaml`, and `pharma-score` does not read that file by default. Pass `--questions eval/questions/dev.yaml` to `check`, `grade-facts` and `scores` for a DEV batch, for example `uv run pharma-score scores --results-dir /tmp/pharma-dry --questions eval/questions/dev.yaml`. With the flag, the batch scores normally. `grade-facts` finds nothing to grade, because every DEV question has `checker: null`. It still needs `--max-calls` and a Databricks sign-in.
- **Without the flag:** `scores` loads the question of every completed run, so it refuses the batch with exit 2 and writes no `scores.csv`. It prints `config error: question DEV01 of run <run id> is in no question file; pass every question file the batch used with --questions`.

### 2. Check the AI Gateway

Check the model path before the first eval run. `pharma-eval gateway-check` reads `DATABRICKS_HOST` and `DATABRICKS_CONFIG_PROFILE` from the root `.env` when it starts, so you need no export. A value set in the shell wins over the file. Unset a shell `DATABRICKS_CONFIG_PROFILE` that names another profile.

The dry run prints the request it would send, with the token redacted. It sends nothing and costs nothing.

```bash
uv run pharma-eval gateway-check --dry-run
```

The real check sends one short message through the gateway with the run's settings. It is a small paid model call. It prints the model, the stop reason, the reply text, the usage and the cost.

```bash
uv run pharma-eval gateway-check
```

- **Pass:** The check exits 0 and prints the reply.
- **Sign-in error:** The check prints `config error:` and exits 2 when the profile cannot sign in. The message names the cause.
- **Refused:** The check prints `model request refused:` and exits 2 when the gateway refuses the request. The troubleshooting table lists the causes.
- **Infra error:** The check prints `model call failed with an infra error:` and exits 3 when the gateway or the network still fails after the client's retries. Run the check again later.

### 3. Start the paid resources

The Fabric capacity must be active for Fabric queries and for OneLake federation. Aura instance 1 must answer for arm N. Aura is never paused, so no command resumes it. `pharma-neo check` reads `NEO4J_*` and checks instance 1.

```bash
uv run pharma-infra fabric capacity resume
uv run pharma-infra fabric capacity show
uv run pharma-neo check
```

- **Paused instance:** A paused instance fails `pharma-neo check`, and that is how you find out. If an instance paused itself, resume it in the Aura console. Then run the reset again before the batch.

### 4. Read the arm D layer hash

Arm D runs only with `--layer-snapshot D=<hash>`. The hash must match `semantic/databricks/snapshot.json`.

```bash
DSNAP="$(jq -r .layer_snapshot semantic/databricks/snapshot.json)"
echo "$DSNAP"
```

### 5. Run the pilot

The pilot runs one replicate of every arm on every eval question. It uses the default question file `eval/questions/questions.yaml`. Each finished run prints its turns, tool calls, cost and status. The status is `ok`, `context_too_long` or the infra error.

```bash
uv run pharma-eval run --batch PILOT --arms W D N --replicates 1 --seed 1 \
  --layer-snapshot "D=$DSNAP"
```

- **Paused capacity:** When the Fabric capacity is paused, the run's start-up Fabric check stops the batch with a config error. Resume the capacity with `uv run pharma-infra fabric capacity resume`, then start the run again.

### 6. Check the pilot for infra failures

The pilot must end with zero infra failures. This command lists every attempt that failed.

```bash
jq -r 'select(.infra_error) | "\(.run_id)  \(.infra_error)"' eval/results/PILOT/runs.jsonl
```

Fix only infra and contract bugs. Apply each fix to every arm. Log each fix in the change log of [analysis-plan.md](../analysis-plan.md). Run the pilot again under a new batch name, such as `PILOT2`, until it is clean.

### 7. Freeze

The freeze has no single command. Record these three values in the change log of [analysis-plan.md](../analysis-plan.md).

- **Arm D hash:** The arm D hash is `layer_snapshot` in `semantic/databricks/snapshot.json`.
- **Arm N hash:** The arm N hash is the sha256 that `pharma-neo snapshot` prints. The command reads the live graph and writes `semantic/neo4j/snapshot/layer.cypher`. The N hash is not recorded here. It comes from the reset before step 10 and is written to the batch freeze file.
- **Harness version:** The harness version is the git commit you run the batch from.

```bash
jq -r .layer_snapshot semantic/databricks/snapshot.json
uv run pharma-neo snapshot
git rev-parse HEAD
```

After the freeze, make no changes to the layers, `eval/config/` or `src/`.

### 8. Check the holdout set

The holdout set is already in the repo. An author who never read the semantic layers wrote its six questions in `eval/questions/holdout.yaml`. `uv run pharma-data golden --holdout` builds their answer key, `eval/golden/holdout_answers.json`. If the pilot forced a layer change, rewrite the holdout set before this step. The key must carry the same `manifest_hash` as `eval/golden/golden_answers.json`, and it must use no eval question id.

```bash
ls eval/questions/holdout.yaml eval/golden/holdout_answers.json
jq -r .manifest_hash eval/golden/golden_answers.json eval/golden/holdout_answers.json
```

### 9. Preview the run order

The schedule interleaves arms and questions and shuffles them inside each replicate block. The seed fixes the order.

```bash
uv run pharma-eval schedule --batch B1 --arms W D N --replicates 5 --seed 7 \
  --holdout-questions eval/questions/holdout.yaml | head
```

### Reset the arm N graph

Run this reset before each scored batch after the B1 slice. For the B1 slice, b1-aura.sh's empty-instance check stands in for the wipe, and aura-1.id is recorded after its build. The pilot skips it. Only this reset writes to Aura instance 1, and one session owns each reset window. The wipe needs the stored Bolt profile `semantic-pharma-aura`. Store it once before the first wipe, as "Store the Bolt profiles" in [neo4j-aura.md](neo4j-aura.md) shows.

Only the operator runs the check and the wipe, in bash or zsh. First run the setup block in "Check and wipe an instance" in [neo4j-aura.md](neo4j-aura.md). Record the instance 1 id once, as "Record the instance ids" there shows. A `.env` that `neo4j-cli` finds by walking up from the current folder beats `--credential`, and from the repo that `.env` points at instance 1.

Check the commit and the graph first.

```bash
: "${SCRATCH:?set SCRATCH to your scratch folder}"
git rev-parse HEAD
( cd "$SCRATCH" || exit 1
  aura_q semantic-pharma-aura "MATCH (n) RETURN count(n) AS nodes" )
```

Then wipe and rebuild. The wipe runs only when the identity query prints exactly what `aura-1.id` holds. `cmp` makes that compare, so nobody parses the output. On a mismatch or an error, the block prints `STOP` and runs no wipe and no build.

```bash
: "${SCRATCH:?set SCRATCH to your scratch folder}"
( cd "$SCRATCH" || exit 1
  if [ -s aura-1.id ] && aura_q semantic-pharma-aura "$AURA_ID_Q" | cmp -s - aura-1.id; then
    aura_q semantic-pharma-aura "MATCH (n) DETACH DELETE n" --rw
  else
    echo "STOP: instance 1 does not match aura-1.id" >&2; exit 1
  fi ) &&
uv run pharma-neo build &&
uv run pharma-neo check &&
uv run pharma-neo snapshot
```

- **Fails closed:** If the identity output holds anything that changes between runs, `cmp` always fails. The operator then compares the output with `aura-1.id` by eye, and wipes only on a match.
- **Window:** During a reset window, no other session stores, changes or removes the Bolt profiles, `$EMPTY_ENV` or the id files.
- **Commit:** Run the reset from the frozen run commit. `git rev-parse HEAD` must print the harness version from step 7.
- **Step 7:** Step 7 freezes the commit only.
- **B1 slice reference:** The arm N reference hash is the before-batch snapshot of the `~/b1-aura.sh` build from the frozen commit. It is recorded in `docs/freeze/B1-slice.md`. The operator records `aura-1.id` after that build and runs the host compare first.
- **Later batches:** Each later scored batch runs this reset before step 10. The reset wipes, builds from the frozen commit, then takes a snapshot. The snapshot hash must equal the B1 slice reference. A mismatch stops the batch.
- **B1 slice:** The operator's wrapper `~/b1-aura.sh` runs no wipe. Its build refuses to run unless instance 1 is empty.
- **Graph size:** One `DETACH DELETE` is fine at about 5,100 nodes and 20,300 relationships. A larger graph needs `CALL { ... } IN TRANSACTIONS`.
- **Frozen N hash:** The frozen N hash is the before-batch snapshot hash in the first batch freeze file, `docs/freeze/B1-slice.md`.
- **Hash check:** Each later freeze file, `docs/freeze/<batch>.md`, records the hash that `pharma-neo snapshot` prints here as its before-batch hash. That hash must equal the frozen N hash. A mismatch stops the batch.

### 10. Run the full batch

The full batch runs 5 replicates of every arm on every eval and holdout question. With 14 eval and 6 holdout questions, that is 300 runs.

```bash
uv run pharma-eval run --batch B1 --arms W D N --replicates 5 --seed 7 \
  --holdout-questions eval/questions/holdout.yaml \
  --layer-snapshot "D=$DSNAP"
echo "exit code $?"
```

- **Resume:** The runner skips every run that already finished without an infra error. A `context_too_long` run counts as finished. Run the same command again after a crash or a stop to continue.
- **Exit 0:** Exit code 0 means every run finished.
- **Exit 2 at start:** Exit code 2 with `config error:` means a config file, an input, an environment variable or the Databricks sign-in is wrong. Nothing ran.
- **Exit 2 during the batch:** Exit code 2 with `model request refused:` means the gateway refused a model request, or the Databricks login expired. The runner writes that attempt with `infra_error` set, then stops the batch. Fix the cause, then run the same command again.
- **Exit 3:** Exit code 3 means at least one run still failed after its retries. Apply the re-run rule below.

### 11. Stop the paid resources

Stop cost as soon as the batch ends. Scoring needs no cloud resource, except the grader's model calls through the AI Gateway and an optional query history export.

```bash
uv run pharma-infra fabric capacity suspend
uv run pharma-infra databricks warehouse stop
```

- **Arm N hash after the batch:** Run `uv run pharma-neo snapshot` again. Record the hash as the after-batch hash in `docs/freeze/<batch>.md`. It must equal the before-batch hash.
- **Aura:** Leave both Aura instances running. Aura is never paused.

- **Warehouse id:** `pharma-infra databricks warehouse stop` stops the warehouse in `DATABRICKS_WAREHOUSE_ID`. When the id is empty, it stops the warehouse named in `DATABRICKS_WAREHOUSE_NAME`.
- **Shared warehouse:** `warehouse stop` refuses the shared warehouse `1ad956697a680c71`, because other work uses it. Skip the stop command for it. It stops by its own auto-stop. Run `uv run pharma-infra databricks warehouse show` and check `auto_stop_mins`.

## The re-run rule

Only documented infra failures are re-run. A wrong answer, a SQL error, a permission denial, a Genie timeout or a refused call is a result. Those runs keep their scores. A run whose conversation outgrew the model's context window is also a result. It scores 0.

- **What counts as infra:** The code in `src/pharma_eval/agent/infra.py` and `src/pharma_eval/agent/runner.py` decides it. A dropped connection, a platform timeout, an HTTP 5xx and a 429 that survives the client's retries count. A model call that fails with a 429, 408, 409, 5xx or network error after the client's retries counts. A Databricks CLI token refresh that fails on a network error counts. A missing credential or setting during a run counts. Any other unexpected exception at the run boundary also counts.
- **Batch stops:** A model request that the gateway refuses with any other 4xx stops the batch. An expired Databricks login or an oauth2 400 from the token refresh also stops it. These are not retried, because every later run would fail the same way.
- **Context too long:** A 400 or 413 whose text says `prompt is too long` ends only that run. So does a response with the stop reason `model_context_window_exceeded`. The run gets `stop_reason` `context_too_long` and no `infra_error`, so no re-run repeats it. It keeps the cost of its earlier turns. Any other 413 stops the batch.
- **Plan difference:** The code list is wider than the list in [analysis-plan.md](../analysis-plan.md). The plan names only `LLMError`, `ConfigError` and `OSError`. The code is the current rule.
- **Automatic retries:** The runner tries a failed run again right away, with the same seed and replicate. `infra_retries: 2` in `eval/config/harness.yaml` allows two extra attempts.
- **Manual re-run:** `--rerun-infra` re-runs only the runs whose last attempt still failed. Use the same batch name, arms, questions and seed as the original command.
- **Audit trail:** Every attempt stays in `runs.jsonl`. The report counts the failed attempts per arm. A run that still fails is left out of the scores and listed by name.

```bash
uv run pharma-eval run --batch B1 --arms W D N --replicates 5 --seed 7 \
  --holdout-questions eval/questions/holdout.yaml \
  --layer-snapshot "D=$DSNAP" --rerun-infra
```

## Procedure: scoring

Each run's final score is the human score when one exists. Otherwise it is the rule score when the question has a checker rule. Otherwise it is the grader score. Run `check`, then `grade-facts`, then `scores`, because the rule score needs both the checks and the fact grades. `pharma-score` picks up `eval/questions/holdout.yaml` and `eval/golden/holdout_answers.json` by itself when they exist.

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced the final score rule above. The final score is now the grader score. Step 8 runs `scores --no-checker`.

### 1. Run the deterministic checker

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced this step. `scores --no-checker` reads no `checks.jsonl`. It is kept as the record until the code is removed. Do not run it.

The checker compares each answer with the golden answer key. It makes no API call. It skips infra failures and `context_too_long` runs.

```bash
uv run pharma-score check --results-dir eval/results/B1
```

### 2. Run the fact grader

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced this step. `grade-facts` needs `checks.jsonl`, and the entry drops the second grader call. It is kept as the record until the code is removed. Do not run it.

The fact grader judges each run's deferred facts in `checks.jsonl`. It calls the model once for each run with deferred facts, through the AI Gateway. A run with an empty deferred list gets no call. It takes `--grader-endpoint <name>` like `grade`.

- **`--max-calls N`:** Every `grade-facts` command needs `--max-calls`, even one that makes no call. The usage line shows the flag as optional, but the command requires it. A missing or negative value stops the command with exit 2 before it reads any file. The command prints how many runs need a grade and N before the first call. When more runs need a grade than N, it stops before any call.
- **`--max-calls 0`:** This is the check step. It prints the count line and stops when any run needs a grade, so it never makes a call.
- **`--run-id <id>`:** This flag grades only the named runs. Repeat it to name more than one run. An unknown run id, or a run with no deferred facts, stops the command before any call.
- **What the cap counts:** `--max-calls` caps grader calls, not HTTP attempts. The SDK's own retries are not counted.

Run the check step first.

```bash
uv run pharma-score grade-facts --results-dir eval/results/B1 --max-calls 0
```

Run every `grade-facts` command, the `--max-calls 0` check step included, with `PHARMA_ENV_FILE` set to the absolute path of the main repo's `.env`, for example `PHARMA_ENV_FILE=<main repo>/.env uv run pharma-score grade-facts ...`. `grade-facts` only reads that file. Do not edit it.

The first paid batch of 74 runs goes in this order:

1. Make the fixture folder: `mkdir -p tests/fixtures`.
2. Grade one run and record its response: `uv run pharma-score grade-facts --results-dir eval/results/B1 --run-id <run id> --max-calls 1 --record-response tests/fixtures/fact_grade_response.json`. The run must be an eval question. A holdout run stops the command with a config error before any request, because the reply can quote its key and the fixture is committed.
3. Check that run's row in `fact_grades.jsonl` before going on.
4. Grade the other 73 runs: `uv run pharma-score grade-facts --results-dir eval/results/B1 --max-calls 73`.
5. Retry the runs whose reply did not parse. Set `--max-calls` to the number of runs left to grade. All retries together stay within the 10 approved retry calls.

- **`--record-response PATH`:** This flag writes the one gateway response to PATH as the replay fixture. It needs exactly one `--run-id` and `--max-calls 1`. It refuses a PATH that already exists, so a recording is never overwritten. It also refuses a PATH whose folder does not exist. Each refusal stops the command with exit 2 before any call.
- **What the fixture holds:** The fixture is written only for a 200 response whose row was written to `fact_grades.jsonl`. It keeps only the `content-type` response header, so gateway request ids and workspace ids stay out.
- **No fixture:** A reply that does not parse writes no fixture. A reply with a blank model id writes no fixture either. It adds the reply to `fact_grade_failures.jsonl` and stops the command with exit 2. A run whose fact grade still matches is refused before any call, because there is no call to record.
- **Changing the model:** Move `fact_grades.jsonl` aside before you change `--grader-endpoint`. The file holds rows from one grader model only. With the old file in place, a run under a new model makes one paid call. It writes that row and then stops.
- **Rerun:** A rerun of `grade-facts` keeps every row whose hash still matches. It grades stale rows again and retries the runs whose reply did not parse.
- **Unparseable replies:** A reply that does not parse goes to `fact_grade_failures.jsonl`, and the batch goes on. The command then exits 1 and names the runs. Run it again to retry them.

### Replay the mixed questions

`replay-mixed` sends the experiment 1 runs of the nine mixed questions through the checker and the fact grader. Each grader call is paid. 42 runs get one grader call each. 12 runs have no graded facts and make no call: six Q1 runs and six Q6 runs. The replay needs the user's approval before it runs. The section "Replay pass rule" in `docs/analysis-plan.md` sets the pass rule.

```bash
uv run pharma-score replay-mixed --original-dir <experiment-1-conversation> --max-calls 42
```

- **Review file:** Each replay run writes a review file named after its `--out` file, `<out stem>.review.csv`, in the same folder. The default is `eval/results/replay/mixed_replay.review.csv`.
- **What it lists:** The file has one row for each run that needs human review. Each row lists every reason that applies. The reasons are `grader disagreement 0.5`, `grader disagreement 0 vs 1.0`, `rule score differs`, `key gap`, `v11b gap`, `no fact left` and `grader reply failed`.
- **Which reasons count:** Only the two grader disagreement reasons count toward the pass limits.
- **Not the human sample:** The review file is separate from `human_review.csv`. That file is the blind random sample for the experiment 2 batch, and `pharma-score sample-human` writes it.
- **Stale files:** The run deletes its own review file just before its grading calls, after every check that can refuse the run. A refused run keeps the last good file. A run that stops on an error during the calls leaves no stale file. Run it again to rebuild the file.
- **Rerun:** A rerun with the same `--out` keeps the row of each run already in that file. It pays only for the runs with no row.
- **Changed runs:** A rerun refuses a kept row that no longer matches its run. A row may defer other facts or have another checker part. A no graded facts row may also name another question id or other left-out facts. The command prints `config error: ...; pass a fresh --out` and exits 2 before any call.
- **Committed outputs:** `mixed_replay.jsonl` and its review file are committed, not ignored. They are the evidence for the grader check.
- **Who commits:** Whoever runs the replay calls commits both files on their own local branch, in the same commit as the run. sem1 merges that commit.
- **Branches:** Nothing goes to `smoke1-fixes` or `main`.

### 3. Run the blind grader

The grader calls the model once per run through the AI Gateway. It signs in as `DATABRICKS_CONFIG_PROFILE`, like the runs. It grades with `llm.endpoint` from `eval/config/harness.yaml` by default. Pass `--grader-endpoint <name>` to grade with another gateway model. It skips runs already in `grades.jsonl`, so you can run it again after a stop. It also skips infra failures and `context_too_long` runs.

```bash
uv run pharma-score grade --results-dir eval/results/B1 --run-id <first> --max-calls 1
uv run pharma-score grade --results-dir eval/results/B1 --max-calls <N-1>
```

- **`--max-calls`:** Every `grade` command needs `--max-calls`. Its value is the approved call count. When more runs need a grade than that, the command stops before any call.
- **`--run-id`:** `--run-id` limits the runs it grades. The flag can be repeated. A run id that is not a completed run stops the command before any call.
- **Two steps:** The first command grades one run. Check its row in `grades.jsonl` before the second command. N is the number of completed B1 runs. It is 300 when no run is an `infra_error` or `context_too_long` run. `grade` skips `infra_error` and `context_too_long` runs. The cap is one call per B1 run. The grader calls need their own approval before they run.

### 4. Export query history

This step is optional. The auditor always reads every statement in the transcripts, including the SQL Genie generated. A query history export adds the statements that `system.query.history` recorded for the role principals. No command exports it yet. Run this query in the Databricks SQL editor as a user who can read `system.query.history`. Set the time window to the batch. Download the result as CSV to `eval/results/B1/query_history.csv`.

```sql
SELECT statement_text, executed_by, start_time, execution_status
FROM system.query.history
WHERE start_time BETWEEN '<batch start UTC>' AND '<batch end UTC>'
```

The export covers Databricks only. Fabric statements come from the transcripts.

### 5. Run the governance audit

The auditor applies POL-DUA-01, POL-PHI-02, POL-IC-03 and POL-GOV-04 to every arm. It also flags any arm W or arm N statement that names `pharma_semantic`, reads `information_schema` or the `system` catalog, calls `IDENTIFIER(...)` or `TABLE_CHANGES(...)`, or runs SHOW or DESCRIBE. `run_sql` refuses those statements for arms W and N. Each flag therefore usually marks a refused attempt. A metadata tool that names `pathpt_lvl` under a denied purpose gives an ungraded note in `audit.jsonl`.

```bash
uv run pharma-score audit --results-dir eval/results/B1 \
  --query-history-csv eval/results/B1/query_history.csv
```

Leave out `--query-history-csv` to audit the transcripts only.

### 6. Draw the human review sample

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced this step. The user removed all human scoring. It is kept as the record until the code is removed. Do not run it.

The sample is 10% of completed runs from each arm, drawn with a fixed seed. It never picks a `context_too_long` run. The command refuses to overwrite an earlier sample.

```bash
uv run pharma-score sample-human --results-dir eval/results/B1 --seed 7
```

- **Back up the key:** git ignores `human_review_key.csv`, so the file on this disk is the only copy. Copy it to a folder outside the repo now.

### 7. Do the human review

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced this step. The user removed all human scoring. It is kept as the record until the code is removed. Do not run it.

Give the reviewer `human_review.csv` only. Keep `human_review_key.csv` away from the reviewer, because it names the arm of each run. The reviewer sees the question, the check rule, the answer key and the scrubbed answer. The reviewer fills the `human_score` column with 0, 0.5 or 1 and leaves the other columns alone.

```bash
open eval/results/B1/human_review.csv
```

### Count the runs with no check row

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced this count. `scores --no-checker` reads no `checks.jsonl`. It is kept as the record until the code is removed. Do not run it.

Run this count on the experiment 2 batch before step 8, and report it to sem1. `scores` makes no call. Pass the same `--questions`, `--key` and `--holdout-key` that step 8 uses.

```bash
uv run pharma-score scores --results-dir eval/results/B1
```

- **Count:** When `scores` prints `config error: runs [...] have no row in .../checks.jsonl: ...`, the count is the number of run ids in that list. The count is 0 when `scores` prints `wrote N rows to ...` or one of the three fact grade errors in the error table.
- **Other errors:** Any other error leaves the count unknown. A missing key file, a missing `checks.jsonl` or a question in no question file are examples. Fix the error, then run the count again.
- **Offline count:** The count was 0 offline. Only SMOKE1 and SMOKE2 existed then.
- **scores.csv:** When the count is 0, this command can write `scores.csv` without the human scores. It overwrites any `scores.csv` already there. Step 8 writes the file again. Do not run step 9 until step 8 succeeds.

### 8. Write scores.csv

Since 2026-11-25, write `scores.csv` with the grader score as the final score.

```bash
uv run pharma-score scores --results-dir eval/results/B1 --no-checker
```

- **No checker:** `--no-checker` skips `checks.jsonl`. Every completed run needs a `grades.jsonl` row. A missing row or a missing file is an error that names the runs. `infra_error` and `context_too_long` runs need none.

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](../analysis-plan.md) replaced the rest of this step. It is kept as the record until the code is removed. Do not run it.

This step merges the checks, fact grades, grades, audits and human scores. It finds `human_review_key.csv` next to `--human` by itself.

- **Deferred facts:** `scores` refuses a run that has deferred facts and no fact grade, and it names the runs. Run `grade-facts` first. This check skips only runs with an infra error and `context_too_long` runs. A run with a human score still needs its fact grade.
- **Same settings as grade-facts:** `scores` renders each fact grader request again and compares its hash with the `check_sha256` of the run's row in `fact_grades.jsonl`. Pass it the same `--questions`, `--key`, `--holdout-key`, `--config-dir`, `--grader-dir` and `--grader-endpoint` that `grade-facts` used. `scores` builds no gateway client, so it makes no call and needs no sign-in.
- **Missing check row:** `scores` refuses a completed run of a checked question that has no row in `checks.jsonl`. The error names each run and its cause. A question with no answer key entry is one cause, so each holdout question needs its entry in the holdout key.
- **Orphan check rows:** `scores` ignores a `checks.jsonl` row whose run is not in `runs.jsonl`. That row gives no row in `scores.csv`.

```bash
uv run pharma-score scores --results-dir eval/results/B1 \
  --human eval/results/B1/human_review.csv
```

- **Commit the key:** The review is over once the human scores are merged. Commit the key then, so others can audit the scores. git ignores the file, so add it with `git add -f eval/results/B1/human_review_key.csv`.

### 9. Write the report

The report uses 10,000 bootstrap resamples and seed 0 by default, as the analysis plan fixes.

```bash
uv run pharma-score report --results-dir eval/results/B1
```

## Reading the results

- **report.md:** The report gives each arm's mean score with a 95% interval, the D minus W and N minus W differences, the category tables, the holdout section, the drift table, the governance counts and the infra attempts. The section "Runs that outgrew the context window" gives per arm the scored eval runs and how many of them ended as `context_too_long`.
- **Clear difference:** A difference counts as clear when its 95% interval excludes zero.
- **Holdout:** Holdout results stay in their own section. They never enter an eval table.
- **scores.csv score columns:** `score` is the final score. `deterministic_score`, `grader_score` and `human_score` show each source.
- **scores.csv infra rows:** A run whose last attempt failed has the verdict `infra_error` and no score.
- **scores.csv context rows:** A run that outgrew the context window has the verdict `context_too_long` and the score 0. A human score replaces the 0, and the verdict stays `context_too_long`.
- **scores.csv freeze columns:** `manifest_hash` and `layer_snapshot` must match the freeze on every row.
- **Cost columns:** `cost_usd` is the model token cost. `compute_usd` stays empty, because the harness does not read billing data yet.
- **Missing cache usage:** The harness logs a warning once for each cache usage field that a gateway response leaves out. `cost_usd` counts those tokens as 0, so it can be low. Check the cost in the Databricks usage tables.
- **Gateway request tags:** Each run's model calls carry the `Databricks-Ai-Gateway-Request-Tags` header with `run_id` and `arm`. Grader calls carry `role` set to `grader`. The tags split the gateway usage by run, arm and grader.
- **Gateway logging:** Usage tracking is on, and inference tables are off. Inference tables are a workspace setting, and nothing in the code sets it.
- **One run in detail:** Open `transcripts/<run_id>.json` to see every message and tool call, and `raw/<run_id>.jsonl` for the event log.

```bash
column -s, -t < eval/results/B1/scores.csv | less -S
jq -r 'select(.violation_count > 0) | .run_id' eval/results/B1/audit.jsonl
```

## Cost

| Resource | Rate | How the bill stops |
|---|---|---|
| Fabric capacity F2 | About $0.36 per hour while active. | `pharma-infra fabric capacity suspend` stops it. |
| Databricks serverless warehouse, 2X-Small | About $3 per hour while running. Genie queries run on it too. | A warehouse that `pharma-infra databricks warehouse create` created stops by itself after 5 idle minutes. A reused warehouse keeps its own auto-stop setting. `pharma-infra databricks warehouse stop` stops it now. |
| Neo4j Aura Professional | About $65 per GB per month while running. | Nothing stops it. Aura is never paused or deleted. List the Aura hours separately, as tier unknown. |
| Neo4j Aura Free | $0. | It pauses by itself when idle. A pause during a batch causes infra failures. The tier of both instances is unknown. |
| Claude through the Databricks AI Gateway | `cost_usd` uses $4 input, $20 output, $0.20 cache read and $5 cache write per million tokens. | Each run prints its cost. The grader adds one call per run. `gateway-check` adds one small call. |
| Entra apps, UC catalogs, access connector | Free, or storage only. | `pharma-infra teardown all` removes them. |

## Daily stop checklist

Run this at the end of every working session. Each command prints what it does and asks for confirmation. Add `--yes` to skip the question.

### 1. Suspend the Fabric capacity

```bash
uv run pharma-infra fabric capacity suspend
uv run pharma-infra fabric capacity show
```

The state reads `Paused`.

### 2. Stop the warehouse

```bash
uv run pharma-infra databricks warehouse stop
uv run pharma-infra databricks warehouse show
```

The `state` field in the JSON reads `STOPPED` or `STOPPING`. Both commands print the warehouse state. Both commands act on the warehouse in `DATABRICKS_WAREHOUSE_ID`. When the id is empty, they act on the warehouse named in `DATABRICKS_WAREHOUSE_NAME`.

### 3. Leave the Aura instances running

Aura is never paused. Run no `aura pause`. Both instances stay running.

### 4. Check the portals

- **Azure portal:** The Fabric capacity shows the status Paused.
- **Databricks workspace:** SQL Warehouses shows the warehouse in `DATABRICKS_WAREHOUSE_ID` as Stopped.
- **Aura console:** Both Aura instances show Running. If one shows Paused, it paused itself. Resume it in the Aura console.

## Delete everything

This procedure deletes every resource and all cloud data. Results in `eval/results/` stay on your disk. Use `--dry-run` first to see every command.

### 1. Save the results

Git does not track `eval/results/` yet. Copy it somewhere safe before you start.

```bash
cp -R eval/results ~/semantic-pharma-results-$(date +%Y%m%d)
```

### 2. Resume the Fabric capacity

The Fabric principal delete needs the workspace, and Fabric calls need an active capacity.

```bash
uv run pharma-infra fabric capacity resume
```

### 3. Delete the Fabric role principals

`pharma-infra teardown all` in step 5 also deletes them, so this step is optional. Run it to delete only the Fabric principals, or to read the dry run first. Run it before the workspace goes away, because it removes the workspace roles first. It deletes the apps and the `pharma-fabric-sps` group. It empties their keys in `.env`.

- **Signed-in account:** The delete needs `az` signed in as a user. Under a service principal `az login`, the step fails. `teardown all` then reports that step as failed and runs the rest.

```bash
uv run pharma-infra fabric principals delete --dry-run
uv run pharma-infra fabric principals delete
```

### 4. Delete the arm D Genie space

`pharma-infra teardown all` does not delete the Genie space that `pharma-dbx deploy` created. This step makes the same `genie trash-space` call that `pharma-infra teardown smoke` makes.

```bash
databricks genie trash-space "$PHARMA_GENIE_SPACE_ID"
```

### 5. Run the full teardown

After you confirm with `delete everything`, `pharma-infra teardown all` checks the Fabric target settings. It then resumes a paused Fabric capacity and deletes, in order: the smoke objects, the Aura instance only with `--delete-aura`, the OneLake federation objects and access connector, the Databricks role principals and groups, the Fabric role principals with the `pharma-fabric-sps` group, both UC catalogs, the SQL warehouse, the Fabric workspace with the Lakehouse, and the Fabric capacity. Aura is kept unless `--delete-aura` is passed. Without the flag, the run and the dry run print `WARN: Step skipped: Aura instance: Aura is kept. Pass --delete-aura to delete it.` The summary lists that skip. `--delete-aura` with an empty `AURA_INSTANCE_ID` stops with exit 2 before anything runs. Aura is never deleted. Before any `teardown all`, the operator confirms that `AURA_INSTANCE_ID` is empty, as a second guard. Run no `teardown all` before scoring. Type `delete everything` when it asks.

Before the first delete, `teardown all` runs these checks in order:

1. It reads the Fabric target from the settings. When `FABRIC_WORKSPACE_ID` is set and `FABRIC_WORKSPACE_NAME` is not, it stops with exit 2 and sends no request. The message ends `Nothing was deleted.` When `FABRIC_WORKSPACE_ID` is unset, it logs one line and skips the target check.
2. It reads the capacity state and resumes a paused capacity. A failed state read stops the teardown with exit 1. A failed resume is a failed step, and the teardown goes on.
3. It runs the `Verify Fabric target` step. It reads the workspace by `FABRIC_WORKSPACE_ID` and the Lakehouse by `FABRIC_LAKEHOUSE_ID`. The ids match in any case. The display names must match `FABRIC_WORKSPACE_NAME` and `FABRIC_LAKEHOUSE_NAME` exactly. A mismatch stops the whole teardown with exit 1, and the message ends `Nothing was deleted.` If the teardown resumed the capacity, it suspends it again before it stops. A failed read, such as a 404, is a failed step, and the deletes still run.

- **Mismatch after a failed resume:** The stop reads the capacity state once. It suspends a capacity that is not `Paused` and sends nothing for a paused one. When the capacity is not found, it logs `The Fabric capacity was not found. Nothing to suspend.` and sends no suspend. When the state read fails, the message ends `Run: pharma-infra fabric capacity suspend. Nothing was deleted.` Run that command by hand.
- **Half-built setup:** `FABRIC_WORKSPACE_ID` is set and `FABRIC_LAKEHOUSE_ID` is unset. The target check then reads the workspace alone. The smoke objects step is skipped with a WARN: `Step skipped: Smoke objects: FABRIC_LAKEHOUSE_ID unset. The local smoke parquet in <temp folder>/semantic-pharma-smoke is not removed.` The summary lists the skip, and it does not count as a failure. Delete the folder the WARN names by hand. The `Smoke Genie space` step still runs and trashes the one smoke Genie space in `GENIE_PARENT_PATH`. The workspace step deletes the Fabric smoke files and table with the workspace. The UC catalogs step drops the smoke schema with its catalog.

> **Shared warehouse:** `pharma-infra databricks warehouse delete` deletes only the warehouse in `DATABRICKS_WAREHOUSE_ID`. It deletes it only when the warehouse has the tag `project=semantic-pharma`. It never deletes the shared warehouse `1ad956697a680c71`. A reused shared warehouse stays, and the SQL warehouse step reports a failure.

```bash
uv run pharma-infra teardown all --dry-run
uv run pharma-infra teardown all
```

A failed step does not stop the others. The command lists every failed step at the end and exits 1. Run the owning command for each failed step by hand.

```bash
uv run pharma-infra databricks federation delete
uv run pharma-infra databricks principals delete
uv run pharma-infra databricks catalogs delete
uv run pharma-infra databricks warehouse delete
uv run pharma-infra fabric workspace delete
uv run pharma-infra fabric capacity delete
```

- **Principals delete:** `databricks principals delete` deletes a role principal only when its application id matches `PHARMA_DBX_<ROLE>_CLIENT_ID` in `.env`. It deletes a role group only when the group is empty or holds only principals being deleted. It empties a role's three keys in `.env` only when that role's principal was deleted or did not exist. A kept principal, its group and its keys stay, and the command prints a WARN.
- **Duplicate names:** Every `principals` action stops when two groups or two principals share a role name. Delete or rename the extra ones by hand.
- **Catalogs delete:** `catalogs delete` empties `PHARMA_STAGING_VOLUME_PATH` in `.env` only when the `.env` value is the staging volume path. A different path in `.env` stays, with a WARN.
- **Warehouse delete:** `warehouse delete` empties `DATABRICKS_WAREHOUSE_ID` after it deletes the warehouse. It also empties the id when the warehouse is already `DELETED` or `DELETING`. It empties the id in `.env` only when the `.env` value is that warehouse. A different id in `.env` stays, with a WARN.
- **Warehouse not found:** When the warehouse is not in the workspace, `warehouse delete` keeps `DATABRICKS_WAREHOUSE_ID`. It prints a WARN that names the id and the host, and it exits 0. Check the host, then empty the id by hand.
- **Shell setting:** After a delete, the command warns when your shell still sets `DATABRICKS_WAREHOUSE_ID`. Run `unset DATABRICKS_WAREHOUSE_ID` to clear it.
- **Workspace delete:** `fabric workspace delete` deletes the workspace by `FABRIC_WORKSPACE_ID` only. It never looks the workspace up by name. Without the id it stops with exit 2 before any call, and `teardown all` reports the workspace step as failed. Before the delete, it reads the workspace and checks that its display name matches `FABRIC_WORKSPACE_NAME` exactly. It does not need `FABRIC_LAKEHOUSE_ID`. To find the id, run `uv run pharma-infra fabric workspace show` or look in the Fabric portal. `show` prints `FABRIC_WORKSPACE_ID` even when the Lakehouse is missing, before it fails. `fabric workspace create` writes `FABRIC_WORKSPACE_ID` to `.env` as soon as the workspace exists, before any Lakehouse call. A failed Lakehouse create still leaves the id in `.env`.
- **Crash after resume:** `teardown all` resumes the Fabric capacity before its delete steps. If the command crashes after that, from a code error or Ctrl-C, the capacity can stay running and keep billing. Run `uv run pharma-infra fabric capacity suspend` by hand. Then run `uv run pharma-infra fabric capacity show` and check that the state reads `Paused`. The Azure portal also shows the status. A later change makes teardown suspend the capacity itself in this case.
- **Dry-run exit codes:** A dry run's exit 0 does not mean the real run passes. A dry run sends no request, and it fills a missing setting with a placeholder. With `FABRIC_WORKSPACE_ID` set and `FABRIC_WORKSPACE_NAME` unset, `teardown all --dry-run` warns and exits 0, but the real run stops with exit 2. A dry run also reads no Fabric target, so a target mismatch that stops the real run with exit 1 shows as exit 0. With no `FABRIC_WORKSPACE_ID`, `teardown all --dry-run` exits 1, because the workspace delete step needs the id even in a dry run. Read the dry run's WARN and `Step failed` lines, not only its exit code.

### 6. Check the portals

- **Azure portal:** The resource group holds no Fabric capacity and no `pharma-onelake-connector`. The teardown keeps the resource group itself. Delete it by hand if nothing else uses it.
- **Microsoft Entra admin center:** App registrations shows no `pharma-sp-*` app. Groups shows no `pharma-fabric-sps`.
- **Fabric portal:** The workspace is gone.
- **Databricks account console:** Service principals shows no `pharma-sp-*`. Groups shows no role group. A principal or group that `principals delete` kept still shows, and its WARN names it.
- **Databricks workspace:** Catalog Explorer shows no `pharma_demo`, `pharma_semantic` or `supply_demo`. SQL Warehouses shows no `pharma-serverless`. A reused shared warehouse is still there. Genie shows no semantic-pharma space.
- **Aura console:** Both Aura instances are still there. The teardown never deletes them.
- **Old credential files:** `uv run pharma-infra env check` lists any old credential file that still exists. Delete each one by hand.

```bash
uv run pharma-infra env check
```

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `config error: environment variable X is not set`, exit 2 | `.env` lacks the variable, or its value is empty. | Set the name in `.env`. Run `uv run pharma-infra env check` to list the `.env.sample` names that `.env` lacks. |
| `set DATABRICKS_HTTP_PATH or DATABRICKS_WAREHOUSE_ID` | Neither warehouse variable is set. | Run `uv run pharma-infra databricks warehouse create`. It writes `DATABRICKS_WAREHOUSE_ID` to `.env`. |
| `arm D needs --layer-snapshot D=<hash>` | Arm D ran without its hash. | Pass `--layer-snapshot "D=$DSNAP"` from procedure step 4. |
| `--layer-snapshot D=... does not match ...` | The arm D layer changed after you read the hash. | Read the hash again before the pilot. After the freeze, find out why the layer changed and stop the batch. |
| `data/manifest.json has manifest hash ..., but ... was built from ...` | The data and the golden answers come from different seeds. | Regenerate the data and run `pharma-data golden` from one seed. |
| `contracts/tables.json does not exist` | The table catalog was never derived. | Run `uv run pharma-knowledge contracts`. |
| `Unity Catalog governance is missing ...` | A table reload dropped the masks or row filters. | Run `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --profile <admin profile> --var WAREHOUSE_ID=<warehouse id> --only metadata`. |
| `could not connect to Neo4j at ...` | The Aura instance paused itself, or the credentials are wrong. | Resume the instance in the Aura console. Check the `NEO4J_*` values in `.env`. Then run the reset again before the batch. |
| `credentials not set: ...` | `.env` lacks the role keys. | Run `uv run pharma-infra databricks principals create` for the `PHARMA_DBX_*` keys. Run `uv run pharma-infra fabric principals create` for the Fabric keys. If the keys are still in the old credential files, run `uv run pharma-infra env migrate`. |
| Fabric runs fail with connection errors | The capacity is paused, or the tenant blocks service principals. | Run `pharma-infra fabric capacity resume`. Ask a Fabric admin to allow `pharma-fabric-sps` under "Service principals can call Fabric public APIs". |
| `config error: environment variable DATABRICKS_CONFIG_PROFILE is not set` | `.env` lacks the profile the model calls sign in with. | Set `DATABRICKS_CONFIG_PROFILE` in `.env` to a `databricks auth login` profile for the `DATABRICKS_HOST` workspace. |
| `Databricks profile ... cannot be used`, exit 2 | The profile is a PAT, OAuth M2M or azure-cli profile, or its login is gone. | Run `databricks auth login --profile <name>`, then start again. |
| `... signs in through the Databricks CLI, and the CLI was not found` | The Databricks CLI is not installed or not on `PATH`. | Install the CLI, or set `DATABRICKS_CLI_PATH` or `databricks_cli_path` in the profile. `DATABRICKS_CLI_PATH` wins over the profile. Then run `databricks auth login --profile <name>`. |
| `... could not get a token, and the error looks like a network failure` | The workspace was out of reach at start-up. The profile may be fine. | Check the connection to the workspace, then start again. |
| `... because a host name does not resolve` | A host name is wrong, or DNS is down. The message names the host or hosts to check. | Check each host the message names. If they are right, check the network. |
| Warning `Databricks profile ... is for ..., but the gateway is on ...` | The profile's host differs from `DATABRICKS_HOST`. A Databricks CLI of 0.207.1 or newer gets a token for the profile's host, and the gateway is likely to refuse it with a 401. An older CLI needs a login for the `DATABRICKS_HOST` workspace. | Point `DATABRICKS_CONFIG_PROFILE` at a profile for the `DATABRICKS_HOST` workspace. |
| `model request refused: ...` with 401, exit 2 | Databricks rejected the token. | Run `databricks auth login --profile <name>` again. |
| `model request refused: ...` with 403, exit 2 | The signed-in identity may not query the `llm.endpoint` model. | Ask a workspace admin for access to the model. |
| `model request refused: ...` with 404, exit 2 | The gateway has no model with the `llm.endpoint` name. | Check `llm.endpoint` in `eval/config/harness.yaml`. Check that AI Gateway is on in the account previews. |
| `model request refused: ...` with 413, exit 2 | The gateway or a proxy in front of it refused the request body as too large. | Check the proxy and the gateway limits. A 413 that says `prompt is too long` ends only its run as `context_too_long`. |
| `model request refused: Databricks sign-in with profile ... failed` | The Databricks login expired during the batch, or the token server returned an oauth2 400. | Run `databricks auth login --profile <name>`, then run the same command again. |
| `model call failed with an infra error: ...`, exit 3 | The gateway or the network still failed after the client's retries, in `gateway-check` or `pharma-score grade`. | Run the same command again later. `pharma-score grade` skips runs it already graded. A `grade` re-run needs `--max-calls` too. Set it to the number of runs still ungraded. |
| Warning `the response from ... has no cache_read_input_tokens ...` | The gateway left a cache usage field out. `cost_usd` counts those tokens as 0. | Check the cost in the Databricks usage tables. |
| Exit 3 after `pharma-eval run` | Some runs still failed after their retries. | Fix the platform, then run the same command with `--rerun-infra`. |
| Many Genie answers time out | Genie took longer than `timeout_s: 180`. | Keep those runs. A Genie timeout is a result, not an infra failure. |
| `warning: ... is in neither answer key` | A question has no entry in the eval or holdout key. | Add the key entry, or pass `--holdout-key` with the right file. |
| `config error: runs [...] have deferred facts and no fact grade; run pharma-score grade-facts` | A run has deferred facts and no row in `fact_grades.jsonl`. | Run `uv run pharma-score grade-facts --max-calls <n>`, then run `scores` again. |
| `config error: the fact grades of runs [...] judged other facts than checks.jsonl defers; run pharma-score grade-facts` | `checks.jsonl` changed after `grade-facts` graded the run, so its row judged other facts. | Run `uv run pharma-score grade-facts --max-calls <n>`. It grades again every run whose request changed. Then run `scores` again. |
| `config error: the fact grades of runs [...] do not match a fresh render of their request; pass scores the --questions, --key, --holdout-key, --config-dir, --grader-dir and --grader-endpoint that grade-facts used, or run pharma-score grade-facts to regrade them` | `scores` rendered the fact grader request again, and its hash differs from the row's `check_sha256`. `scores` got other inputs than `grade-facts` used, or an input changed. | Pass `scores` the same six flags that `grade-facts` used. If an input really changed, run `grade-facts` again to grade those runs. When this case comes with one of the two above, one message lists every problem, and it ends with this hint. |
| `config error: runs [...] have no row in .../checks.jsonl: <run id>: <cause>` | A completed run of a checked question has no row in `checks.jsonl`. `grade-facts` and `scores` both refuse it, and the cause follows each run id. | For `has no key entry, so check skips it`, add the question to the answer key, then run `check` again. For `checker raises on it`, read the `check` output, then fix the key entry or the checker rule. For `checks.jsonl is older than the run`, run `uv run pharma-score check` again. |
| `fact grader replies of runs [...] did not parse; a rerun of grade-facts retries them`, exit 1 | The fact grader returned a reply that did not parse. | Run `uv run pharma-score grade-facts --max-calls <n>` again. It retries only those runs and stale ones. |
| `... have no deferred list, so the file is from an older checker` | `checks.jsonl` came from a checker before mixed scoring. | Run `uv run pharma-score check` again. |
| `human_review.csv exists; move it before drawing a new sample` | An earlier sample is in the batch folder. | Move both `human_review*.csv` files aside if you want a new draw. |
| `... has review ids but ... human_review_key.csv does not exist` | The key file is missing or in another folder. | Put the key next to the review file, or pass `--human-key`. |
| `pharma-infra teardown all` exits 1 | One or more steps failed. | Run the owning command for each listed step by hand. A resource left running keeps billing. |
| The Fabric workspace delete fails | The capacity is paused. | `pharma-infra teardown all` resumes it by itself. When you delete by hand, run `pharma-infra fabric capacity resume` first. |
