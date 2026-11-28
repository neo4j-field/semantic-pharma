# Brief: x-neo4j-load

**Track:** X, B-10 row "Neo4j model". **Branch:** `wp/x-neo4j-load`. **Written:** 2026-11-28T11:01:25Z by the lead.

## Goal

Proposal section 6, row "Neo4j model": replace `model.py`, the renderer, the rendered load and prune files and the match test with a few hand-written load statements for the metadata graph. They use Cypher 25 dynamic labels, with one statement per key property name. `schema.cypher` becomes hand-written. Python only builds the rows from the knowledge YAML. A load on the Docker test instance measures index use before the change merges.

Read these first:

- `src/pharma_semantic/neo4j/model.py`, `cypher.py`, `build.py`, `checks.py` and the plan builders `catalog.py`, `semantic.py` and `reference.py`.
- `semantic/neo4j/schema.cypher`, `load_nodes.cypher`, `load_relationships.cypher`, `load_prune.cypher` and `README.md`.
- `tests/pharma_semantic_neo4j/test_integration_docker.py`, `test_plan.py`, `test_cypher.py` and `test_committed_render.py`.

## Acceptance rules

1. **Hand-written load file:** One hand-written file in `semantic/neo4j/` holds the load statements. There is one node MERGE statement and one prune statement per key property name in use today (`name`, `fqName`, `key`, `id`, `accountId`, `code`). The relationship statements bind both endpoints by label and key, also with one statement per pair of key property names in use, plus the merge-property form for `HAS_DATASET` and `USES_COLUMN`. The concept-to-concept statement stays. Labels and relationship types are Cypher 25 dynamic values from parameters. No statement text is ever built from data. The three rendered files are deleted.
2. **Hand-written schema:** `schema.cypher` is written by hand, with the same constraints, indexes and superseded-constraint drops as today. `test_schema_step_migrates_a_database_built_before_the_id_keys` still passes.
3. **Renderer gone:** The render half of `cypher.py` (`render_schema`, `render_load`, `render_load_parts`, `write_rendered` and the statement-name helpers) is deleted, with the `render` command in `cli.py` and `test_committed_render.py`. `parse_named`, `load_file`, `query` and `all_statements` stay for the hand-written files.
4. **Rows only in Python:** `model.py` keeps only what builds and checks the rows: `LoadPlan`, the label-to-key map and `chunks`. `NodeSpec`, `RelSpec`, `NODE_SPECS` and `REL_SPECS` go. A relationship row carries its own start and end labels, so `expected_counts` and `dangling` still work. A row with an unknown label or an empty key still raises `PlanError`. Fold the edge cases into the existing table-driven tests in `test_plan.py`.
5. **Same graph:** A load of the fixture plan gives the same node and relationship counts per label and per type as before. The existing Docker tests `test_counts_match_plan_and_sources`, `test_second_load_changes_nothing` and `test_rebuild_prunes_stale_nodes` are the check. Do not weaken them.
6. **Index use, measured:** Add one Docker test that runs `EXPLAIN` on each node, relationship and prune statement with a sample parameter set, and checks that each plan uses the key's unique index (a `NodeUniqueIndexSeek` or the index seek the planner names for it) and no label scan or all-nodes scan for the keyed lookup. If the planner cannot use the index with a dynamic label, stop and report before you push. Do not fall back to static labels on your own.
7. **Docs:** `semantic/neo4j/README.md` describes the hand-written files and no longer names the renderer or the `render` command.

## Paths

```paths
src/pharma_semantic/neo4j/model.py
src/pharma_semantic/neo4j/cypher.py
src/pharma_semantic/neo4j/build.py
src/pharma_semantic/neo4j/checks.py
src/pharma_semantic/neo4j/catalog.py
src/pharma_semantic/neo4j/semantic.py
src/pharma_semantic/neo4j/reference.py
src/pharma_semantic/neo4j/snapshot.py
src/pharma_semantic/neo4j/tools.py
src/pharma_semantic/neo4j/cli.py
semantic/neo4j/
tests/pharma_semantic_neo4j/
tests/pharma_eval/test_supply_demo_fence.py
pyproject.toml
```

`tests/pharma_eval/test_supply_demo_fence.py` was added at 11:25:20Z. Change only `ARM_N_LAYER` to the new layer hash, and its comment on line 55, which names the deleted match test.

At 11:14:15Z `tests/pharma_semantic_databricks/conftest.py` moved to `wp/x-dbx-governance`. Its fake runner uses only `cypher.all_statements()` and `LoadPlan`, and both stay. If this branch still needs a change there, stop and report it.

`pyproject.toml` may only lose the per-file ruff ignore line of a deleted or changed file, which the fence allows. `tests/pharma_semantic_neo4j/test_arm_neutral_text.py` and `test_integration_docker.py` are protected: you may change their imports and add rule 6's test, and you may not delete a test in them.

**Line budget:** The semantic package is over its line budget, so this branch must lower the semantic source count and must not raise the semantic test count. The deleted renderer and specs pay for the new code many times over. The test ratio rule (at most 1.2 added test lines per added source line) is pinned and is never waived.

## Docs to update

`semantic/neo4j/README.md`. Lines in `docs/` that name `pharma-neo render` are a lead follow-up after this branch merges, because `d-stale-docs` owns those files now. List each one in your report.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_neo4j -m "not docker" < /dev/null` and `timeout 900 uv run pytest tests/pharma_semantic_databricks/conftest.py < /dev/null` if you change that conftest.
- **Docker:** The Docker daemon is not running now (BLK-14). Do not start it and do not run the Docker tests until the lead sends you "docker up". Then run `timeout 1200 uv run pytest tests/pharma_semantic_neo4j/test_integration_docker.py -m docker < /dev/null` once, and put its last line and rule 6's plan operators in your report. Only one container runs at a time, and the lead clears the slot.
- Push `wp/x-neo4j-load` and run `uv run python scripts/b2/ci_wait.py wp/x-neo4j-load <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0. CI does not run the Docker tests, so report the CI result and that the Docker run still waits, then end your turn. The lead sends "docker up" when it can.

size estimate: 400 changed lines of Python and hand-written Cypher, not counting the three deleted rendered files and the deleted match test

## Rulings already made

- **One statement per key property name:** That is the proposal's wording. Group the rows by label in Python and pass the label as a parameter, if that is what lets the planner use the index. Rule 6 decides.
- **Docker before merge:** The proposal makes the Docker load a merge condition, so the lead does not merge this branch before rule 6's test passes on Docker.
- **Ownership:** `wp/l-knowledge-parity` is parked on BLK-11 and now owns only the paths it touched. `tests/pharma_semantic_neo4j/` is free for this branch.
- **Size, 11:25:20Z:** Lines deleted under rules 1, 3 and 4 do not count toward the size estimate or your stop limit. Added lines still count.
- **Arm N layer hash, 11:25:20Z:** This branch changes the arm N layer on purpose, so `ARM_N_LAYER` gets the new hash.
- **Snapshot SHA, 11:25:20Z:** The snapshot text may change format, so the same graph gets a new SHA. `B1S_NREF` in `scripts/runs/benchmark-checks.sh` is a B1 run reference, and B2 runs do not use it, so leave it alone.
- **Untracked files:** You may remove your own untracked probe files. Delete them before the fast check.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_neo4j -m "not docker" < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
