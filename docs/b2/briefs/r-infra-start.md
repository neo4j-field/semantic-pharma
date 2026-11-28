# Brief: r-infra-start

**Track:** R, B-9 runner follow-up. **Branch:** `wp/r-infra-start`. **Written:** 2026-11-28T08:41:17Z by the lead.

## Goal

A phase whose earlier records already reach its infra limit stops before it starts a run. Today `pharma-bench run` checks the infra stop only after each new record, so on every resume it pays for one more run before it stops. Design 10.3 says a resume does not clear the infra count.

Read these first:

- `docs/b2/design.md` section 10.3 (the infra limit and resume).
- `src/pharma_eval/bench.py` (`_run_phase`) and `src/pharma_eval/agent/plan.py` (`cap_stop`, `infra_stop`).
- `tests/pharma_eval/test_bench.py` (`test_a_phase_stops_at_its_cap_and_its_infra_limit`).

## Acceptance rules

1. **Stop at phase start:** When a phase's earlier records already make `infra_stop` fire, `pharma-bench run --plan` exits 3 with the infra stop line last on stderr and starts no run. Add one row to the existing table in `test_a_phase_stops_at_its_cap_and_its_infra_limit`: two earlier infra records, and 0 new runs.

## Paths

```paths
src/pharma_eval/bench.py
```

The test goes in `tests/pharma_eval/test_bench.py`.

**Line budget:** The eval package is over its line budget, so this branch must not raise the eval source count or the eval test count. One way in `bench.py` is one local function that runs both stop checks, called at phase start and in `on_record`. Pay for the new test row by deleting a line in `test_bench.py` that checks nothing another line does not already check. Name it, and the line that still covers it, in your report. If you cannot pay in full, stop and report before you push.

## Docs to update

None. The `bench.py` module docstring stays true.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_eval/test_bench.py < /dev/null`.
- Push `wp/r-infra-start` and run `uv run python scripts/b2/ci_wait.py wp/r-infra-start <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 15 changed lines

## Rulings already made

- **G6 is not in this branch:** On a resume, the runner already refuses records whose `manifest_hash` differs from the manifest (`Runner._check_batch_inputs`). The G6 go rule check over a section's records goes with the section report code in a later R branch. Do not bring back `g6_mismatches` here.
- **Same stop line:** The stop at phase start prints the same line `infra_stop` returns, with the same exit code 3.
- **Cap stop unchanged:** The cap stop at phase start already works. Do not change its behavior.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_bench.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
