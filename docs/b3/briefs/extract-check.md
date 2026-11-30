# Brief: extract-check

Branch `op/b3-extract-check`. Track: O6, the validity fixes. The lead wrote this brief at 2026-11-30T14:37Z. The merge base is the `b3` tip the builder starts from, and the builder reports it.

This is the extractor blind check, the user's decision 7. Pre-registration `docs/b3/preregistration.md`, section "Extractor check", says: "A reader who cannot see the arm checks each run in `extract-sample.jsonl` against its extracted values. The report gives the extractor error rate and the failed quote count per arm, beside the tested rows. Both are descriptive. The final answer block does not change." Read that section and `docs/b3/review-v2.md` rank 5 first.

Today the reader has no blind view: the transcripts name the arm. This branch adds the sheet the reader works from and the report table that reads the verdicts back. The read itself runs after the batch, outside this branch.

## Goal

A blind reader can check each sampled extraction without seeing its arm, and the B3 report gives each arm's extractor error rate and failed quote count.

## Acceptance rules

1. **The blind sheet:** A new `pharma-score check-sheet` subcommand writes `extract-check-sheet.jsonl` in the results folder. It has one row per run in `extract-sample.jsonl`. Each row holds an `item`, the first 12 hex characters of the SHA-256 of the run id, the final answer scrubbed exactly as the extractor saw it, each fact's name and the neutral prompt the extractor saw, and the values the sample extraction gave. Rows are sorted by `item`. A row holds no run id, arm, question id, tool name, key value or transcript text beyond the scrubbed answer.
2. **The verdicts:** The reader writes `extract-check.csv` in the results folder, with the columns `item` and `verdict`, where `verdict` is `right` or `wrong`. `wrong` means at least one extracted value differs from what the answer states. The report reads the file through a small Pydantic model. An unknown item, an unknown verdict or a sampled item with no verdict raises `ConfigError`.
3. **The report table:** For a B3 folder, the report adds an "Extractor check" table beside the B3 families. It has one row per arm: the sampled runs, the wrong verdicts, the error rate as wrong over sampled, and the failed quote count summed over all of that arm's runs from `scores.csv`. With no `extract-check.csv`, the error cells read "not checked" and the failed quotes still show. A B2 folder's report does not change.

## Tests

- Rule 1: one table-driven test over a fixture folder with runs of two arms. Its rows check that the sheet has one row per sampled run, that the scrubbed answer is there, and that no row holds a run id, an arm name, a question id or a scrubbed tool name.
- Rule 2: one table-driven test whose rows are a good file, an unknown item, an unknown verdict and a missing item.
- Rule 3: one test of the table, with verdicts and without them. Extend `tests/pharma_eval/test_b3_families.py` if it already builds a B3 folder.

## Paths

```paths
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/report.py
tests/pharma_eval/test_scoring_cli.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/test_b3_families.py
tests/pharma_eval/scores_fixtures.py
docs/runbooks/eval-and-teardown.md
```

Touch no other file. In the runbook, add the check sheet and the verdict file as one step after the sample extraction.

## Checks

- Run only the test files you touch, for example `timeout 900 uv run pytest tests/pharma_eval/test_scoring_cli.py tests/pharma_eval/test_b3_families.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-extract-check` with `git push origin op/b3-extract-check`. Then run `uv run python scripts/b2/ci_wait.py op/b3-extract-check <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA and the tip SHA.
- One sample sheet row from the test fixture.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 150 changed lines.

## Rulings already made

- **No prompt change:** The extractor's prompt and final answer block do not change.
- **No new sample:** The sheet reads the existing `extract-sample.jsonl`. `SAMPLE` and `sample_runs` do not change.
- **Descriptive only:** The table is outside Holm's correction and has no p-value or range.
- **One verdict per run:** The verdict is per run, not per fact.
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
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-extract-check`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
