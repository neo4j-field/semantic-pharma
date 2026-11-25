# Pipeline

The pipeline turns one random seed into a scored comparison of three agent arms. Each stage writes files that the next stage reads. A gate sits between stages, and the next stage starts only after its gate passes. Every command runs from the repo root with `uv run`.

![Pipeline](images/pipeline.svg)

- **Arm W:** Arm W gives the agent only the warehouse and its base tools.
- **Arm D:** Arm D adds the Databricks semantic layer, Genie and the `supply_demo` foreign catalog over OneLake.
- **Arm N:** Arm N adds the Neo4j Aura knowledge graph.
- **Manifest hash:** The manifest hash names one exact dataset. Every load log, golden answer file and run record carries it, so a mismatch shows that two outputs came from different data.
- **Gates:** The plan names five gates. G1 opens when the contracts freeze. G2 opens when P0 is done and the smoke tests pass. G3 opens when the data is verified and the knowledge is valid. G4 opens when both layers build and the dry run passes. G5 opens at the freeze, once the holdout set exists.

The system design is in [architecture.md](architecture.md). The two semantic layers are in [knowledge-layers.md](knowledge-layers.md). The scoring method is in [evaluation.md](evaluation.md).

| Stage | Main command | Writes to |
| --- | --- | --- |
| Generate | `pharma-data generate` | `data/`, `eval/golden/` |
| Load and verify | `pharma-load` | Databricks `pharma_demo`, Fabric `SUPPLY_DEMO.dbo`, `data/load-logs/` |
| Compile knowledge | `pharma-knowledge` | `contracts/tables.json`, `semantic/shared/knowledge/reference/` |
| Build layers | `pharma-dbx deploy`, `pharma-neo build` | Databricks UC and Genie, Neo4j Aura |
| Evaluate | `pharma-eval run` | `eval/results/<batch>/` |
| Score | `pharma-score` | `eval/results/<batch>/scores.csv`, `report.md` |
| Write-up | by hand | `docs/results.md` |

## 1. Generate

```bash
uv run pharma-data generate --seed 42 --out data
uv run pharma-data golden --data data --out eval/golden
uv run pytest tests/pharma_data
```

- **Inputs:** The generator needs only the seed. It draws every table from one seeded numpy generator in a fixed order, so seed 42 always gives the same data.
- **Tables:** The generator writes 43 parquet tables. 29 tables land in `data/databricks/<schema>/<table>.parquet` for the UC catalog `pharma_demo`. 14 tables land in `data/fabric/dbo/<TABLE>.parquet` for Fabric `SUPPLY_DEMO.dbo`.
- **Knowledge files:** The generator writes 6 knowledge files to `data/knowledge/<name>.json`. They are supply_contracts, dc_service_regions, list_prices, lead_times, approved_substitutes and prior_decisions.
- **Manifest:** The generator writes `data/manifest.json`. It records the seed, the as-of date, every table's platform, namespace, path, row count, columns, comment and content hash, and every knowledge file's hash.
- **Hashes:** A table hash covers each column's name, type and values. It ignores the parquet bytes. A knowledge file hash covers the file bytes. The manifest hash is the sha256 of all these hashes, sorted and joined.
- **Current data:** The current manifest has seed 42, as-of date 2026-09-30 and manifest hash `f9650b5a…98f1`.
- **Golden answers:** The golden step runs each eval question as DuckDB SQL over the parquet. It writes `eval/golden/golden_answers.json` with the manifest hash and one answer, check rule and SQL per question. It also writes `eval/golden/check_rule_changes.md`, which lists each original expected value next to the new one.
- **Key location:** The golden answers live in `eval/golden/`. They never go into `data/`.
- **Gate:** The `tests/pharma_data` suite must pass. It checks the 43 tables, seed 42 determinism, every planted trap, every anchor outcome and the golden answers for Q1 to Q14. The infra smoke tests must also pass before the first load. Together these open gate G2.

Local setup is in [runbooks/local-dev.md](runbooks/local-dev.md).

## 2. Load and verify

```bash
uv run pharma-load databricks
uv run pharma-load fabric
uv run pharma-load verify --platform all
```

- **Verify settings:** `verify --platform all` needs `FABRIC_SQL_ENDPOINT` and `DATABRICKS_WAREHOUSE_ID`. It reads them from the root `.env`, and a value set in the shell wins.

- **Inputs:** The loaders read `data/manifest.json` and the parquet files it lists. They also need the cloud resources that the `pharma-infra` commands create.
- **Settings:** The Databricks load needs `DATABRICKS_WAREHOUSE_ID` and `PHARMA_STAGING_VOLUME_PATH`. The Fabric load needs `FABRIC_WORKSPACE_ID` and `FABRIC_LAKEHOUSE_ID`.
- **Databricks load:** The loader stages each parquet file into the UC volume with the Files API. It then creates each schema, creates or replaces each table with the manifest types and comments, and inserts the staged rows. A second run gives the same result.
- **Reload warning:** A reload replaces every table, which drops the comments, tags, constraints, masks and row filters that arm D added. Run `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --profile <admin profile> --var WAREHOUSE_ID=<warehouse id> --only metadata` after every reload. The harness refuses to start arm D until the masks and row filters are back.
- **Fabric load:** The default `--method api` uploads each file to `Files/staging/` with the OneLake DFS API. It loads each table with the Lakehouse Load Table API and then refreshes the SQL endpoint metadata. A sync failure on any table stops the load.
- **Fabric fallback:** The `--method fab` option uses the `fab` CLI. Schema-enabled Lakehouses reject it, so the API method is the default.
- **Fabric comments:** The Lakehouse cannot store comments. The loader logs one warning for each table with a manifest comment.
- **Verify:** Verify computes the expected values with DuckDB over the parquet. It then checks every table on each platform. Verify checks the data only.
- **Checks:** `exists` finds the table. `types` compares every column type with the manifest. `row_count` compares the row count. `fingerprint` compares the null count, distinct count, min and max of every column. String columns also count leading zeros and dashes. `extra_tables` fails when a schema holds a table the manifest does not list.
- **Foreign catalog:** Verify checks the `supply_demo` foreign catalog through Databricks. A OneLake foreign catalog has no `information_schema`, so verify reads it with `SHOW TABLES` and `DESCRIBE TABLE`. The `matches_lakehouse` check then compares each foreign fingerprint with the Lakehouse fingerprint.
- **Governed skips:** Verify runs as an admin who sees governed values. A table with a row filter skips `row_count` and `fingerprint`. A masked column drops out of its table's fingerprint. Verify reports these as skipped. Today that covers the `ic_goal` row filter and the `pathpt_lvl.pat_key` mask.
- **Waits:** The Lakehouse endpoint and the foreign catalog can lag a fresh load by minutes. Verify retries their checks every 15 seconds for up to 600 seconds. `--poll-seconds` and `--wait-seconds` change these values.
- **Outputs:** Each command writes a JSON log with the manifest hash to `data/load-logs/`. Verify exits 0 when every check passes, 1 when a check fails and 2 on a config error.
- **Gate:** `pharma-load verify --platform all` must exit 0. The last live run, `verify-20261124T052916Z.json`, had 337 checks, 0 failures and 3 governed skips. A clean verify plus a clean `pharma-knowledge validate` opens gate G3.

Cloud setup is in [runbooks/fabric-databricks.md](runbooks/fabric-databricks.md).

## 3. Compile knowledge

```bash
uv run pharma-knowledge validate --manifest data/manifest.json
uv run pharma-knowledge contracts --manifest data/manifest.json
uv run pharma-knowledge import-reference --data data
```

- **Inputs:** The shared knowledge source lives in `semantic/shared/knowledge/`. It holds the domain model, policies, business rules, join paths, table status and reference set specs as YAML. The commands also read the manifest and `data/knowledge/`.
- **Validate:** `validate` checks every table and column name in the knowledge source against the manifest. Any error blocks the freeze.
- **Contracts:** `contracts` validates first and then writes `contracts/tables.json`. The file holds the frozen table comments from `warehouse_metadata.yaml`. Column comments are null to match the original warehouse. The file also holds a governance block that the base tools never return.
- **Reference sets:** `import-reference` checks each knowledge file's hash against the manifest and its rows against `reference_sets.yaml`. It writes `semantic/shared/knowledge/reference/<name>.json` and `index.json`. `pharma-neo build` reads these files.
- **Gate:** `validate` must report no errors. `contracts/tables.json` must exist, because `pharma-eval run` refuses to start without it. The reference sets must be imported before the Neo4j build.

## 4. Build layers

Arm D builds on Databricks.

```bash
uv run pharma-dbx compile --manifest data/manifest.json --data data \
  --out data/semantic/databricks
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json \
  --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>
uv run pharma-dbx snapshot --dir data/semantic/databricks
```

- **Genie space id:** Leave `GENIE_SPACE_ID` unset on the first run. Deploy updates the one space with the same title and parent path, or creates a space, and prints its id. Pass `--var GENIE_SPACE_ID=<id>` on later runs.

> **Known today (2026-11-24):** The Pages API is gated at the account level, so the full deploy stops at the first Pages step. Run `--only build`, `--only metadata`, then `--section domains` and `--section genie`. The `metadata` phase already runs the tag policies. [fabric-databricks.md](runbooks/fabric-databricks.md) step 15 lists the commands.

- **Compile:** `compile` reads the manifest, the data, the knowledge source and the dev questions. It writes to `data/semantic/databricks/`, which is gitignored. The committed `semantic/databricks/` is compiled from the test fixtures, and a test checks it, so never compile real data into it.
- **Compiled SQL:** The `sql/` folder holds numbered files from `00` to `80`. They create schemas, UC comments, constraints, certification, governance, reference loads, functions, metric views and domain tags.
- **Other compiled files:** The compile also writes 11 metric view YAML files, the Genie space files, the Domains and Pages files, `uc_metadata.json`, `deploy_plan.json`, `compile_report.md` and `snapshot.json`.
- **Genie limits:** The compile report checks the Genie space against its limits. The current space uses 40 of 50 data sources, 14 of 100 instructions, 100 of 200 snippets and 7,949 of 25,000 text characters.
- **Deploy phases:** `deploy` runs three phases in order. `build` creates schemas, reference tables, functions and metric views. `metadata` applies comments, constraints, certification, governance, tag policies and domain tags. The tag policies run before the domain tags. `knowledge` creates Domains, Pages and the Genie space.
- **Deploy rules:** Deploy is idempotent and never deletes. It stops at the first failed step. `--only` runs one phase. `--governance direct|abac` picks the governance SQL, and `direct` is the default.
- **Snapshot:** `snapshot` prints the arm D layer hash. Pass it to `pharma-eval run` as `--layer-snapshot D=<hash>`.

Arm N builds on Neo4j Aura.

```bash
uv run pharma-neo build --dry-run
uv run pharma-neo build
uv run pharma-neo check
uv run pharma-neo snapshot
```

- **Settings:** The Neo4j build needs `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD`. It also reads `NEO4J_DATABASE` when that is set.
- **Build:** `build` loads the graph from the data, the manifest, the knowledge source and the imported reference sets. It fails at once when the reference sets are missing.
- **Cypher files:** `pharma-neo render` writes `semantic/neo4j/schema.cypher` and `load.cypher`. The build runs the same statements.
- **Check:** `check` compares the graph's node and relationship counts with the plan and the sources.
- **Snapshot:** `snapshot` writes `semantic/neo4j/snapshot/layer.cypher` and prints its sha256. Pass it as `--layer-snapshot N=<hash>`.
- **Tool server:** `pharma-neo serve` exposes the arm N tools as JSON lines on stdio.

Both layers then face one dry run.

```bash
uv run pharma-eval dry-run --results-dir eval/results/dry-run
```

- **Dry run:** The dry run sends every arm through the harness on DEV01 with fake platforms and a fake model. It writes run records in the C4 format.
- **Gate:** Deploy must finish with no failed step. `pharma-neo check` must pass. The dry run must write valid records for every arm. Together these open gate G4.

Layer details are in [knowledge-layers.md](knowledge-layers.md). Aura setup is in [runbooks/neo4j-aura.md](runbooks/neo4j-aura.md).

## 5. Evaluate

```bash
uv run pharma-eval schedule --batch PILOT --replicates 1
uv run pharma-eval run --batch PILOT --replicates 1 \
  --layer-snapshot D=<hash> --layer-snapshot N=<hash>
uv run pharma-eval run --batch B1 \
  --holdout-questions eval/questions/holdout.yaml \
  --layer-snapshot D=<hash> --layer-snapshot N=<hash>
uv run pharma-eval run --batch B1 --rerun-infra \
  --holdout-questions eval/questions/holdout.yaml \
  --layer-snapshot D=<hash> --layer-snapshot N=<hash>
```

- **Inputs:** The harness reads `eval/questions/questions.yaml`, the config in `eval/config/`, the manifest, the golden answers and `contracts/tables.json`.
- **Gateway check:** Run `uv run pharma-eval gateway-check` once before the pilot. It sends one short message through the Databricks AI Gateway as `DATABRICKS_CONFIG_PROFILE`. `--dry-run` prints the request and sends nothing.
- **Preflight:** The harness checks four things before it connects. The manifest hash must equal the golden answers' hash. The arm D snapshot must equal `semantic/databricks/snapshot.json`. `contracts/tables.json` must exist. Every arm D mask and row filter must still be in place.
- **Order:** The harness shuffles arms and questions inside each replicate block with a fixed seed. The default is 5 replicates and seed 0.
- **Outputs:** Each batch writes to `eval/results/<batch>/`. `runs.jsonl` gets one record per attempt. `transcripts/<run_id>.json` holds the readable transcript, and `raw/<run_id>.jsonl` holds the raw events.
- **Re-runs:** `--rerun-infra` re-runs only the runs whose last attempt failed for an infra reason. A retry adds a new record, and the scorer keeps the last one.
- **Exit codes:** The harness exits 2 on a config error or a refused model request, and 3 when infra failures remain.
- **Pilot gate:** The pilot runs one replicate per arm per eval question. It must finish with zero infra failures. Pilot scores are never reported.
- **Freeze gate:** After the pilot, freeze both layer snapshots and the harness version. The holdout set already exists, and the layers take no changes based on it. If the pilot forces a layer change, rewrite the holdout set before the full batch. The freeze opens gate G5.
- **Batch gate:** The full batch must hold a record for every run, and every infra failure must be re-run or counted.

The harness and its rules are in [evaluation.md](evaluation.md). Batch steps are in [runbooks/eval-and-teardown.md](runbooks/eval-and-teardown.md).

## 6. Score

```bash
uv run pharma-score grade --results-dir eval/results/B1 --run-id <first> --max-calls 1
uv run pharma-score grade --results-dir eval/results/B1 --max-calls <N-1>
uv run pharma-score audit --results-dir eval/results/B1
uv run pharma-score scores --results-dir eval/results/B1 --no-checker
uv run pharma-score report --results-dir eval/results/B1
```

**Superseded on 2026-11-25:** The change log entry "2026-11-25, one grader" in [analysis-plan.md](analysis-plan.md) replaced the `check`, `sample-human` and `scores --human` steps with `scores --no-checker`. They are kept as the record until the code is removed. Do not run them.

```bash
uv run pharma-score check --results-dir eval/results/B1
uv run pharma-score sample-human --results-dir eval/results/B1 --seed <seed>
uv run pharma-score scores --results-dir eval/results/B1 \
  --human eval/results/B1/human_review.csv
```

- **Check:** `check` runs the deterministic checker and writes `checks.jsonl`. This step is superseded.
- **Grade:** `grade` runs the blind LLM grader and writes `grades.jsonl`. This step calls the model API. `--max-calls` is the approved call count. `grade` stops before any call when more runs need a grade than that. The first command grades one run. Check its row before the second command. N is the number of completed B1 runs. It is 300 when no run is an `infra_error` or `context_too_long` run. `grade` skips `infra_error` and `context_too_long` runs. The cap is one call per B1 run. The grader calls need their own approval before they run.
- **Audit:** `audit` runs the governance auditor and writes `audit.jsonl`. `--query-history-csv` adds platform query history.
- **Human sample:** `sample-human` draws 10% of completed runs from each arm. It writes the blind `human_review.csv` and the private `human_review_key.csv`. It refuses to overwrite an earlier sample. This step is superseded.
- **Scores:** `scores` merges runs, checks, grades, audits and human scores into `scores.csv`. With `--no-checker`, it skips the checks, and the grader score is the final score.
- **Report:** `report` writes `report.md` with per-arm and per-category tables and bootstrap intervals. The defaults are 10,000 resamples and seed 0.
- **Replays:** `replay-checker` and `replay-grader` run the experiment 1 transcripts through the new checker and grader.
- **Gate:** `scores.csv` must hold every expected row. Every row's manifest hash and layer snapshot must match the freeze.

## 7. Write-up

- **Output:** The write-up goes in `docs/results.md`.
- **Content:** The write-up reports correctness, violations, cost and latency per arm and per category with confidence intervals. It compares arm W with the original agent A and arm N with the original agent B. It reports the holdout set on its own. It lists the known asymmetries, the preview features and the Genie compile report.
- **Gate:** A reviewer who built neither layer must be able to trace every number to `scores.csv`.

After the batch, suspend the Fabric capacity and stop the warehouse. Teardown is in [runbooks/eval-and-teardown.md](runbooks/eval-and-teardown.md).

## Phase status

The plan in [semantic-plan.md](semantic-plan.md) still marks every phase Pending. The table below shows the state of the code at commit `88bc074` instead.

- **Built:** The code exists, its tests pass, and the tree holds evidence that the phase's validation step ran.
- **Partly built:** Some code or output exists, but a piece of the phase or its validation evidence is missing.
- **Not started:** The tree holds no code or output for the phase.
- **Evidence:** The judgment comes from reading the code and committed outputs, the load logs in `data/load-logs/`, the smoke logs in `infra/smoke/logs/`, and a full `uv run pytest` run with 964 passing tests. No cloud resource was queried for this table.

| Phase | Name | Status | Evidence |
| --- | --- | --- | --- |
| P0 | Data generator | Built | The generator, its tests, `data/manifest.json` and `eval/golden/golden_answers.json` exist. |
| P1 | Infra and smoke tests | Partly built | Databricks and Fabric smoke tests have smoke logs. `pharma-infra neo4j aura` and `pharma-infra databricks smoke-genie` have no smoke log. |
| P2 | Load and verify | Built | Load logs show 29 Databricks tables and 14 Fabric tables. The last verify passed 337 checks. |
| P3 | Shared knowledge and contracts | Partly built | The knowledge source, `contracts/tables.json` and the imported reference sets exist. |
| P4a | Databricks semantic layer | Built | The layer is deployed live from a real-data compile, except the Pages. The Genie space exists. The verify log shows the row filter and mask live on Databricks. |
| P4b | Neo4j knowledge layer | Partly built | The builder and Cypher files exist. No build, check or snapshot output exists. |
| P5 | Agent and eval harness | Built | The harness, scorer, auditor, report and dry run exist with tests. No batch has run. |
| P6 | Pilot and freeze | Not started | `eval/results/` does not exist. The holdout set was added after `88bc074`, in `e891a83` on 2026-11-24. |
| P7 | Full runs | Not started | No batch results exist. |
| P8 | Write-up | Not started | `docs/results.md` does not exist. |
