# Brief: lenient-wire

Branch `op/b3-lenient-wire`. Track: Phase 3, backlog item 26b, a scope add the lead ruled at 2026-11-29T16:09Z. toq gave the call shape: `score_run(..., holds=partial(lenient_holds, aliases=load_aliases(data_dir)))`. The Phase 4 pre-registration fixes both the strict and the lenient score, so `scores.csv` must carry both.

## Goal

`pharma-score scores` writes a lenient fact score and a lenient strict score next to the strict ones. The strict columns do not change. `lenient.py` and `compare.py` came in unchanged from daz's MAIN commit, and they stay unchanged.

## Acceptance rules

1. **Two new columns:** `scores.csv` gains `lenient_fact_score` and `lenient_strict`, added at the end of `NEW_SCORES_COLUMNS` in `src/pharma_eval/records.py`. For a scored run they are the `fact_score` and `strict` of `score_run(answer_schema, values, sql, holds=partial(lenient_holds, aliases=aliases))`. An infra or context-too-long run gets 0 in both, as it does for the strict pair. One test: a run whose answer gives a code where the key holds a name scores `strict` 0 and `lenient_strict` 1, and a run that is strict-right scores 1 in both.
2. **The aliases come in once:** `write_scores` takes an `Aliases` argument and passes it down. It never loads files itself. `scores` in `src/pharma_eval/scoring/cli.py` loads them once with `load_aliases(DATA)`, where `DATA = Path("data")` is a module constant beside `PARITY`. Add no new flag. A missing alias table raises `ConfigError` from `load_aliases`, and the command fails with that error. CI has no `data/` folder, so the CLI tests point `DATA` at a `tmp_path` folder of small parquet files, the way `tests/pharma_eval/test_lenient.py` builds them. Reuse its helper by import if it has one. One test: `scores` with no alias tables fails with the `ConfigError`.
3. **Nothing else moves:** Every existing scores and report test passes, with fixtures widened only where a test lists the full column set. Change no strict score, no report table and no `lenient.py` or `compare.py` line.

## Paths

```paths
src/pharma_eval/records.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/cli.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/test_scoring_cli.py
tests/pharma_eval/test_holdout_audit.py
```

`tests/pharma_eval/test_holdout_audit.py` is listed only in case it lists the full column set. If any other test outside these paths fails because of the new columns, stop and report it.

## Docs

- `src/pharma_eval/scoring/scores.py`: add one bullet to the module docstring's column list for the two lenient columns.
- `docs/evaluation.md` or `docs/pipeline.md`: add one sentence to the place that lists the `scores.csv` columns, if such a list exists. Do not add a new section.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_scores_report.py tests/pharma_eval/test_scoring_cli.py tests/pharma_eval/test_lenient.py < /dev/null`.
- `uv run mypy src/pharma_eval/records.py src/pharma_eval/scoring/scores.py src/pharma_eval/scoring/cli.py < /dev/null`. Put its last line in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again. If it fails on the `eval` line budget, cut lines in the files you own without dropping any behavior, and report what you cut. Do not touch `scripts/b2/fast_checks.py`.
- Push `op/b3-lenient-wire` with `git push origin op/b3-lenient-wire`. Then run `uv run python scripts/b2/ci_wait.py op/b3-lenient-wire <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

size estimate: 90 changed lines.

## Rulings already made

- **No flag:** The data folder is the fixed constant `DATA = Path("data")`, like `PARITY`, because the plan names no flag. The tests patch the constant.
- **Columns, not a second file:** Both scores live in `scores.csv`, so the report and the pre-registration read one file.
- **Report:** No report table changes in this branch. The report's lenient rows come with Phase 4's harness items.
- **Data:** The tests write their parquet files under `tmp_path`. Never write under `data/`.
- **No dependency:** `pyarrow` is already a dependency. If the change seems to need a new one, stop. That is a hard limit.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only the test files named above, by file or node id.
- **B2 and MAIN:** never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-lenient-wire`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
