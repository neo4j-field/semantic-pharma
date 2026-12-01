# Local development runbook

This runbook covers the work you can do on your laptop with no cloud account and no cost. You generate the data set and the golden answers. You compile the shared knowledge into the Databricks layer and the Neo4j layer. You print the cloud steps as dry runs, run a fake eval and run the checks.

![Pipeline](../images/pipeline.svg)

For the design, read `../architecture.md` and `../pipeline.md`. For the two layers, read `../knowledge-layers.md`. For scoring, read `../evaluation.md`.

## What you get

- **Data set:** The generator writes 29 Databricks tables and 14 Fabric tables as parquet under `data/`. It also writes the reference sets and `data/manifest.json`.
- **Golden answers:** DuckDB computes the answer key into `eval/golden/`.
- **Contracts:** `pharma-knowledge` checks the shared knowledge against the manifest and writes `contracts/tables.json`.
- **Databricks layer:** `pharma-dbx compile` writes the SQL, metric views, Genie space and deploy plan under `semantic/databricks/`.
- **Neo4j layer:** `pharma-neo render` writes the Cypher files under `semantic/neo4j/`. `pharma-neo build --dry-run` prints the node and relationship counts of the graph.
- **Cloud previews:** `pharma-dbx deploy --dry-run` and `pharma-infra ... --dry-run` print every cloud step and call nothing.
- **Fake eval:** `pharma-eval dry-run` runs arms W, D and N on one dev question with fake clients and a fake model.
- **Checks:** The tests, ruff and mypy all run offline.

## Key facts

- **Cost:** Every command in this runbook runs on your machine. No command here calls Azure, Databricks, Fabric, Neo4j Aura or a model.
- **Working folder:** Run every command from the repo root. The default paths are relative to the repo root.
- **Determinism:** The generator uses seed 42 by default. The same seed always writes the same bytes and the same manifest hash.
- **Git:** The `data/` folder is in `.gitignore`. The golden answers, the contracts and both compiled layers are committed.
- **Cloud work:** The real loads, deploys and eval runs live in other runbooks. See `fabric-databricks.md`, `neo4j-aura.md` and `eval-and-teardown.md`.

## Prerequisites

- **uv:** You need `uv` on your `PATH`. Every command in this runbook runs through `uv run`.
- **Python:** The project needs Python 3.13. `pyproject.toml` sets `requires-python = ">=3.13,<3.14"`, and `.python-version` pins `3.13`. `uv` downloads Python 3.13 when your machine lacks it.
- **Git:** You need a clone of the repo on the `build` branch or a branch made from it.
- **direnv:** direnv is optional for local work. The repo `.envrc` sets `DYLD_LIBRARY_PATH` to the Homebrew `openssl@3` library on macOS. Only commands that open the Fabric SQL endpoint need that variable, and none of them run in this runbook. `.envrc` is in `.gitignore`. Keep secrets out of it and out of the repo.
- **Docker:** Docker is optional. A small set of Neo4j tests starts a local Neo4j container. Those tests skip when Docker is missing.

## Steps

### 1. Install the environment

`uv sync` creates `.venv/` and installs the project, its dependencies and the `dev` group. The `dev` group holds pytest, ruff, mypy and `types-pyyaml`.

```bash
uv sync
```

Check that the console scripts work:

```bash
uv run pharma-data -h
```

### 2. Allow direnv

Skip this step when you do not use direnv. direnv loads `.envrc` each time you enter the repo folder.

```bash
direnv allow
```

### 3. Generate the data set

`pharma-data generate` writes the parquet files, the reference sets and the manifest. The defaults are `--seed 42` and `--out data`. The run takes a few seconds.

```bash
uv run pharma-data generate
```

The command prints the output folder and the `manifest_hash`. Keep the default seed. A different seed changes the manifest hash, and the eval refuses to run when the golden answers come from another manifest.

### 4. Compute the golden answers

`pharma-data golden` reads `data/` and writes the answer key with DuckDB. The defaults are `--data data` and `--out eval/golden`.

```bash
uv run pharma-data golden
```

The command writes `eval/golden/golden_answers.json` and `eval/golden/check_rule_changes.md`. With seed 42 the files match the committed ones, so `git status` stays clean.

### 5. Validate the shared knowledge

`pharma-knowledge validate` checks every name in `semantic/shared/knowledge/` against the manifest. It prints the errors, the warnings and a count. It exits 0 when there are no errors.

```bash
uv run pharma-knowledge validate --manifest data/manifest.json
```

Add `--quiet` to hide the warnings.

### 6. Import the reference sets

`pharma-knowledge import-reference` checks the reference sets in `data/knowledge/` against the manifest. It then copies them to `semantic/shared/knowledge/reference/` with an `index.json`. `pharma-neo build` needs these files.

```bash
uv run pharma-knowledge import-reference
```

The `reference/` folder is committed. Run the import again only after the data changes. A clean `git status` afterwards shows that your data matches the committed sets.

### 7. Write the table contract

`pharma-knowledge contracts` validates the knowledge first. It then writes `contracts/tables.json` with one entry per table. The default output folder is `contracts`.

```bash
uv run pharma-knowledge contracts --manifest data/manifest.json
```

### 8. Compile the Databricks layer

`pharma-dbx compile` turns the shared knowledge and the manifest into the arm D artifacts. `--data data` makes it read the reference rows from `data/knowledge/`. Always pass `--out data/semantic/databricks`. That folder is gitignored, and the live deploy reads its plan.

```bash
uv run pharma-dbx compile --manifest data/manifest.json --data data --out data/semantic/databricks
```

The command prints the output folder and the layer snapshot hash.

- **Committed tree:** The committed `semantic/databricks/` is compiled from the test fixtures on purpose. A test checks it against them, so a compile from `data/` into that folder breaks the test.
- **Expected differences:** The two compiles differ only in the manifest hash, the reference rows and the prior decision. Both give the same layer snapshot hash.

Print the snapshot hash of a compiled folder:

```bash
uv run pharma-dbx snapshot --dir data/semantic/databricks
```

### 9. Preview the Databricks deploy

`pharma-dbx deploy --dry-run` prints every SQL statement and API call in the plan. It makes no calls. The step count goes to stderr.

```bash
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run > /tmp/deploy-plan.sql
```

Print one phase only. The phases are `build`, `metadata` and `knowledge`.

```bash
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run --only metadata
```

Print the ABAC variant of the governance steps. The default is `direct`. The ABAC section first creates the governed tag `pharma_governance`, which its policies match.

```bash
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run --governance abac
```

For the live deploy, see `setup-databricks.md` and `fabric-databricks.md`.

### 10. Render the Neo4j Cypher

`pharma-neo render` writes `schema.cypher` and `load.cypher` to `semantic/neo4j/`. It never connects to Neo4j. The other Cypher files in that folder are written by hand.

```bash
uv run pharma-neo render
```

### 11. Preview the Neo4j build

`pharma-neo build --dry-run` builds the load plan from `data/`, the manifest and the shared knowledge. It prints the expected count for each node label and relationship type. It never connects to Neo4j.

```bash
uv run pharma-neo build --dry-run
```

The real `build`, `check`, `snapshot` and `serve` commands need a Neo4j database. See `neo4j-aura.md`.

### 12. Preview the cloud resources

Every `pharma-infra` command takes `--dry-run` after the command name. A dry run prints each `az`, `fab` or SQL command and runs none of them. Lookups return placeholders. A dry run writes no smoke log.

```bash
uv run pharma-infra fabric capacity show --dry-run
uv run pharma-infra fabric workspace show --dry-run
uv run pharma-infra fabric smoke-load --dry-run
uv run pharma-infra fabric load --dry-run
uv run pharma-infra fabric principals show --dry-run
uv run pharma-infra databricks smoke-federation --dry-run
```

`pharma-infra` reads the root `.env` when that file exists. The printed commands then show your real names and ids. Point `PHARMA_ENV_FILE` at `.env.sample` to see placeholders instead. A `PHARMA_ENV_FILE` that names a missing file stops the command with an error.

```bash
PHARMA_ENV_FILE=.env.sample uv run pharma-infra fabric capacity show --dry-run
```

For the real commands, see `fabric-commands.md`.

### 13. Run the fake eval

`pharma-eval dry-run` runs every arm on dev question `DEV01` from `eval/questions/dev.yaml`. It uses fake SQL backends, a fake Genie client and a fake model. It then validates the run records. `--results-dir` is required.

```bash
uv run pharma-eval dry-run --results-dir /tmp/dry
```

The command writes `runs.jsonl`, `raw/` and `transcripts/` under the results folder. The cost on each line comes from fake token counts. No API call happens.

For real runs and scoring, see `eval-and-teardown.md` and `../evaluation.md`.

### 14. Run the tests and linters

Run the tests without the Docker tests. The suite takes about 30 seconds.

```bash
uv run pytest -m "not docker"
```

Run the Docker tests when Docker is running. They start a local Neo4j container and remove it afterwards. They touch no cloud resource.

```bash
uv run pytest -m docker
```

Run the lint and format checks.

```bash
uv run ruff check .
uv run ruff format --check .
```

Run the type checker. `pyproject.toml` lists the packages, so mypy needs no arguments.

```bash
uv run mypy
```

## Where outputs land

| Command | Output | In git |
| --- | --- | --- |
| `pharma-data generate` | `data/databricks/`, `data/fabric/dbo/`, `data/knowledge/`, `data/manifest.json` | No |
| `pharma-data golden` | `eval/golden/golden_answers.json`, `eval/golden/check_rule_changes.md` | Yes |
| `pharma-knowledge import-reference` | `semantic/shared/knowledge/reference/` | Yes |
| `pharma-knowledge contracts` | `contracts/tables.json` | Yes |
| `pharma-dbx compile --out data/semantic/databricks` | `data/semantic/databricks/` | No |
| `pharma-neo render` | `semantic/neo4j/schema.cypher`, `semantic/neo4j/load.cypher` | Yes |
| `pharma-eval dry-run` | The `--results-dir` folder | No |
| `pharma-dbx deploy --dry-run`, `pharma-neo build --dry-run`, `pharma-infra ... --dry-run` | The terminal only | No |

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `pharma-neo: imported reference sets missing: ...` | `pharma-neo build` reads the reference sets from `semantic/shared/knowledge/reference/`. The folder is missing or was deleted. | Run `uv run pharma-knowledge import-reference`, or restore it with `git checkout`. |
| `pharma-dbx compile` stops with `ReferenceImportError: ... no imported rows` | Without `--data`, compile reads the imported reference files. Those files are missing. | Add `--data data`, or run `uv run pharma-knowledge import-reference` first. |
| `pharma-knowledge` or `pharma-dbx` reports that `data/manifest.json` is missing | The data set has not been generated yet. `data/` is not in git. | Run `uv run pharma-data generate`. |
| `git status` shows changes in `eval/golden/` after `pharma-data golden` | The data set came from a seed other than 42. | Run `uv run pharma-data generate` with the default seed, then `uv run pharma-data golden`. |
| `git status` shows changes in `semantic/databricks/` after a compile | The compile wrote real-data output into the fixture tree. | Run `git checkout semantic/databricks`, then compile again with `--out data/semantic/databricks`. |
| A `pharma-infra` dry run prints real resource names | The command read the root `.env`. | Set `PHARMA_ENV_FILE=.env.sample` for the dry run. |
| The Docker tests skip with "Docker is not available" | The tests need a running Docker daemon. | Start Docker, or run `uv run pytest -m "not docker"`. |
| `uv sync` cannot find Python 3.13 | The project accepts only Python 3.13. | Run `uv python install 3.13`, then `uv sync`. |
| "OpenSSL library could not be loaded" on macOS | The ODBC driver in `mssql-python` loads only OpenSSL 1.0, 1.1 or 3. Homebrew's `openssl` alias points to OpenSSL 4. | Allow the repo `.envrc` with direnv, or export `DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib"`. See `fabric-commands.md`. |

## TLS on macOS

Two TLS fixes keep the live steps working on a Mac. Certificate checks stay on in both.

### Aura certificate

- **Error:** A connection to Aura fails with `self-signed certificate in certificate chain`.
- **Cause:** Python's default CA file, `/private/etc/ssl/cert.pem`, lacks SSL.com TLS RSA Root CA 2022. That root signs Aura's certificate. The `certifi` bundle has it.
- **Fix:** `connect()` in `src/pharma_semantic/neo4j/graph.py` trusts the certifi bundle for every `+s` URI. No setting is needed.
- **Rule:** Never use `neo4j+ssc://`, and never turn off certificate checks.

### Fabric SQL and OpenSSL 4

- **Error:** Opening Fabric SQL fails with `OpenSSL library could not be loaded, make sure OpenSSL 1.0, 1.1, or 3.0 is installed`.
- **Cause:** The ODBC driver bundled in `mssql-python` opens only the unversioned `libssl.dylib` and `libcrypto.dylib` in `/opt/homebrew/opt/openssl/lib`. Homebrew now points that folder to openssl@4, and the driver rejects OpenSSL 4.
- **Quick fix:** Set `DYLD_LIBRARY_PATH` to `$(brew --prefix openssl@3)/lib`, as the repo `.envrc` does. macOS strips `DYLD_*` variables when a command runs through a protected binary such as `/bin/zsh`, so this fix does not reach every command.
- **Lasting fix:** In `/opt/homebrew/Cellar/openssl@4/<version>/lib`, point `libssl.dylib` and `libcrypto.dylib` to the openssl@3 files in `/opt/homebrew/opt/openssl@3/lib`. Installed programs load the versioned `.4` files, so they are not affected.
- **Undo:** In that folder, run `ln -sfn libssl.4.dylib libssl.dylib` and `ln -sfn libcrypto.4.dylib libcrypto.dylib`.
- **Upgrade risk:** A `brew upgrade`, `brew reinstall` or `brew link --overwrite` of openssl@4 restores the old links. Fabric SQL then fails again.
- **Check:** `src/pharma_infra/core/openssl.py` runs before each live Fabric step. It refuses unless `libssl.dylib` loads as OpenSSL 3. A quick manual check is `readlink /opt/homebrew/Cellar/openssl@4/*/lib/libssl.dylib`, which must name openssl@3.
