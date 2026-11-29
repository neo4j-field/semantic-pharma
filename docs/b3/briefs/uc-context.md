# Brief: uc-context

Branch `op/b3-uc-context`. Track: Phase 4, the tuned arm D plan, fix 1. **Not started.** This brief is planning only. Its build starts only after the user's go, which the lead does not ask for. toq holds it in plan section 8 under "### toq", by toq's ruling of about 17:00Z.

## Goal

Arm D gets one tool, `uc_get_context`, that returns the Unity Catalog context for a set of objects in one call. The context is their comments, tags, column docs, join edges and the metric views in the same domain. In B2, D made 4.2 `describe_table` calls a run against N's 2.8, and took 7.5 turns against N's 5.8. The tool's purpose is to cut those turns. It reads only what the deployed layer already holds in UC, so it needs no layer redeploy.

## Acceptance rules

1. **One call, many objects:** `uc_get_context` takes `objects`, an array of 1 to 8 full object names. It runs one `SELECT` over `system.information_schema`, built from `describe_sql`'s row shape with an `IN` list in place of one name. It returns one `describe_result` per object, in input order. A foreign catalog object also gets its table docs, through the existing `docs_sql`, which adds one statement per foreign object. A bad name or a list outside 1 to 8 gives a C3 error envelope and runs no SQL.
2. **Join edges:** The result has a `joins` list. It holds each foreign key whose two tables are both in `objects`, as `"<table>.<column> = <table>.<column>"`, from `information_schema.referential_constraints` and `key_column_usage` in the same `SELECT`. An object with no foreign key adds no edge.
3. **Metric views in the same domain:** The result has a `metric_views` list. It names each metric view that carries a domain tag one of the `objects` carries, with its comment, from `information_schema.table_tags` and `tables` in the same `SELECT`. The domain tag key is the one `pages.domain_tag` writes. A metric view named in `objects` is not listed twice.
4. **Registered for arm D:** `uc_get_context` is in `ARM_D_FIXED_TOOL_SCHEMAS` with its input schema and a description, and in `TOOL_NAMES`, so `tool_handler("uc_get_context")` serves it. `eval/config/arms.yaml` does not change. The tuned arm's config entry lands with the Phase 4 arm work, so untuned arm D keeps exactly its B2 tools.

## Paths

```paths
src/pharma_semantic/databricks/tools.py
src/pharma_semantic/shared/tool_contract.py
tests/pharma_semantic_databricks/test_tools.py
```

## Docs

- The module docstring of `tools.py` names the new tool in one sentence.

## Checks

- `timeout 600 uv run pytest tests/pharma_semantic_databricks/test_tools.py tests/pharma_semantic_neo4j/test_arm_neutral_text.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **The `semantic` budget:** The `semantic` source count is already about 11756, over its budget of 5100. The fast check fails any rise, so this branch cannot pass it until olliz rules on the budget. The lead asks toq and olliz for that ruling before the brief is released. Do not touch `scripts/b2/fast_checks.py`.
- Push `op/b3-uc-context` with `git push origin op/b3-uc-context`. Then run `uv run python scripts/b2/ci_wait.py op/b3-uc-context <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

size estimate: 160 changed lines: about +70 source and +90 test lines, all in `semantic`. With the lead's 25% margin, that is +90/+110.

## Rulings already made

- **Input by objects, not by question:** N's `get_context` takes the question and ranks concepts in the graph. A UC version that takes the question would need a ranking UC function and a layer redeploy, at about +250 lines, and that redeploy is a live step. This brief takes object names. The model still finds the tables with `list_tables` first. This is a design question for toq and olliz. If they choose the question form, the lead rewrites the brief.
- **Fixtures only:** Every test uses a recorded fake executor, as `test_tools.py` already does. The live check that the SQL runs on Databricks belongs to the tuned arm's dry run in "After B3".
- **No new dependency:** If one seems needed, stop. That is a hard limit.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-uc-context`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
