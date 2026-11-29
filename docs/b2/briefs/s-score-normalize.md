# Brief: s-score-normalize

**Track:** S, pre-tag item S-1, which is CRITICAL. **Branch:** `wp/s-score-normalize`. **Written:** 2026-11-29T01:41:08Z by the lead.

## Goal

The scorer marks correct answers wrong on every arm. It must be fixed and merged before the C-8 tag. This is a scoring change only, not a layer change.

- **Tolerance facts:** `_matches` in `src/pharma_eval/scoring/compare.py` fails any `Abs` or `Rel` fact whose extracted value is a string. But `_Value` in `src/pharma_eval/scoring/extract.py` allows `str`. So a numeric answer with a unit or a thousands separator scores 0.
- **Text members:** `_member` does not fold Unicode compatibility forms or Unicode dashes.
- **Set quotes:** `_quoted` checks a set's quote as one span, so a set listed across lines or in another order fails.
- **Routes:** `route.py` does not count a metric view read as a read of the metric view's source tables.

Write the fixture tests first, then the code.

## Acceptance rules

1. **Numeric parse:** A fact with an `Abs` or `Rel` tolerance compares as a number.
   - An int or float value compares as it does now.
   - A string value goes through one deterministic parse. Strip the whitespace, the thousands separators and a trailing unit word or symbol, and the string must hold exactly one number.
   - A trailing `%` is read by the fact's declared unit. Add `unit: Literal["percent", "fraction"] | None = None` to `Fact` in `src/pharma_eval/scoring/answer_schema.py`. With `unit: percent`, "12.5%" reads as 12.5. With `unit: fraction`, it reads as 0.125.
   - **Failure:** The fact fails, and never takes a guessed value, when the string holds no number, holds more than one number, or ends in `%` with no declared unit.
   - **Name log:** The scores step names each fact that failed to parse in one stderr line per run and fact: `unparsed <run_id> <fact name>`. The line never holds the value, the key or the answer.
2. **Text fold:** `_member` folds text with `unicodedata.normalize("NFKC", ...)` and maps every Unicode dash character (category `Pd`, plus U+2212 MINUS SIGN) to `-`, before it trims and case-folds.
3. **Set quotes:** In `_quoted` in `src/pharma_eval/scoring/extract.py`, a `set` or `ranked_list` fact passes the quote check when each member of its value, as text, appears in the answer. Both sides are whitespace-folded and get the rule 2 fold. They are not checked as one span. `value` and `boolean` facts keep the current check.
4. **Metric view reads:** In `src/pharma_eval/scoring/route.py`, a statement that reads a Databricks metric view also reads that metric view's source tables, for route recall and decoy use.
   - Take each metric view's source tables from the committed metric view specs. `MetricSpec.source` in `src/pharma_semantic/databricks/metric_specs.py` holds the SQL, so parse it with the same `_tables` helper. Do not add a hand-written list of tables.
   - If the import contracts in `pyproject.toml` forbid that import, stop and report before you change a contract.
   - The metric view's own name stays among the tables read.
5. **Tests:** Use synthetic values in every fixture. Never use a real question, key or answer.
   - Rule 1 gets one table-driven test. It covers a plain number, a thousands separator, a trailing unit word, `%` with `unit: percent`, `%` with `unit: fraction`, `%` with no unit, two numbers, no number, and the `unparsed` stderr line from the scores step.
   - Rules 2 to 4 get one table-driven test each. Rule 2 covers an en dash, a minus sign and a full-width letter. Rule 3 covers members on separate lines and members in another order. Rule 4 covers a metric view read that reaches a table of record, and a read that reaches a decoy.
   - Extend existing tests where one covers the function. Do not add a new test file if an existing one fits.
6. **Size and scope:**
   - The eval source line count should not rise. If it must, give the net change in the report, and the lead logs it for the payback after B2.b.
   - The fast check caps test lines added at 1.2 per source line added.
   - `scripts/live/` does not change, and nothing under `semantic/` changes.
7. **Schemas hash:** Before it scores, `pharma-score` hashes the `--schemas` folder with `holdout_sha256` from `src/pharma_eval/agent/manifest.py` and compares it with the `holdout_sha256` of the run manifest. On a mismatch it refuses with a `ConfigError` that names both hashes and the folder. Reuse the existing manifest loader. Write no new hash code. If `pharma-score` reads no manifest file today, stop and report before you add an option.
8. **No B1 holdout default:** `pharma-score` no longer adds `DEFAULT_HOLDOUT_QUESTIONS` or `DEFAULT_HOLDOUT_KEY` when they exist. A run gets only the question and key files it is given. Remove the two defaults from `src/pharma_eval/scoring/scoring_files.py` and `cli.py`, and fix their help text.
9. **Unparsed SQL count:** The scores step prints one stderr line per scores call, `sql unparsed: <n> of <total> statements`, where n counts the SQL texts that `_statements` in `compare.py` parses in neither dialect. The line holds no SQL. This is a by-product count for the lead, not a score.
10. **Tests for rules 7 to 9:** One test each, in the existing scoring test files. Rule 7 covers a match and a mismatch. Rule 8 shows that a present `eval/questions/holdout.yaml` is not read. Rule 9 covers a statement that parses and one that does not.

## Paths

```paths
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/extract.py
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/answer_schema.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scoring_files.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/holdout_audit.py
docs/runbooks/eval-and-teardown.md
```

Return 1 added `src/pharma_eval/agent/manifest.py` and `pyproject.toml` at 2026-11-29T02:35Z. Return 2 took them out again at 02:40Z. `wp/s-section-scope` now owns the `wp/s-prompt-shape` test files and the rest of `src/pharma_eval/agent/`, so leave them alone.

**Test file owners, 2026-11-29T02:07Z:** Three branches are open in `tests/pharma_eval/` at once. `wp/s-section-scope` owns `test_plan.py`, `test_bench.py` and `test_scores_report.py`. `wp/s-prompt-shape` owns `test_loop_runner.py`, `test_prompts.py`, `test_tools.py`, `test_infra.py`, `test_harness_tools.py`, `_gateway_fakes.py` and the `test_llm_gateway_*.py` files. This branch may touch any other file there. Pay for new lines under the pinned eval budgets with cuts in your own files, each keeping its behavior and message text.

## Docs to update

- The module docstrings of `compare.py`, `extract.py` and `route.py`, where the behavior they describe changes.
- The `answer_schema.py` docstring, for the `unit` field.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run mypy < /dev/null`, after the fast check. Put its last line in the report.
- `timeout 600 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/s-score-normalize` and run `uv run python scripts/b2/ci_wait.py wp/s-score-normalize <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 320 changed lines. Stop and report at 400.

## Rulings already made

- **Scope:** This branch covers daz's ruling on item S-1, received at 01:41:08Z, points (1) to (4), settled with toq. It also covers item S-7 from daz's ruling received at 01:42:48Z, which is rules 7 to 10 here. It is not a layer change.
- **The unit field:** No fact has a declared unit today, so this branch adds `unit` with a default of none. Setting it on question files is a sealed question change. Only the lead does that, in the pre-tag fix round, on a daz ruling.
- **Never guess:** Do not add a regex for one more answer wording. Only the one parse in rule 1 is allowed.
- **No live call:** The tests use simulated records and synthetic values. Nothing calls a model or a warehouse. The lead runs the offline rescore after the merge.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area, `runs-local/` or `eval/results/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.
- **Return 1, 2026-11-29T02:35Z:** The tip cdebe91 is not reviewed yet. The lead rules on the two stops.
  - **Merge first:** Run `git merge b2` now, as the lead asks, because b2 holds the `wp/s-prompt-shape` code.
  - **Rule 4, build it:** Add one named exception to the `scoring-arm-neutral` contract's `ignore_imports` in `pyproject.toml`: `pharma_eval.scoring.route -> pharma_semantic.databricks.metric_specs`. Give it a one-line comment, as the existing two have. It is allowed because `metric_specs.py` imports only the standard library and holds committed SQL specs, not arm runtime code. The rule helps arm fairness, because arm D's metric view reads are undercounted today. Import nothing else from `pharma_semantic`. If the import pulls in anything outside the standard library, stop and report.
  - **Rule 7, build it:** Add a `--manifest <path>` option to each `pharma-score` subcommand that takes `--schemas`. It is required there. S-7 names this check, and an optional flag could skip it. Load the file with the existing manifest model in `src/pharma_eval/agent/manifest.py`, and hash with its `holdout_sha256`. Update the existing CLI test calls that need it. `scripts/live/bench.py` passes its arguments through, so it does not change.
  - **Budgets:** The pinned budgets stay. Pay for the new lines with cuts in your own files, as before. Rules 4 and 7 add source lines, which gives the 1.2 ratio room for their tests.
  - **Return check:** Run `ci_wait.py ... --checked <the sha of your b2 merge commit>`, because that is the merge the lead asked for.
  - Rule 9 counting empty SQL text as unparsed is fine. Rule 1's stderr line tested with rule 9 is fine.
- **Return 2, 2026-11-29T02:40Z:** This replaces the rule 4 and rule 7 parts of Return 1.
  - **Rule 4 is cut from this branch.** The scope fence lets `pyproject.toml` only lose lines, and import-linter's forbidden contract also catches an indirect import, so rule 4 cannot pass without a fence change. The lead logs it under "Later" and tells the operator. Run `git revert --no-edit` on each rule 4 commit since 1f7f4e2, newest first, so `route.py`, `pyproject.toml` and `test_route.py` match b2 again. Do not rebase or reset.
  - **Rule 7 moves to its own branch,** which starts after `wp/s-section-scope` merges, because a required `--manifest` changes calls in `test_scores_report.py`. Do not build it here.
  - **This branch ships rules 1, 2, 3, 8 and 9,** as at cdebe91 with the b2 merge 1f7f4e2. The budgets must be flat again, the fence clean and full mypy green.
  - **Return check:** Run `ci_wait.py ... --checked 1f7f4e216404884c97d2c4b7fe23020135fd2d4c`.
- **Fix round 1, 2026-11-29T02:49Z:** The review of f72c32c asked for changes. The lead sends the findings word for word. Rulings:
  - **Findings 1, 2 and 4:** Fix them as the reviewer says, and add the failing cases to the existing rule 1 `OTHER` table.
  - **Finding 3:** `docs/runbooks/eval-and-teardown.md` and `src/pharma_eval/scoring/holdout_audit.py` are added to the paths block, for those two text fixes only. Change no code in `holdout_audit.py`.
  - **Rule 3 question:** A `set` or `ranked_list` fact uses the member check only when every member of its value is a string. A fact with any int, float or date member keeps the current check. Add one row for it to the rule 3 table. This is the least code that does not mark a correct numeric list wrong.
  - **Later:** The reviewer's two Later items, the word "percent" and `unparsed()` counting a list value, go under "Later" in the audit log. Do not build them.
  - **Return check:** Run `ci_wait.py ... --checked f72c32c59542b92d6e614067d86a7638bac0d7fa`.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/test_compare.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
