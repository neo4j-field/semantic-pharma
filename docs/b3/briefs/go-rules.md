# Brief: go-rules

Branch `op/b3-go-rules`. Track: Phase 3, seed list item "Go rules", backlog item 1 in `docs/b3/backlog.md`. Tag D: B3 fixes the code, and the B2 report only discloses the gap.

## Goal

`go_rules` in `src/pharma_eval/scoring/report.py` checks each plan section's records. It has two gaps today:

- A section with no records is skipped by `if not tried: continue`, so the go rules table hides it.
- G1 runs `infra_stop` over every attempt in the section. That includes the exhausted attempts from before a `pharma-bench run --resume`. So a section whose resume passed still fails G1.

`bench.py`'s own stop check counts only the records the resume call writes (`mine = records[old:]`). The report should agree with it.

## Acceptance rules

1. **An empty section shows a row:**
   - When a phase has records in `d` but one of its sections has none, the table shows that section's rows. G2 reads FAIL, with a reason that says the section has no records.
   - The failed list holds that line.
   - A phase with no records in `d` at all adds no rows, as today. `d` holds one phase's results, so other phases' sections must not show up as FAIL.
2. **G1 counts only the last resume's attempts:**
   - The records do not mark where a resume started, and you add no record field. The start comes from the records themselves.
   - Walk the section's records in order and count each run's infra attempts. A record for a run that already has `1 + infra_retries` infra attempts can only come from `--resume`, so it starts a new resume. Reset the counts there.
   - G1 runs `infra_stop` on the records from the last resume start onward, or on all of them when there was no resume.
   - G2, G3 and G6 still read every record, as today.

Rule 2 has edge cases: no resume; one resume that passes; one resume that stops again; two resumes, the last of which passes. Put them in one table test.

## Paths

```paths
src/pharma_eval/scoring/report.py
```

Tests go in the existing `tests/pharma_eval/test_scores_report.py`, built from its existing record helpers. If it needs a fixture, put it under `tests/`. Docs: update the `go_rules` docstring and the module docstring line, if either says what G1 counts. No other doc changes.

## Checks

- Run `timeout 300 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Run `uv run python scripts/b2/ci_wait.py op/b3-go-rules <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI is expected to fail on exactly one test, `tests/scripts/test_b3_bootstrap.py::test_the_b3_approval_record_is_approved_and_pins_the_kit`. That failure names only pinned-hash drift in `scripts/b2/launch.py` and `scripts/b2/watcher.py`, and maybe the plan, `eval/config/batches/b3.yaml` or `scripts/b2/batch_config.py`. That is BLK-4, the operator's pending re-pin, and it is accepted. Any other failure is yours.

size estimate: 80 changed lines.

## Rulings already made

- Find the resume start from the records. Add no `RunRecord` field, because B2's records have no such field and a rescore reads them.
- Reuse `pharma_eval.agent.plan.infra_stop` as it is. Do not change `plan.py` or `bench.py`.
- If the resume start the records show could put records from the same resume call before it, do not handle that. A resume reruns the exhausted runs, and the rule above finds the first one. Note it in your report.
- No option, no flag and no new dependency.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-go-rules`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
