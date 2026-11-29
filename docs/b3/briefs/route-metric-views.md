# Brief: route-metric-views

Branch `op/b3-route-metric-views`. Track: Phase 3, backlog item 18 in `docs/b3/backlog.md`, pretag finding S-1 point 4. B2's pretag review, condition 2, says: "`route.py` reads a committed mapping file from metric view to source tables, with no import of `pharma_semantic.databricks`, and a test checks the file against the compiled metric views."

## Goal

`route.py` scores route recall and decoy use from the tables a run's SQL reads. A read of a metric view, such as one in `pharma_semantic.metrics`, counts today as a read of the view only. So arm D route recall and decoy use are undercounted when the agent or Genie reads a metric view. This branch adds a committed map from each metric view to its source tables, and `route.py` counts a metric view read as a read of those tables.

## Acceptance rules

1. **The map:** a new data file, `eval/config/metric_view_sources.yaml`, maps each metric view's fully qualified lower-case name to the sorted fully qualified lower-case names of the tables its `source` SQL reads. It covers every metric view the compile step builds.
2. **The read:** in `route.py`, a read of a table that the map names counts as a read of each of its source tables, in place of the view itself. This holds for route recall, for decoy use and for the crossing label. Every other read scores as today. `route.py` loads the file once, in the same way `_certified` caches its files. A missing or bad file raises a `ConfigError`. `route.py` keeps its import contract: no import of `pharma_semantic.databricks`. Test it with rows added to the existing route table test in `tests/pharma_eval/test_route.py`. Add one row where a metric view read gives full recall, one where it reads a decoy, and one plain table read that is unchanged.
3. **The check:** one test builds the map from the metric views the compile step makes and asserts that it equals the committed file. If the committed YAML under `semantic/databricks/metric_views/` is that compile output, parse each view's `source` from it with the `compare` parse that `route.py` uses. The test may import `pharma_semantic.databricks`, because the contract binds only `pharma_eval.scoring`. A changed view then fails the test until the file is updated.

## Paths

```paths
src/pharma_eval/scoring/route.py
eval/config/metric_view_sources.yaml
tests/pharma_eval/test_route.py
```

Do not touch any other test file. `tests/pharma_eval/test_compare.py`, `test_scores_report.py` and `scores_fixtures.py` belong to the open branch `op/b3-relaxed-parse`, and `tests/pharma_eval/test_scoring_cli.py` belongs to `op/b3-extract-cap`. Do not touch `tests/scripts/test_b3_bootstrap.py` or `tests/scripts/test_run_scripts.py`. If the work needs a change in `compare.py`, `scores.py`, `report.py`, `pyproject.toml` or any `semantic/` file, stop and report it. Do not make the change.

**Docs:** In the `route.py` module docstring, add one sentence saying that a metric view read counts as its source tables. No other doc.

## Checks

- Run only the test file you touch: `timeout 600 uv run pytest tests/pharma_eval/test_route.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Then run `uv run mypy src/pharma_eval/scoring/route.py < /dev/null` and `uv run mypy tests/pharma_eval/test_route.py < /dev/null`. Put each last line in the report.
- Push `op/b3-route-metric-views`, then run `uv run python scripts/b2/ci_wait.py op/b3-route-metric-views <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 120 changed lines, counting the cuts and the data file.

## Rulings already made

- **Scoring only:** the map changes route recall, decoy use and the crossing label. The strict score, the go rules and every other column stay as they are.
- **No rescore here:** the offline B2 rescore with this map runs after the merge, outside this branch. Its output is a disclosure for the B2 report only, because B2 scores are frozen.
- **Line budget:** package `eval` is over its pinned budget, so this branch must be net zero or less in both `eval` source and `eval` tests. Pay for the new lines with behavior-preserving cuts in `route.py` and `test_route.py`, and list each cut in your report with its file and what it was. Do not pack lines to save lines: no joined statements and no lost names.
- **Test ratio:** the fast check allows at most 1.2 added test lines per added source line. A cut you rewrite counts as added lines. Plan the tests to fit, with rows in the existing table test.
- If you cannot reach CLEAN without changing behavior or dropping a rule's test, stop and report what blocks you.
- **Size stop line:** stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own test file, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-route-metric-views`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
