# Brief: parse-compare

Branch `op/b3-parse-compare`. Track: Phase 3, backlog items 20 and 21, folded into one branch because both own `compare.py`. toq held them on 2026-11-29T15:55Z until the lenient port merged, then asked that they be cut to what the lenient rules do not cover. The lead made that cut on 2026-11-29 at about 16:40Z.

## Goal

The strict scorer stops reading a wrong value, and stops failing on four value shapes that are right. The key check refuses one more kind of query. `lenient.py` stays unchanged, because it is a byte copy of daz's MAIN commit. It calls `fact_holds`, so it gains these fixes too.

## Acceptance rules

All rules except rule 5 are in `src/pharma_eval/scoring/compare.py`. Each rule gets its rows in the existing table tests in `tests/pharma_eval/test_compare.py`, `CASES` or `OTHER` for `test_each_fact_compares`, so no rule adds a new test function there.

1. **Scale words:** A numeric fact's text whose unit tail starts with `thousand`, `million` or `billion`, after case folding, reads no number. `_number` returns None for it, so the fact fails and `unparsed` names it. A fixed tuple of the three words is enough. Today "12 thousand" reads as 12. Rows: "12 thousand" against a key of 12 fails. "12 Million" against a key of 12 fails. "12 units" against a key of 12 still holds.
2. **A list is not unparsed:** `unparsed` is False when the given value is a list. A list given for a numeric fact still fails to hold. It is a shape mismatch, not a text that failed to parse. One new row in the table `test_the_scores_step_names_unparsed_facts_and_counts_unparsed_sql` uses, or in a new table if that test has none: a list value for a numeric fact is not named.
3. **A number key matches its text:** For an exact fact, a key member that is a number matches a text member that is that one number. It reads with the digit-grouping commas taken out, through `float()`. A text that does not read raises ValueError, so that member does not match. A text key member still compares as text. Rows: key 4217 matches "4217.0" and "4,217". Key 4217 does not match "4217 units". Key "0002" does not match "2".
4. **A date key matches midnight:** For an exact fact, a key member that is an ISO date text, such as "2025-03-01", matches a text member that `datetime.fromisoformat` reads as that date at 00:00:00. Databricks returns a TIMESTAMP where DuckDB gives a DATE. Rows: "2025-03-01 00:00:00" and "2025-03-01T00:00:00" match. "2025-03-01 13:00:00" and "2025-03-02" do not.
5. **The key check refuses SELECT INTO:** `fact_tree` in `scripts/live/deploy_layers.py` raises `QueryError` for a query with an `into` clause, `tree.args.get("into")`. Today `SELECT ... INTO t` parses as a query and passes. One row in the existing table test in `tests/scripts/test_live_deploy.py` that covers `fact_tree` refusals. If it has none, add one table test that holds this row and one row for a plain query that passes.

## Cut, so not in this branch

- **The word "percent" as a unit:** CLAUDE.md forbids a regex for one more answer wording.
- **The "mg/m²" fold:** It fails safe, because the trailing 2 reads as a second number. The lenient first-number reading already covers it.
- **The empty two-column set shape:** The fix needs the column count from `SqlEngine`, which only returns rows. Such a set still fails unless the key is an empty set.

## Paths

```paths
src/pharma_eval/scoring/compare.py
tests/pharma_eval/test_compare.py
scripts/live/deploy_layers.py
tests/scripts/test_live_deploy.py
```

## Docs

- Change the module docstring of `compare.py` so it states rules 1, 3 and 4 in the same plain style. Keep it short.
- Change the `fact_tree` docstring if rule 5 changes what it refuses.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_compare.py tests/pharma_eval/test_lenient.py tests/scripts/test_live_deploy.py < /dev/null`.
- `uv run mypy src/pharma_eval/scoring/compare.py scripts/live/deploy_layers.py tests/pharma_eval/test_compare.py < /dev/null`. Put its last line in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again. The `eval` budget has about 178 source and 310 test lines of headroom, shared with other open branches. This branch should add at most about 30 source and 40 test lines in `eval`. If it fails on the `eval` budget or the 1.2 test ratio, stop and report the numbers. Do not touch `scripts/b2/fast_checks.py`.
- Push `op/b3-parse-compare` with `git push origin op/b3-parse-compare`. Then run `uv run python scripts/b2/ci_wait.py op/b3-parse-compare <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

size estimate: 120 changed lines.

## Rulings already made

- **B2 replay:** These rules can change how an archived B2 run scores. The builder never gets B2 records. After the merge, the lead reruns the scoring offline and records each run whose score changed as a disclosure in `docs/b3/b2-diagnosis.md`.
- **lenient.py:** Do not change it. Its tests must still pass as they are.
- **No new dependency:** `datetime` and `sqlglot` are enough. If the change seems to need a new dependency, stop. That is a hard limit.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`. The lead's message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets. Rule 5 changes the key check's code only. Never run `deploy_layers.py` itself.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-parse-compare`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
