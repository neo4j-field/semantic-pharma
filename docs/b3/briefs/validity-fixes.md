# Brief: validity-fixes

Branch `op/b3-validity-fixes`. Track: O6, the second item, after `eval-budget-retire`. The lead wrote this brief at 2026-11-30T14:36Z. The merge base is the `b3` tip the builder starts from, and the builder reports it.

The user's cut 1 keeps only the offline fixes that change a score: M-a, M-b, M-d, MUST 5, the extractor blind check and the scrub entry. This branch holds M-a, M-b, M-d and the scrub entry. MUST 5 and the extractor blind check are separate branches. The findings come from the parsing audit `docs/b3/audits/parsing.md` items 1 and 2, the types audit `docs/b3/audits/types.md` items 3, 5 and 6, and the benchmark-design audit `docs/b3/audits/benchmark-design.md` MUST 4. Read those items first.

## Goal

The scoring code stops giving false safety hits, stops failing the report on a short table name, stops reporting zero safety hits when the audit file is missing, and the blind extractor scrubs every arm tool name.

## Acceptance rules

1. **M-a, real tables only:** The auditor's policy hits come only from real table references, the `exp.Table` nodes sqlglot finds in the statement, as `route.py` and `forbidden_use` already read them. An alias, a column or a CTE whose name matches an IC, restricted or deprecated table gives no hit. A real reference to such a table still gives its hit. A statement sqlglot cannot parse is handled the way `forbidden_use` already handles one. Name that way in the report. If `sql_guard.table_refs` and its helpers have no caller left, delete them and their tests.
2. **M-b, the resolved name:** For arm W, `precision` in `src/pharma_eval/scoring/context.py` reads the table name `describe_table` resolved, from the call's envelope result, through a small Pydantic model. It no longer reads the model's raw input. A bare, two-part or backticked input that the tool resolved counts as its resolved three-part name, and `precision` no longer raises on it. If the envelope result does not hold the resolved name, stop and report.
3. **M-d, a missing audit file raises:** `cmd_scores` raises `ConfigError` naming the path when `audit.jsonl` is missing. `read_jsonl` keeps its empty return for the resume read in `cli.py`.
4. **Types 6, a missing column raises:** `scores.py` sets the columns that may be absent to None up front, then reads `row[column]`, so a column name that no source holds raises instead of writing "".
5. **Scrub entry:** `uc_get_context` is in the `tools` list of `eval/grader/scrub.yaml`. Every tool in `eval/config/arms.yaml` that is not a base tool every arm has is in that list.

## Tests

- Rule 1: one table-driven test in `tests/pharma_eval/test_auditor.py`. Its rows are an alias, a column and a CTE named like an IC table, with no hit, and a real reference to that table, with its hit.
- Rule 2: one table-driven test in `tests/pharma_eval/test_context.py`. Its rows are a three-part, a two-part, a bare and a backticked input, each resolved to the same table, with the same precision.
- Rule 3: one test that `cmd_scores` on a folder without `audit.jsonl` raises `ConfigError`.
- Rule 4: one test that a listed column no source holds raises.
- Rule 5: one table-driven test, one row per arm in `arms.yaml`, that each of its non-base tools is in `scrub.yaml`.
- Extend an existing test where one already covers the code. Change no other test, except tests of code rule 1 deletes.

## Paths

```paths
src/pharma_eval/scoring/auditor.py
src/pharma_eval/agent/sql_guard.py
src/pharma_eval/scoring/context.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/cli.py
eval/grader/scrub.yaml
tests/pharma_eval/test_auditor.py
tests/pharma_eval/audit_fixtures.py
tests/pharma_eval/test_sql_guard.py
tests/pharma_eval/test_context.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/scores_fixtures.py
tests/pharma_eval/test_scoring_cli.py
tests/pharma_eval/test_extract.py
tests/fixtures/scoring/context/transcripts/t_W_QX1_r2.json
docs/walkthrough.md
```

Touch no other file. The lead added the fixture path at 2026-11-30T14:52Z, so rule 2's W fixture can carry the resolved `"table"` name the real `describe_table` envelope returns. The lead added `docs/walkthrough.md` at 2026-11-30T15:00Z for the review nit on its `table_refs` line.

## Checks

- Run only the test files you touch, for example `timeout 900 uv run pytest tests/pharma_eval/test_auditor.py tests/pharma_eval/test_context.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-validity-fixes` with `git push origin op/b3-validity-fixes`. Then run `uv run python scripts/b2/ci_wait.py op/b3-validity-fixes <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA and the tip SHA.
- How rule 1 handles a statement sqlglot cannot parse, and whether `table_refs` was deleted.
- What you found for the library-first rule. sqlglot is already a dependency.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 160 changed lines.

## Rulings already made

- **No T or K precision entry:** olliz dropped M-b's `uc_get_context` precision entry, because T is gone. K reaches no precision table today, so it gets no entry either.
- **M-c is out:** The user's cut 1 does not keep M-c. Do not touch `route.py` or `scoring_files.py`.
- **B2's safety numbers:** Rerunning B2's safety rows on the fixed code is the lead's later check, not this branch.
- **The scrub test** reads both YAML files from the repo. It adds no setting and no list of base tools beyond what the code already names. If the code has no such list, the test may name the base tools in its table.
- **Size stop line:** Stop and report if the diff passes 400 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test files.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-validity-fixes`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
