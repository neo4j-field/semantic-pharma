# Brief: extract-cap

Branch `op/b3-extract-cap`. Track: Phase 3, backlog item 16 in `docs/b3/backlog.md`, pretag finding S-10: "Extraction spend is not charged to the section cap in code. Only `--max-calls` limits it."

## Goal

`pharma-score extract` calls the AI Gateway once per run that needs an extraction. Today only `--max-calls` limits it, and the B2 lead added the extract spend to the run log by hand. This branch charges each extraction's priced usage to the section cap in code. A section is one phase and one replicate, as `plan.cap_stop` reads it, and its cap is the phase's `cap_usd` in the batch plan.

## Acceptance rules

1. **The plan:** `pharma-score extract` takes a required `--plan <plan>`, the same batch plan file `pharma-score report --plan` reads. It reads the caps from it with `load_plan`. `--sample` keeps its own meaning.
2. **The charge:** before each extraction call, extract adds up the section's spend: the `cost_usd` of that section's run records, plus the extraction usage of every row already in `extract.jsonl` and in the sample file for runs of that section, plus the rows this call has written. Price usage with `cost.cost_usd` and the harness `prices`, as `report.go_rules` does. Reuse `plan.cap_stop` for the check and its stop line if its signature fits. If it does not fit, keep the same line format.
3. **The stop:** when the section's spend reaches its cap, extract makes no further call for that section's runs. It prints the cap stop line on stderr and exits with the cap stop code that `pharma-bench` uses, `EXIT_CAP` in `src/pharma_eval/bench.py`. Import the constant rather than writing a second one. The rows already written stay in the file.
4. **Under the cap:** a section under its cap extracts as today, and `--max-calls` still refuses before any call.

Test rules 2 to 4 in one table-driven test in `tests/pharma_eval/test_scoring_cli.py`, with the existing fake gateway and no live call. Give it these rows: a section under its cap extracts every run; a section whose run spend alone reaches the cap makes no call and exits with the cap code; a section that crosses the cap partway stops after the call that crossed it; and earlier `extract.jsonl` rows count toward the cap. Rule 1 needs no test of its own beyond those rows.

## Paths

```paths
src/pharma_eval/scoring/cli.py
tests/pharma_eval/test_scoring_cli.py
docs/runbooks/eval-and-teardown.md
docs/evaluation.md
docs/pipeline.md
docs/walkthrough.md
```

Do not touch any other test file. `tests/pharma_eval/test_compare.py`, `test_scores_report.py` and `scores_fixtures.py` belong to the open branch `op/b3-relaxed-parse`, and `tests/pharma_eval/test_route.py` belongs to `op/b3-route-metric-views`. Do not touch `tests/scripts/test_b3_bootstrap.py` or `tests/scripts/test_run_scripts.py`. If you need a change in `src/pharma_eval/agent/plan.py`, `cost.py` or `bench.py`, stop and report it. Do not make the change.

**Docs:** In each doc above that shows a `pharma-score extract` command line, add `--plan <plan>` to it, and add one clause to the `cli.py` module docstring. Change no other doc text. `scripts/live/bench.py` passes the arguments through unchanged, so it needs no change.

## Checks

- Run only the test file you touch: `timeout 600 uv run pytest tests/pharma_eval/test_scoring_cli.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Then run `uv run mypy src/pharma_eval/scoring/cli.py < /dev/null` and `uv run mypy tests/pharma_eval/test_scoring_cli.py < /dev/null`. Put each last line in the report.
- Push `op/b3-extract-cap`, then run `uv run python scripts/b2/ci_wait.py op/b3-extract-cap <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 120 changed lines, counting the cuts.

## Rulings already made

- **One flag:** `--plan` is the only new flag. Add no dollar flag, no setting and no new file.
- **No live spend:** the test uses the fake gateway. Nothing in this branch calls a model.
- **Line budget:** package `eval` is over its pinned budget, so this branch must be net zero or less in both `eval` source and `eval` tests. Pay for the new lines with behavior-preserving cuts in `cli.py` and `test_scoring_cli.py`, and list each cut in your report with its file and what it was. Do not pack lines to save lines: no joined statements and no lost names.
- **Test ratio:** the fast check allows at most 1.2 added test lines per added source line. A cut you rewrite counts as added lines. Plan the test to fit, with rows in one table test.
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
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-extract-cap`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
