# Brief: x-deploy-no-pages

**Track:** X, the fix for BLK-23. **Branch:** `wp/x-deploy-no-pages`. **Written:** 2026-11-28T19:46:17Z by the lead.

## Goal

The C-3 deploy ran steps 0 to 307 and failed at step 308, the knowledge pages POST, because knowledge pages are not enabled for the account. The operator ruled option (b): B2 keeps the knowledge pages out of the live deploy, as B1 did. B1 ran four deploy calls, `--only build`, `--only metadata`, `--section domains` and `--section genie`, so no pages step ran. Arm D keeps the same knowledge it had in B1. The live script `scripts/live/deploy_layers.py` gets the same four calls.

## Acceptance rules

1. **Four calls:** `deploy_argv()` returns a list of four argument lists, in this order: `--only build`, `--only metadata`, `--section domains` and `--section genie`. Each one starts with `deploy` and carries the same four absolute input paths it carries today, `--manifest`, `--data`, `--knowledge` and `--dev-questions`.
2. **Stop on the first failure:** `main()` runs `cli.main` once for each call, in order. It stops on the first nonzero exit, with the exit message it has today, and runs no later call and no key check. When all four calls exit 0, it runs `key_check` as today.
3. **No pages:** No call includes `--section pages`, and none uses `--only knowledge`, which holds the pages steps.

**Test:** Extend the existing table test in `tests/scripts/test_live_deploy.py`, `test_guard_refusals_and_a_failed_deploy_stop_before_the_key_check`. Cover rules 1 and 2 in its table: a failure on the first call and a failure on a later call both stop before the key check, and all four passing runs the key check. Check that the recorded calls are the four calls in order with absolute paths. Add one test for rule 3 that no call holds `pages` or `--only knowledge`.

**No deploy-module change:** Change no code under `src/pharma_semantic/databricks/`. That folder belongs to the open branch `wp/l-gaps-both-d`.

## Report items the lead needs before the rerun

The rerun is the second and last attempt, so the report must hold these two items. The reviewer checks both.

1. **Rerun safety:** Confirm that the steps the first run already applied, steps 0 to 307, are safe to run again. Read `src/pharma_semantic/databricks/compile.py`, `deploy.py` and `deploy_live.py` and name each step kind with the reason it repeats safely. Steps 0 to 307 cover the build phase, the metadata phase and the domains POSTs. The kinds include the schema and table statements, the data loads, the function and metric view statements, comments, constraints, certification and policy tags, row filters and masks, the tag policies POSTs and the domains POSTs. The tag policies and domains calls look the object up and update it, or leave it alone, when it already exists. Confirm that from the code. Name any step that would fail or duplicate on a rerun. Make no live call to check this.
2. **Knowledge that reaches arm D only through pages:** Check whether any B-8 knowledge reaches arm D only through the pages. The parity test `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` builds arm D's text in `d_hay` from the Genie space, the UC docs, the metric views, the functions and the reference sets, with no pages. The lead read it that way. Confirm it, and confirm that `item_parity.yaml` on the `wp/l-gaps-both-d` tip lists no gap for `databricks` alone. Every gap left there is open on both platforms. Compare what `pages.py` renders with what `d_hay` reads. Report any item that only the pages carry. Do not fix it on this branch. The lead then moves it into the Genie text or logs a one-sided gap before C-8.

## Paths

```paths
scripts/live/deploy_layers.py
tests/scripts/test_live_deploy.py
tests/scripts/test_live_aura.py
tests/scripts/test_check_questions.py
tests/pharma_semantic_neo4j/test_integration_docker.py
```

**Widened at 2026-11-28T19:58:10Z for the stage O5 mypy fix:** The stage O5 checkpoint push, b2 061b978, went red only on Stage mypy, in CI run 46183443722, with 21 errors in 4 test files. This branch already owns the worst file, so it is also the stage mypy fix. Fix every error full mypy reports, with the least change: a type annotation, a `cast` or a typed fixture. Change no assertion and no test behavior. The log lists these errors:
- `tests/scripts/test_live_deploy.py`, lines 28 to 38, 110 and 148: dict-item, var-annotated and func-returns-value errors in the fixtures and the key check lambda. Your rewrite may already have moved some of them.
- `tests/scripts/test_live_aura.py:97`: a non-overlapping equality check between `list[str]` and `list[Neo4jSettings]`.
- `tests/scripts/test_check_questions.py:1046` and `:1048`: a call to an untyped function in a typed context.
- `tests/pharma_semantic_neo4j/test_integration_docker.py:160`: `_operators` gets `dict[Any, Any] | None` where it expects `dict[str, Any]`.

After the fast check, run `timeout 900 uv run mypy < /dev/null` and put its last line in the report. It must say `Success`. The reviewer checks that line.

**Line budget:** Keep the change to the fewest lines that meet the rules. The pinned 1.2 test ratio applies. If the fast check fails a budget or the ratio, stop before you push and report the counts. Do not touch `scripts/live/guard.py`, which is pinned.

## Docs to update

None. The lead adds a design knowledge-table line only if report item 2 finds something.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/scripts/test_live_deploy.py < /dev/null`.
- Push `wp/x-deploy-no-pages` and run `uv run python scripts/b2/ci_wait.py wp/x-deploy-no-pages <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Do not run the live scripts. Make no live call. Docker is not needed.

size estimate: 40 changed lines

## Rulings already made

- **Operator ruling on BLK-23, option (b):** "B2 rules the knowledge pages out of the live deploy, as B1 did. ... deploy_argv() in scripts/live/deploy_layers.py:202 returns those four calls. main() runs cli.main once for each, stops on the first nonzero exit, then runs key_check. No deploy-module code changes. Add a test that no call includes the pages section." There is no account change.
- **Live script body:** The operator approved this `deploy_layers.py` change. The lead records the new script hash at the merge.
- **The rerun:** The lead reruns the deploy after this branch merges and `b2` is green. The builder never runs it.
- **The pages code stays:** The pages steps stay in the compile and the plan. Only the live script leaves them out.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts/test_live_deploy.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
