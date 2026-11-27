# Neo4j Aura runbook

This runbook sets up the graph for arm N. You create one Aura instance, load the knowledge layer into it, check the counts and take a snapshot. The project keeps two instances, and it never pauses or deletes them. See "Two instances" below.

The graph comes from two inputs. The first input is the shared knowledge in `semantic/shared/knowledge/`. The second input is the generated data in `data/`, read through `data/manifest.json`.

![Knowledge compile](../images/knowledge-compile.svg)

## Key facts

- **Instance command:** `uv run pharma-infra neo4j aura` creates, shows, pauses, resumes, smoke-tests and deletes the Aura instance through `neo4j-cli`. The runbooks never pause or delete Aura.
- **Graph command:** `uv run pharma-neo` renders the Cypher files, builds the graph, checks it, snapshots it and serves the tools.
- **Tier:** Open 6 in `docs/semantic-plan.md` at tag `b1-start-2026-11-26` picks Aura Free for development and the smallest Aura Professional instance for the pilot and the full runs.
- **Graph size:** The plan expects about 5,100 nodes and 20,300 relationships. This size fits Aura Free.
- **Build source:** `pharma-neo build` reads the local parquet files under `data/`. It does not query Databricks or Fabric.
- **Table metadata:** The Table and Column nodes come from `data/manifest.json`. A live reader over the warehouse `information_schema` is planned but not built.
- **Tool data path:** The five arm N tools read only the graph. Each tool result has `meta.platform` set to `null` and an empty `meta.sql`.
- **Warehouse access:** Arm N reaches the warehouses only through the base tools `list_tables`, `describe_table` and `run_sql`, which every arm gets. The harness replaces each table comment in arm N's `list_tables` and `describe_table` with the graph's description.
- **Safe reruns:** Every load statement uses `MERGE` on a key. Running `build` twice gives the same graph.
- **Pruning:** Each build deletes the nodes of every managed label that the new plan no longer holds. Nodes with other labels stay.

## Prerequisites

- **Repo setup:** The Python environment must exist. Run `uv sync` from the repo root. See `local-dev.md`.
- **neo4j-cli:** The `neo4j-cli` binary must be on your `PATH`. `pharma-infra neo4j aura` stops with an error when it is missing.
- **Aura API client:** You need an Aura API client ID and secret from the Aura console. `neo4j-cli` stores them as an `aura-client` credential.
- **Aura IDs:** You need your Aura organization ID and project ID. Both go into the root `.env`.
- **Generated data:** `data/manifest.json` and the parquet files under `data/` must exist. `uv run pharma-data generate` writes them.
- **Knowledge compile:** The imported reference sets must exist under `semantic/shared/knowledge/reference/`. `uv run pharma-knowledge import-reference` writes them. `pharma-neo build` stops with an error when they are missing.
- **Warehouse load:** The graph build does not need the Databricks and Fabric load. The eval run needs it, because arm N's `run_sql` queries both platforms. See `fabric-databricks.md`.

## Settings

Every command reads the root `.env` when it starts. A variable set in the shell wins over the file. Copy `.env.sample` to `.env` if the file does not exist yet.

- **`AURA_ORGANIZATION_ID`:** This variable names your Aura organization. `create` requires it. The other actions pass it when it is set. Otherwise `neo4j-cli` uses its `aura workspace use` default.
- **`AURA_PROJECT_ID`:** This variable names your Aura project. `create` requires it. The other actions pass it when it is set. Otherwise `neo4j-cli` uses its `aura workspace use` default.
- **`AURA_TIER`:** This variable picks `free` or `professional`. The default is `free`.
- **`AURA_INSTANCE_NAME`:** This variable names the instance. The default is `semantic-pharma`.
- **`AURA_CLOUD_PROVIDER`:** This variable picks the cloud for Professional. The default is `azure`.
- **`AURA_REGION`:** This variable picks the region for Professional, for example `eastus`. Professional requires it.
- **`AURA_MEMORY`:** This variable sets the Professional memory size. The default is `1GB`.
- **`AURA_CLIENT_CREDENTIAL`:** This variable names a stored `aura-client` credential. Leave it empty to use the default credential.
- **`AURA_DBMS_CREDENTIAL`:** This variable names the stored Bolt profile that `smoke` uses. The default is `semantic-pharma-aura`.
- **`AURA_INSTANCE_ID`:** This variable holds the instance ID. `create` writes it to `.env`, and `show`, `pause`, `resume` and `delete` need it. This project keeps it empty, so `teardown all` cannot delete Aura. With it empty, those four commands stop with an error.
- **`NEO4J_URI` and `NEO4J_USERNAME`:** These variables hold the connection URL and user of instance 1. `create` writes both to `.env`.
- **`NEO4J_PASSWORD`:** This secret holds the database password. `create` writes it to `.env` and never prints it.
- **`NEO4J_DATABASE`:** This optional variable picks the database. The default is `neo4j`.
- **`TWO_NEO4J_URI`, `TWO_NEO4J_USERNAME`, `TWO_NEO4J_PASSWORD` and `TWO_NEO4J_DATABASE`:** They hold the instance 2 login. Only the dev selector, PHARMA_NEO4J_INSTANCE=dev, reads them.
- **`SSL_CERT_FILE`:** Python's default CA file lacks the SSL.com 2022 root, so scored runs set `SSL_CERT_FILE` to the certifi bundle in the venv. Never use `neo4j+ssc`, and never turn off certificate checks. [aura-certificate.md](../aura-certificate.md) explains the fix.

## Create and load the graph

Run every command from the repo root.

1. Store the Aura API client in `neo4j-cli`. Use the credentials file that the Aura console exports. The first credential you add becomes the default.

   ```bash
   neo4j-cli credential aura-client add --name semantic-pharma --env ~/Downloads/aura-client-creds.txt --rw
   ```

2. Fill the Aura settings in `.env`. Set `AURA_ORGANIZATION_ID` and `AURA_PROJECT_ID`. Set `AURA_TIER=professional` and `AURA_REGION` for a pilot or full run.

   ```bash
   grep -n '^AURA_\|^NEO4J_' .env | cut -d= -f1
   ```

3. Preview the create. The dry run prints each `neo4j-cli` command and calls nothing.

   ```bash
   uv run pharma-infra neo4j aura create --dry-run
   ```

4. Create the instance. When `.env` already holds `NEO4J_*` values, for example for local Docker, the command names them and asks before it replaces them. It then shows the cost and asks you to type `yes`. It waits until the instance runs. It writes `AURA_INSTANCE_ID`, `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD` to `.env` with mode 600. It never prints the password. It also stores a `neo4j-cli` Bolt profile named by `AURA_DBMS_CREDENTIAL`.

   ```bash
   uv run pharma-infra neo4j aura create
   ```

   - **Saved output:** When the create output cannot be parsed or lacks a field, the command saves the output to a `.aura-create-<UTC time>.json` file next to `.env`. It does the same when `neo4j-cli` fails after it prints output. The file has mode 600, and git ignores it. The command then stops with an error that names the file.
   - **Recover the login:** Copy `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD` from that file into `.env`. Run `uv run pharma-infra neo4j aura create` again to save the instance id. Then delete the file.

5. Check the instance. `show` prints the status and the connection URL.

   ```bash
   uv run pharma-infra neo4j aura show
   ```

6. Check the connection. Only the operator runs this step. Store the Bolt profiles first, then run the identity check in "Check and wipe an instance" for each profile. `aura smoke` checks only the profile that `AURA_DBMS_CREDENTIAL` names. The identity check stays the per-profile check.

7. Generate the data if `data/manifest.json` is missing. The default seed is 42 and the default output folder is `data/`.

   ```bash
   uv run pharma-data generate
   ```

8. Validate the shared knowledge against the manifest. The command must report `0 errors`. Warnings are allowed.

   ```bash
   uv run pharma-knowledge validate --manifest data/manifest.json
   ```

9. Import the reference sets. The command checks each file hash in the manifest. It then writes one JSON file per set and an `index.json` to `semantic/shared/knowledge/reference/`.

   ```bash
   uv run pharma-knowledge import-reference
   ```

10. Preview the build. The dry run prints the expected count per label and relationship. It also lists skipped dangling links. It does not connect.

    ```bash
    uv run pharma-neo build --dry-run
    ```

11. Build the graph. `pharma-neo` reads the connection settings from `.env`. The build applies `semantic/neo4j/schema.cypher` first. The schema step drops the old constraint names before it creates the current ones. A swap of constraint names or a change of an id needs a rebuild from an empty database. The build then runs the node and relationship statements from `semantic/neo4j/load.cypher` in batches of 1,000 rows. Last, it prunes nodes the plan no longer holds. It prints the number of statements it ran.

    ```bash
    uv run pharma-neo build
    ```

12. Run the graph checks. The checks compare every label and relationship count with the plan. They also compare the supply and reference nodes with the row counts of their source tables. The command prints `N of N count checks pass` and exits 0 when all pass.

    ```bash
    uv run pharma-neo check
    ```

13. Call one tool through the stdio server. The server reads one JSON request per line and prints one JSON result per line. A result with `"error": null` means the tool works.

    ```bash
    echo '{"tool": "get_reference", "input": {"set_name": "channels"}}' | uv run pharma-neo serve
    ```

14. Write the C4 snapshot. The command writes `semantic/neo4j/snapshot/layer.cypher` and prints its SHA-256. The same graph always gives the same hash. Record the hash with the run.

    ```bash
    uv run pharma-neo snapshot
    ```

## What lands where

- **Aura instance:** The instance holds the graph in the database `neo4j`, or in `NEO4J_DATABASE` when you set it.
- **`.env`:** This file holds the Aura IDs, `AURA_INSTANCE_ID`, `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD`. Its mode is 600. `pharma-neo` and the eval harness read it to connect arm N.
- **`neo4j-cli` config:** The config holds the `aura-client` credential and two Bolt profiles. `semantic-pharma-aura` is instance 1, and `semantic-pharma-aura-dev` is instance 2.
- **`semantic/shared/knowledge/reference/`:** This folder holds the imported reference sets and `index.json`. The index records the manifest hash the rows came from.
- **`semantic/neo4j/snapshot/layer.cypher`:** This file holds the layer snapshot.
- **`infra/smoke/logs/`:** This folder holds one log per smoke test.

## Rebuild

A rebuild is the same build command. The `MERGE` statements update existing nodes. The prune step removes nodes that left the sources. A dev rebuild runs against instance 2. Run each `pharma-neo` command below in the shell form from "Reach instance 2".

1. Re-import the reference sets if `data/` changed. Skip this step when only the knowledge YAML changed.

   ```bash
   uv run pharma-knowledge import-reference
   ```

2. Re-render the Cypher files if you changed `src/pharma_semantic/neo4j/model.py`. The command rewrites `schema.cypher` and `load.cypher`. Never edit those two files by hand.

   ```bash
   uv run pharma-neo render
   ```

3. Build, check and snapshot again.

   ```bash
   uv run pharma-neo build
   uv run pharma-neo check
   uv run pharma-neo snapshot
   ```

4. Wipe the graph first only when you want a clean start. This statement deletes every node and relationship. The constraints stay, and the next build reuses them. A dev wipe names the instance 2 profile. Never point a dev wipe at `semantic-pharma-aura`. Only the scored reset in [eval-and-teardown.md](eval-and-teardown.md) wipes instance 1. Only the operator runs a wipe. First run the count check in "Check and wipe an instance" for `semantic-pharma-aura-dev`. Then run this block. It wipes only when the identity query prints exactly what `aura-2.id` holds.

   ```bash
   : "${SCRATCH:?set SCRATCH to your scratch folder}"
   ( cd "$SCRATCH" || exit 1
     if [ -s aura-2.id ] && aura_q semantic-pharma-aura-dev "$AURA_ID_Q" | cmp -s - aura-2.id; then
       aura_q semantic-pharma-aura-dev "MATCH (n) DETACH DELETE n" --rw
     else
       echo "STOP: instance 2 does not match aura-2.id" >&2; exit 1
     fi )
   ```

## Two instances

The project keeps two Aura instances. Both stay running. Nobody pauses or deletes either one.

- **Instance 1:** Instance 1 is in `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` and `NEO4J_DATABASE`. It holds the scored, frozen arm N layer. Only the reset in [eval-and-teardown.md](eval-and-teardown.md) writes to it. That reset wipes the graph and runs `pharma-neo build` from the frozen run commit. One session owns each reset window.
- **Instance 2:** Instance 2 is in the four `TWO_NEO4J_*` variables. It takes every dev, integration and test write.
- **Dev selector:** Dev work sets PHARMA_NEO4J_INSTANCE=dev (TWO_NEO4J_*). Unset still means NEO4J_*, which is instance 1.
- **Docker tests:** The Docker tests keep their own throwaway container. They use neither instance.
- **Tier:** The tier of both instances is unknown. The operator confirms that `AURA_TIER` is empty. When it is empty, the tier defaults to Free, and an instance can pause itself when idle.
- **Paused instance:** A paused instance fails `pharma-neo check`, and that is how you find out. If an instance paused itself, resume it in the Aura console. Then run the reset again before the batch.
- **`AURA_INSTANCE_ID`:** This variable stays empty, so `teardown all` cannot delete Aura.
- **`SCRATCH`:** The operator blocks below write files under `SCRATCH`. Set it to your session scratch folder first.

### Reach instance 2

Only the dev selector reads the TWO_NEO4J_* variables. Set PHARMA_NEO4J_INSTANCE=dev to reach instance 2. Never set it for scored work. A variable set in the shell wins over `.env`. This example runs `pharma-neo check` against instance 2. It prints no value.

- **Operator only:** Only the operator runs this block, because it reads `.env`.
- **Quoting:** `.` runs `.env` as shell code. An unquoted space, a `$`, a backtick or a quote in a value can break it.
- **Fails safe:** If `TWO_NEO4J_URI` is missing, `NEO4J_URI` is exported empty. `from_env` then raises, and nothing reaches instance 1.

```bash
( set -a; . ./.env; set +a
  NEO4J_URI="$TWO_NEO4J_URI" NEO4J_USERNAME="$TWO_NEO4J_USERNAME" \
  NEO4J_PASSWORD="$TWO_NEO4J_PASSWORD" NEO4J_DATABASE="$TWO_NEO4J_DATABASE" \
  uv run pharma-neo check )
```

### Store the Bolt profiles

The wipe reads a stored `neo4j-cli` Bolt profile through `aura_q`. Run this step once, before the first wipe. Only the operator runs it, because it reads `.env`. `.` runs `.env` as shell code, so an unquoted space, a `$`, a backtick or a quote in a value can break it. It stores `semantic-pharma-aura` for instance 1 and `semantic-pharma-aura-dev` for instance 2. Each `--env` reads one login from a pipe, so no password goes on the command line. The step prints no value.

```bash
( set -a; . ./.env; set +a
  login() { printf 'NEO4J_URI=%s\nNEO4J_USERNAME=%s\nNEO4J_PASSWORD=%s\nNEO4J_DATABASE=%s\n' \
    "$1" "$2" "$3" "${4:-neo4j}"; }
  aura_add() { env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE \
    neo4j-cli credential dbms add --name "$1" --rw --env "$2"; }
  aura_add semantic-pharma-aura \
    <(login "$NEO4J_URI" "$NEO4J_USERNAME" "$NEO4J_PASSWORD" "$NEO4J_DATABASE")
  aura_add semantic-pharma-aura-dev \
    <(login "$TWO_NEO4J_URI" "$TWO_NEO4J_USERNAME" "$TWO_NEO4J_PASSWORD" "$TWO_NEO4J_DATABASE") )
neo4j-cli credential dbms list
```

- **Check:** `neo4j-cli credential dbms list` shows both profiles. It never prints a password. Then run the host compare and record the ids, as "Record the instance ids" shows.
- **Smoke check:** `pharma-infra neo4j aura smoke` checks the stored profile that `AURA_DBMS_CREDENTIAL` names. Its `neo4j-cli` child gets no `NEO4J_*` names and an empty `--env` file, so `--credential` wins.
- **Shell variables:** `aura_add` removes the shell `NEO4J_*` values, so only the `--env` file reaches `neo4j-cli`.
- **Pipe fallback:** If `--env <(...)` fails, write each login to a mode 600 file under `$SCRATCH`, pass its path to `aura_add`, then remove the file. Add only the profiles that `credential dbms list` does not show yet.

  ```bash
  : "${SCRATCH:?set SCRATCH to your scratch folder}"
  ( set -a; . ./.env; set +a; umask 077
    trap 'rm -f "$SCRATCH"/aura-[12].env' EXIT
    login() { printf 'NEO4J_URI=%s\nNEO4J_USERNAME=%s\nNEO4J_PASSWORD=%s\nNEO4J_DATABASE=%s\n' \
      "$1" "$2" "$3" "${4:-neo4j}"; }
    aura_add() { env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE \
      neo4j-cli credential dbms add --name "$1" --rw --env "$2"; }
    login "$NEO4J_URI" "$NEO4J_USERNAME" "$NEO4J_PASSWORD" "$NEO4J_DATABASE" > "$SCRATCH/aura-1.env"
    aura_add semantic-pharma-aura "$SCRATCH/aura-1.env"
    rm -f "$SCRATCH/aura-1.env"
    login "$TWO_NEO4J_URI" "$TWO_NEO4J_USERNAME" "$TWO_NEO4J_PASSWORD" "$TWO_NEO4J_DATABASE" > "$SCRATCH/aura-2.env"
    aura_add semantic-pharma-aura-dev "$SCRATCH/aura-2.env"
    rm -f "$SCRATCH/aura-2.env" )
  ```

- **Default profile:** The first profile added becomes the `neo4j-cli` default, so here the default is instance 1. Always pass `--credential`.

### Check and wipe an instance

Only the operator runs these blocks. Use bash or zsh, because `"${@:3}"` is not POSIX `sh`. A `.env` that `neo4j-cli query` finds by walking up from the current folder beats `--credential`. So do `NEO4J_*` values exported in the shell. From the repo, that `.env` points at instance 1. `aura_q` removes the shell values and passes an empty mode 600 `--env` file, because that file stops the walk wherever the command runs. Run it from `$SCRATCH` as well, outside the repo.

Each block starts with a guard that stops when `SCRATCH` is unset. Without it, `cd "$SCRATCH"` stays in the repo, and `EMPTY_ENV` becomes `/empty.env`. Run this setup block once in each shell.

```bash
: "${SCRATCH:?set SCRATCH to your scratch folder}"
install -m 600 /dev/null "$SCRATCH/empty.env"
EMPTY_ENV="$SCRATCH/empty.env"
AURA_ID_Q="CALL db.info() YIELD id, name, creationDate RETURN id, name, creationDate"
aura_q() {  # $1 profile, $2 query, rest extra flags
  : "${SCRATCH:?set SCRATCH}" "${EMPTY_ENV:?run the setup block}" "${2:?aura_q needs a query}"
  [ -f "$EMPTY_ENV" ] || { echo "missing $EMPTY_ENV" >&2; return 1; }
  env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE \
    neo4j-cli query "$2" --credential "$1" --env "$EMPTY_ENV" "${@:3}"
}
host_check() {  # $1 profile, $2 expected URI; prints match or mismatch only
  env -u NEO4J_URI -u NEO4J_USERNAME -u NEO4J_PASSWORD -u NEO4J_DATABASE \
    neo4j-cli credential dbms list --format json | python3 -I -c '
import json, sys
from urllib.parse import urlsplit
def walk(v):
    if isinstance(v, dict):
        yield v
        for x in v.values():
            yield from walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from walk(x)
name, want = sys.argv[1], urlsplit(sys.argv[2]).hostname
uris = [d.get("uri") for d in walk(json.load(sys.stdin)) if d.get("name") == name]
ok = want is not None and len(uris) == 1 and isinstance(uris[0], str)
ok = ok and urlsplit(uris[0]).hostname == want
print("match" if ok else "mismatch")
sys.exit(0 if ok else 1)' "$1" "$2"
}
```

This is the count check. Name the profile you will wipe.

```bash
: "${SCRATCH:?set SCRATCH to your scratch folder}"
( cd "$SCRATCH" || exit 1
  aura_q semantic-pharma-aura-dev "MATCH (n) RETURN count(n) AS nodes" )
```

- **Same shape:** The checks and the wipe all go through `aura_q`. They differ only in the query and `--rw`.
- **Before every wipe:** Each wipe block runs `AURA_ID_Q` and compares its output with the recorded id file through `cmp`. On a mismatch or an error, it prints `STOP` and runs no wipe. If the output holds anything that changes between runs, `cmp` always fails, and the operator compares by eye.
- **Window:** During a reset window, no other session stores, changes or removes the Bolt profiles, `$EMPTY_ENV` or the id files.
- **`db.info()` unverified:** These docs have not confirmed that Aura allows `db.info()` for the profile's user. If it does not, set `AURA_ID_Q` to `SHOW DATABASES YIELD name, address` and record the ids again. That fallback is weaker, because it checks the host and not the database id.
- **Empty file unverified:** If `neo4j-cli` rejects an empty `--env` file, put one comment line in it.

### Record the instance ids

Only the operator runs these blocks, from the repo folder, because they read `.env`. Each block runs the host compare first. `host_check` prints only `match` or `mismatch`. It never prints a username or a password. On a mismatch, the block stops and records nothing.

This is the host compare on its own.

```bash
( set -a; . ./.env; set +a
  host_check semantic-pharma-aura "$NEO4J_URI" &&
  host_check semantic-pharma-aura-dev "$TWO_NEO4J_URI" )
```

Record instance 2 first.

```bash
: "${SCRATCH:?set SCRATCH to your scratch folder}"
( set -a; . ./.env; set +a
  host_check semantic-pharma-aura-dev "$TWO_NEO4J_URI" ) &&
( cd "$SCRATCH" || exit 1
  if aura_q semantic-pharma-aura-dev "$AURA_ID_Q" > aura-2.id.new && [ -s aura-2.id.new ]; then
    mv aura-2.id.new aura-2.id &&
    printf '%s recorded aura-2.id\n' "$(date -u +%FT%TZ)" >> aura-ids.log
  else
    rm -f aura-2.id.new
    echo "STOP: the aura-2 query failed or printed nothing" >&2; exit 1
  fi )
```

Record instance 1 after the B1 slice build.

```bash
: "${SCRATCH:?set SCRATCH to your scratch folder}"
( set -a; . ./.env; set +a
  host_check semantic-pharma-aura "$NEO4J_URI" ) &&
( cd "$SCRATCH" || exit 1
  if aura_q semantic-pharma-aura "$AURA_ID_Q" > aura-1.id.new &&
     [ -s aura-1.id.new ] && [ -s aura-2.id ] && ! cmp -s aura-1.id.new aura-2.id; then
    mv aura-1.id.new aura-1.id &&
    printf '%s recorded aura-1.id\n' "$(date -u +%FT%TZ)" >> aura-ids.log
  else
    rm -f aura-1.id.new
    echo "STOP: the aura-1 query failed or printed nothing, aura-2.id is missing, or both profiles reach the same instance" >&2; exit 1
  fi )
```

- **Host compare:** `semantic-pharma-aura` must point at the `NEO4J_URI` host. `semantic-pharma-aura-dev` must point at the `TWO_NEO4J_URI` host.
- **JSON fields unverified:** `host_check` reads the `name` and `uri` fields from `credential dbms list --format json`. These docs have not confirmed those field names. If they differ, `host_check` prints `mismatch`, so it fails closed.
- **Two ids:** Record each instance with its own block. Never derive the instance 2 id from the instance 1 id. The instance 2 block records only an output that has content. The instance 1 block records only an output that has content and differs from `aura-2.id`. Otherwise each block prints `STOP` and removes its `.id.new` file.
- **Empty ids:** No record block writes an empty id file. Each wipe gate stops when its id file is empty or missing, so an empty query output can never match.
- **Instance 1 timing:** The instance 1 id counts only when the instance 1 node count equals the frozen build count. Run the count check for `semantic-pharma-aura` after the B1 slice build. Record the id only when the check prints that count.
- **Dates:** Each block appends the UTC date and the file name to `aura-ids.log`.
- **Rerun:** Run the host compare again whenever a profile is stored again or `.env` changes. Stop on a mismatch.

## Delete

Nobody deletes either Aura instance. `AURA_INSTANCE_ID` stays empty, so `pharma-infra neo4j aura delete` and `teardown all` cannot reach one. Keep both stored Bolt profiles.

See `eval-and-teardown.md` for the teardown order across all platforms.

## Costs

These figures come from `docs/semantic-plan.md` at tag `b1-start-2026-11-26` and `pharma-infra neo4j aura --help`. Check current Aura pricing before you create a Professional instance.

- **Aura Free:** Free costs nothing. It pauses itself when idle. A pause during an eval batch counts as an infra failure.
- **Aura Professional:** Professional bills roughly $65 per GB per month while it runs. The default 1GB instance costs roughly $65 per month. One month covers the pilot and the runs.
- **Paused Professional:** A paused instance can still bill at a reduced rate. Check the current Aura pricing page for the paused rate.
- **Stop the cost:** Nothing stops the Aura cost, because neither instance is paused or deleted. The tier of both instances is unknown. List the Aura hours separately, as tier unknown.

## Verification

- **Instance:** The Aura console shows both instances as Running. `aura show` cannot check them, because `AURA_INSTANCE_ID` stays empty.
- **Connection:** The identity check in "Check and wipe an instance" prints the recorded `db.info` id for each profile. `aura smoke` checks only the profile that `AURA_DBMS_CREDENTIAL` names. The identity check stays the per-profile check.
- **Counts:** `uv run pharma-neo check` prints `N of N count checks pass` and exits 0.
- **Tools:** A `pharma-neo serve` request returns a result with `"error": null`.
- **Snapshot:** `uv run pharma-neo snapshot` prints a SHA-256. Two snapshots of the same graph print the same hash.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `missing environment variables: NEO4J_PASSWORD` | `.env` has no `NEO4J_PASSWORD`, or the shell sets it to an empty value. | Set `NEO4J_PASSWORD` in `.env`. For Aura, `uv run pharma-infra neo4j aura create` writes it. Run `uv run pharma-infra env check` to list the names the shell overrides. |
| `imported reference sets missing: ...` | The reference import has not run. | Run `uv run pharma-knowledge import-reference`. |
| `parquet file ... does not exist` or `... is not in the manifest` | `data/` is missing or does not match the manifest. | Run `uv run pharma-data generate`, or pass `--data` and `--manifest`. |
| `import-reference` reports a hash error | A file in `data/knowledge/` changed after the manifest was written. | Regenerate the data with `uv run pharma-data generate`. |
| `Confirmation needed and stdin is not a terminal` | `pharma-infra` needs a `yes` answer and has no terminal. | Re-run the command with `--yes`. |
| `create` fails and asks for `AURA_REGION` | The Professional tier needs a region. | Set `AURA_REGION` in `.env`, for example `eastus`. |
| `create` prints `already exists with id ...` | An instance with the same name exists. The command saves `AURA_INSTANCE_ID` to `.env` first. If the `neo4j-cli aura instance get` lookup then fails, the command warns, exits 1 and leaves `NEO4J_URI` unchanged. Otherwise it writes `NEO4J_URI` from that lookup when `.env` has none. It warns and keeps a different `NEO4J_URI`. It never writes the password. | Set `NEO4J_PASSWORD` from where the first create saved it: the `.env` it wrote, or a `.aura-create-*.json` file. If you have no password for it, reset the password in the Aura console or delete and recreate the instance. |
| The identity check fails | The instance paused itself, or the Bolt profile is missing or wrong. | Resume the instance in the Aura console, or store the profile as "Store the Bolt profiles" shows. Then run the identity check again. `aura smoke` checks only the profile that `AURA_DBMS_CREDENTIAL` names. |
| `pharma-neo` exits 2 with a connection error | The instance paused itself, or `NEO4J_URI` is wrong. | Resume the instance in the Aura console and check `NEO4J_URI` in `.env`. On instance 1, run the reset again before the batch. |
| `check` prints `MISMATCH` lines | The graph and the current plan differ. A build may have stopped midway, or `data/` changed after the build. | Run `uv run pharma-neo build` again, then `uv run pharma-neo check`. |
| A tool returns `the graph has no Layer node; run pharma-neo build` | The graph is empty or was wiped. | Run `uv run pharma-neo build`. |
| A syntax error near `CYPHER 25` | The Neo4j server is older than Cypher 25 support. | Use Aura or a current Neo4j image. See `local-dev.md` for the Docker test. |
| The eval run cannot connect arm N | The harness reads `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD` from `.env`. A value set in the shell wins. | Check the `NEO4J_*` values in `.env`. Run `uv run pharma-infra env check` to list the names the shell overrides. See `../evaluation.md`. |

## Related docs

- **Architecture:** `../architecture.md` shows where arm N sits among the arms.
- **Pipeline:** `../pipeline.md` shows the order of data generation, warehouse load and layer builds.
- **Knowledge layers:** `../knowledge-layers.md` explains the shared knowledge and the graph model.
- **Evaluation:** `../evaluation.md` explains how the harness runs arm N.
- **Local development:** `local-dev.md` covers the Python setup and the local Neo4j Docker test.
- **Warehouses:** `fabric-databricks.md` covers the Databricks and Fabric load.
- **Teardown:** `eval-and-teardown.md` covers the eval run and the full teardown.
