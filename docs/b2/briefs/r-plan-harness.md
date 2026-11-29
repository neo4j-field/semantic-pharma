# Brief: r-plan-harness

**Track:** R, C-12, the second-model runs. **Branch:** `wp/r-plan-harness`. **Written:** 2026-11-29T00:38:01Z by the lead.

## Goal

Design section 10.6 and step C-12 run a second model on 5 hard eval questions, every arm, 3 runs each, and slot O-25 names that model. Today `pharma-bench run` and `pharma-bench manifest` always load `eval/config/harness.yaml`, which names Opus 5.5, so no plan can run another model. This branch lets a plan name the harness file it runs with. The C-12 plan then names the Sonnet 5.5 harness that `wp/r-extract-sample` adds at `eval/config/sonnet/harness.yaml`.

## Acceptance rules

1. The plan file in `src/pharma_eval/agent/plan.py` takes an optional top-level `harness` path. When it is left out, it is `eval/config/harness.yaml`, so every plan in use today keeps its meaning.
2. `pharma-bench run` and `pharma-bench manifest` both load the plan's `harness` file in place of the fixed path. The run records then carry that harness's model, and their cost uses that harness's prices. The manifest records that harness's run setup, so a plan's manifest hash pins its model. `arms.yaml` and `principals.yaml` still come from `eval/config/`.
3. Tests with no live call:
   - One table-driven test for the plan field: left out gives the default path, and a set path is kept.
   - One test that `manifest` writes the run setup of the plan's harness, with a harness file made in the test's temp folder.
4. The eval source line count and the eval test line count must not rise. The line budgets are pinned in `docs/b2/approval.md`. Pay for new lines by folding or removing code that this change makes redundant, or by tightening code under the paths below. A tightened line keeps its behavior and its message text and passes `ruff format`. Name each cut in the report with the reason it is safe.
5. `scripts/live/bench.py` does not change.

## Paths

```paths
src/pharma_eval/agent/plan.py
src/pharma_eval/agent/cli.py
src/pharma_eval/bench.py
tests/scripts/test_question_set.py
```

Lead ruling, 2026-11-29T00:46:13Z: `tests/scripts/test_question_set.py` is added so that `test_the_pilot_plan_runs_the_dev_set_in_one_phase` can expect the new default `harness` key. Change only that expected dict.

## Docs to update

- The module docstrings of `src/pharma_eval/agent/plan.py` and `src/pharma_eval/bench.py`, one line each.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/pharma_eval/agent < /dev/null`, or only the test files you change if that folder is slow.
- Push `wp/r-plan-harness` and run `uv run python scripts/b2/ci_wait.py wp/r-plan-harness <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 80 changed lines

## Rulings already made

- **Plan level, not phase level:** One plan runs one model. C-12 gets its own plan file and its own manifest, so G6 checks it against its own hash.
- **No new harness file here:** `wp/r-extract-sample` owns `eval/config/sonnet/harness.yaml`. The C-12 plan file comes later from the lead's Track R branch for the plan files.
- **The G4 prices stay:** `report.go_rules` keeps the default harness prices, because G4 covers only `p0`, which runs on the default model.
- **No live call:** Nothing calls a model or a warehouse in the tests.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/agent < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
