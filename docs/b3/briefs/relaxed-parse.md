# Brief: relaxed-parse

Branch `op/b3-relaxed-parse`. Track: Phase 3, backlog item 26 in `docs/b3/backlog.md`: "The relaxed parse rule, design O-16, as one offline rescore after B2.b".

## Goal

B2 pre-registered a relaxed parse rule for numeric facts as a secondary result. The headline stays the strict one, from the scorer as tagged. The rule text is in `docs/b2/design.md`, row O-16, "Relaxed parse rule, pre-registered, daz and toq ruling 04:20Z". It says:

- The relaxed rule reads a numeric fact's text value. A lead-in before the number is allowed only if it holds no digit.
- When the value holds several numbers, the rule takes the first number after that lead-in.
- If the lead-in holds a digit, the fact stays unparsed under both rules.
- The relaxed result is a secondary column, shown beside the strict one.
- The report lists every value that the relaxed rule read and the strict rule did not.

Today `compare._number` reads a text value only when the whole text, after the digit-grouping commas are removed, fully matches `NUMBER`. This branch adds the relaxed reading next to it, a `relaxed` column in `scores.csv`, and one report section. The rescore of the B2 records runs after the merge, outside this branch. This branch only builds and tests the code offline.

## Acceptance rules

1. **The relaxed reading:** a relaxed number reader in `compare.py` follows the O-16 text above. It removes grouping commas, folds the text and reads `%` with the fact's `unit` as `_number` does. It finds the first number in the text and reads it, so a digit-free lead-in and any text after the number are allowed. Every value the strict reader reads gives the same number under the relaxed reader. Non-text values behave as in `_number`. One table test gives the edge cases:
   - a digit-free lead-in, such as a word and a colon before the number;
   - two numbers, where the first is read;
   - a percent value with `unit: percent`;
   - a grouped number such as `1,234`;
   - a value with no number, which stays unparsed;
   - a value the strict reader already reads, which gives the same number.
2. **The `relaxed` column:** `scores.csv` gains one column, `relaxed`, added at the end of `NEW_SCORES_COLUMNS` in `src/pharma_eval/records.py`. It is the run's strict score, 0 or 1, with every numeric fact compared by the relaxed reader. Every other column, `strict` included, is unchanged. A run that scores strict 0 with no extraction, such as `infra_error` or `context_too_long`, scores relaxed 0. Test it with rows added to an existing `scores` table test, if one fits: one run that a relaxed-only value turns from strict 0 to relaxed 1, and one run that is unchanged.
3. **The relaxed-only list:** the scoring step names each value that only the relaxed rule read, one line per fact, in the same way and on the same stream as today's `unparsed <run_id> <fact>` lines. Use `relaxed <run_id> <fact>`, with no value text, because no column or log line holds a value or a key (see the `scores.py` docstring). Test it in the same test as rule 2.
4. **The report:** the report gives the relaxed strict mean per arm beside the strict mean, in one short section or one added column of the existing strict table, whichever adds fewer lines. It says the relaxed result is secondary, from design O-16, and gives the count of relaxed-only facts per arm. Test it with one row in an existing report table test.

Edge cases of one rule go in that rule's one table-driven test. Prefer added rows in an existing table test over a new test function.

## Paths

```paths
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/report.py
src/pharma_eval/records.py
tests/pharma_eval/test_compare.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/scores_fixtures.py
```

Added 2026-11-29T15:41Z: the three test files above are listed by name, so the one-owner rule sees them. `tests/pharma_eval/test_scoring_cli.py` belongs to `op/b3-extract-cap` and `tests/pharma_eval/test_route.py` to `op/b3-route-metric-views`. Do not touch either.

Tests go in `tests/pharma_eval/`. Docs: the `compare.py` and `scores.py` module docstrings each get one clause on the relaxed reading and the `relaxed` column. No other doc.

## Checks

- Run only the test files you touch, by file. For example: `timeout 600 uv run pytest tests/pharma_eval/test_compare.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Then run `uv run mypy` on each source and test file you touch, for example `uv run mypy src/pharma_eval/scoring/compare.py < /dev/null`. Put each last line in the report. The fast check's mypy does not cover `src/pharma_eval` or `tests/`.
- Push `op/b3-relaxed-parse`, then run `uv run python scripts/b2/ci_wait.py op/b3-relaxed-parse <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 260 changed lines, counting the cuts.

## Rulings already made

- **Secondary only:** `strict`, `fact_score`, `score` and every existing column and table keep their current values. The relaxed reader never feeds the strict score.
- **The rule is fixed:** the O-16 text above does not change. Add no other relaxed reading, such as scale words or units. Backlog item 20 owns those.
- **No value text anywhere:** the relaxed-only list names the run and the fact, never the value, as rule 3 says.
- **No new command, flag or file:** the `relaxed` column and the report section come out of the existing `pharma-score scores` and report steps.
- **Line budget:** package `eval` is over its pinned budget, so this branch must be net zero or less in both `eval` source and `eval` tests. Pay for the new lines with behavior-preserving cuts in the files you own, and list each cut in your report with its file and what it was. Do not pack lines to save lines: no joined statements and no lost names.
- **Test ratio:** the fast check allows at most 1.2 added test lines per added source line. A cut you rewrite counts as added lines. Plan the tests to fit: rows in existing table tests, not new fixtures.
- If you cannot reach CLEAN without changing behavior or dropping a rule's test, stop and report what blocks you.
- **Size stop line:** stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area. The O-16 text you need is quoted above.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-relaxed-parse`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
