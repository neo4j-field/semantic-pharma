# Brief: r-run-sections

**Track:** R, C-9 to C-11, the B2 run plan. **Branch:** `wp/r-run-sections`. **Written:** 2026-11-29T00:50:40Z by the lead.

## Goal

Design section 12.1 gives P0 a $25 cap, and B2.a and B2.b $60 each. Line 545 says the runner reads the caps from `eval/plans/b2.yaml` and enforces each one. Section 12.2 says that after each section the scores, the audit and the go rules run, and the next section starts only when the go rules pass. Today there are three gaps:

- `pharma-bench run` runs every phase and section of a plan in one call, so no scoring step can come between two sections.
- `cap_stop` sums the spend of the whole phase, so B2.a and B2.b in one phase would share one cap.
- There is no `eval/plans/b2.yaml`.

B2.a and B2.b must be two sections of one phase. Report table 12 compares two sections within one results folder, and each phase gets its own folder.

## Acceptance rules

1. `pharma-bench run --plan <file>` runs only the first section that has a pending run. It looks at the phases in plan order, and within each phase at its sections in order. It then exits 0. Its last line on stdout is `section done: <phase> <section>`. When no run is pending, it prints `plan done` and exits 0. A cap stop and an infra stop work as today, with the same exit codes and stop lines. The lead runs the four `pharma-score` steps and the go rules between calls.
2. `Phase.cap_usd` is the cap of each section of the phase. `cap_stop` sums only the records of the section being run, which are the records whose `replicate` is that section's place in the phase. A phase with one section behaves as today. The stop line text is unchanged. The `cap_usd` field and `cap_stop` docstrings say "per section".
3. A new `eval/plans/b2.yaml` holds the following:
   - `manifest: runs-local/b2/b2-manifest.json`, `questions: []`, and `holdout_dir: /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/run`.
   - `holdout_questions`, which lists `dev.yaml` and then `scored.yaml` in that folder.
   - No `harness` key, so the plan uses the default harness.
   - Phase `p0`, with sections `[s1]`, arms `[W, D, N]`, seed `1795913405`, `workers: 1` and `cap_usd: 25`. Its 8 dev questions are CQ03, CQ08, CQ14, CQ21, GQ08, GQ12, GQ16 and GQ23.
   - Phase `b2`, with sections `[b2a, b2b]`, arms `[W, D, N]`, seed `1795913405`, `workers: 1` and `cap_usd: 60`. Its 40 scored questions are CQ01, CQ02, CQ04, CQ05, CQ06, CQ07, CQ09, CQ10, CQ11, CQ12, CQ13, CQ15, CQ16, CQ17, CQ18, CQ19, CQ20, CQ22, CQ23, CQ24, GQ01, GQ02, GQ03, GQ04, GQ05, GQ06, GQ07, GQ09, GQ10, GQ11, GQ13, GQ14, GQ15, GQ17, GQ18, GQ19, GQ20, GQ21, GQ22 and GQ24.
   - A two-line comment at the top, as `eval/plans/pilot.yaml` has, naming design section 12.1 for the caps.
4. The tests:
   - Extend `test_phases_run_in_order_and_a_rerun_starts_no_finished_run` in `tests/pharma_eval/test_bench.py` to a plan with one phase of one section and one phase of two sections. Successive calls run one section each, print `section done: ...` last, and end with `plan done`.
   - Extend the `test_a_phase_stops_at_its_cap_and_its_infra_limit` table with one row where the spend of section 1 has reached the cap, and section 2 still runs.
   - Add one test that loads `eval/plans/b2.yaml`. It checks the phase names, the sections, the question counts of 8 and 40, the arms, the seeds and the caps, and that the two phases share no question id.
5. The eval source line count and the eval test line count must not rise. The line budgets are pinned in `docs/b2/approval.md`. Pay for new lines by tightening code under the paths below. A tightened line keeps its behavior and its message text and passes `ruff format`. Name each cut in the report with the reason it is safe.
6. `scripts/live/bench.py` does not change.

## Paths

```paths
src/pharma_eval/agent/plan.py
src/pharma_eval/bench.py
eval/plans/b2.yaml
docs/pipeline.md
docs/runbooks/eval-and-teardown.md
```

## Docs to update

- The usage lines in the `bench.py` module docstring.
- `docs/pipeline.md` and `docs/runbooks/eval-and-teardown.md`, with one line each saying that `run` stops after each section.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/pharma_eval/test_bench.py tests/pharma_eval/test_plan.py < /dev/null`.
- Push `wp/r-run-sections` and run `uv run python scripts/b2/ci_wait.py wp/r-run-sections <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 150 changed lines

## Rulings already made

- **One section per call:** This is the least code that lets the scoring and go rules run between sections. The lead runs the steps through `scripts/live/bench.py`, which already allows `run` and the four `pharma-score` steps.
- **The cap is per section:** This follows design 12.1's $60 for each of B2.a and B2.b. The pilot and P0 have one section, so nothing changes for them.
- **P0 and B2 share one plan file and one manifest:** Run records match the tag manifest by G6, so both phases name the same manifest. The lead writes it once at C-8.
- **The seed fills slot O-26:** The lead read it from the clock at 00:50Z. `planned_runs` mixes the phase name into the seed, so the two phases still get different orders.
- **C-12 is not here:** Its plan file needs the O-25 draw and the Sonnet harness, so it comes in a later branch.
- **The infra stop stays per phase.**
- **Never:** Never read the sealed area or `runs-local/`. The plan file names the sealed folder, but your test loads only the plan file, not the folder. Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/test_bench.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
