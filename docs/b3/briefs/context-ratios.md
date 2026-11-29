# Brief: context-ratios

Branch `op/b3-context-ratios`. Track: Phase 3, backlog 29. This branch covers metrics 7, 5 and 6 of the plan's "Context and cost, offline" section. The lead wrote this brief at 2026-11-29T17:34Z. It starts only after `context-cost` merges, because it builds on that branch's `RunContext` and Table 25, and it owns the same files. It is one of the four branches olliz's `eval` raise covers.

## Goal

Table 25 gains three more parts:
- per arm, accuracy per 1k billed tokens and per dollar;
- per arm, the wasted work per run: failed SQL, blocked calls and retries;
- per arm, how often replicates r1 and r2 of a question get the same strict score.

## Inputs, from structured fields only

- **Billed tokens:** These are the `end` event's `input + cache_read + cache_write + output`, read by `context-cost`'s raw-log reader.
- **Cost:** This is `context-cost`'s total cost per run, at the run's own model price.
- **Executed statements:** `RunRecord.executed_sql` holds one `ExecutedStatement` per statement that reached a platform. Each has `tool`, `step` and `error`.
- **Tool calls:** Each raw-log `tool` event has `step`, `tool` and `is_error`.
- **Attempts:** `runs.jsonl` holds every attempt, and `records.read_runs` reads them all. `scoring_files.runs` keeps only the latest attempt of each run.
- **Scores:** The `scores.csv` rows give `run_id`, `agent`, `question`, `replicate` and `strict`.

## Acceptance rules

1. **Accuracy per 1k tokens and per dollar (metric 7):**
   - **Ratios:** For each arm, accuracy per 1k tokens is mean strict divided by mean billed tokens over 1000. Accuracy per dollar is mean strict divided by mean cost. Each is a ratio of arm means, not a mean of run ratios.
   - **Test:** One table-driven test over the fixtures checks both ratios for each arm against a hand-worked value.
2. **Wasted work per run (metric 5):** The table gives three means per arm.
   - **Failed SQL:** These are `executed_sql` statements with `source == "agent"` and `error` set.
   - **Blocked calls:** These are raw-log `tool` events with `is_error` true and no `executed_sql` statement at the same `step` and `tool`. Such a call never reached a platform, for example a read-only guard refusal or a bad input.
   - **Retries:** These are the attempts after the first for each run, counted from `read_runs` over `runs.jsonl`.
   - **No message text:** No count reads error message text. Never add a regex over the excerpt.
   - **Test:** One table-driven test covers these cases:
     - a run with a platform SQL error;
     - a run with a guard refusal;
     - a run with neither;
     - a run with a second attempt.
3. **Consistency (metric 6):**
   - **Agreement:** For each arm, consistency is the share of questions with both an r1 and an r2 row whose two strict scores are equal. The table also gives the number of such questions.
   - **Missing replicate:** A question with only one replicate is left out and is not counted as a disagreement.
   - **No pairs:** An arm with no such question shows `n/a`.
   - **Test:** One table-driven test covers these cases:
     - a question where r1 and r2 agree;
     - a question where they disagree;
     - a question with only r1;
     - an arm with no pairs.
4. **Report:** `table_25` adds the three parts below its existing tables, in the order 7, 5 and 6, with one heading line each. It still takes the same arguments, so `cmd_report` does not change.
   - **Report test:** The existing Table 25 report test also checks one cell from each new part.
5. **Docs:** Add the three parts, with their definitions from rules 1 to 3, to Table 25 in the report section of `docs/evaluation.md`.

## Paths

```paths
src/pharma_eval/scoring/context.py
src/pharma_eval/scoring/report.py
tests/fixtures/scoring/context/
```

The matching `tests/pharma_eval/` files are added for you: `test_context.py` and `test_scores_report.py`.

## Docs

- `docs/evaluation.md`: Table 25, as in rule 5.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_context.py tests/pharma_eval/test_scores_report.py < /dev/null`.
- `uv run mypy src/pharma_eval/scoring/context.py src/pharma_eval/scoring/report.py < /dev/null`. Branch checks do not type-check `src/pharma_eval` outside the kit folders, so put its last line in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-context-ratios` with `git push origin op/b3-context-ratios`. Then run `uv run python scripts/b2/ci_wait.py op/b3-context-ratios <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Budget

`eval` is inside olliz's four-branch raise, and this branch's estimate is part of it. If the fast check fails on the `eval` budget, cut lines. Never move code into `scripts/` to dodge the budget.

size estimate: 150 changed lines, +70 source and +80 test lines net, plus the fixture edits.

## Rulings already made

- **Blocked calls:** A blocked call is a failed tool call with no executed statement at its step. This uses only structured fields and needs no text match.
- **Retries:** Retries are the infra attempts the runner records. A model that rewrites its SQL after an error is counted under failed SQL or blocked calls, not as a retry.
- **Consistency:** Consistency uses the strict score only, as the plan says.
- **Not in this branch:** Metric 3 (platform cost) and metrics 4 and 8 go in `context-precision`, the last branch olliz's raise covers. Add no platform-cost, precision or small-model rows here.
- **No B2 data:** Builders never get B2 records or results. The lead runs the new parts on the archived B2 records after the merge.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and main:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-context-ratios`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
