# Brief: r-plan-model

**Track:** R, step B-9 of proposal section 9, part 1: the plan file model, the run order, resume, the caps and the infra limit. **Branch:** `wp/r-plan-model`. **Written:** 2026-11-28T00:39:55Z by the lead. It starts after `wp/l-one-sql-tool` merges, because that branch owns `src/pharma_eval/agent/cli.py` until then.

## Goal

Build the pure logic the B2 runner needs, inside `pharma_eval.agent`, with no live call. The last R branch wires it into the `pharma-bench run --plan eval/plans/b2.yaml` command, which waits on BLK-3. Pay for the new code by deleting the old schedule and the freeze checks it replaces.

Read these first. They are the spec:

- `docs/plans/fix-benchmarking.md` section 6, the rows "`scripts/runs/*.sh` and their tests" and "Freeze files and block hash checks", and the paragraph "The runner" below the table.
- `docs/b2/design.md` sections 10.3 "Phase stops", 10.6 "Caps and the reserve", 12.1 "Phases" (the caps) and 12.2 "Run rules" (one worker, the order).

## Acceptance rules

1. **Plan model:** A Pydantic model validates a plan file. It names the phases, and for each phase its sections, its question ids, its arms, its seed, its workers and its cap in dollars. `workers` must be 1 (design 12.2 "One worker"). A plan that fails validation raises an error that names the field. One table-driven test over a valid fixture plan and its broken variants.
2. **Run order:** For one section, the question order is a seeded shuffle, and each question's arm runs go back to back, in an arm order drawn from the same seeded generator (design 12.2 "Order"). The same plan and seed give the same order every time. A different section of the same phase gets its own order. The test checks the order is the same on two calls, that the three runs of each question are adjacent, and that the arm order is not fixed across questions.
3. **Fixed run ids:** Each run has a fixed id built from the phase, the section, the arm and the question id. No two planned runs share an id. Keep `RunSpec` and its `run_id` if they fit, and change only what this rule needs.
4. **Resume:** Given the ids that already have a finished record, the pending runs are the planned runs without one, in plan order (design 10.3 "Resume"). The test uses a fixture `runs.jsonl` in `tmp_path`.
5. **Cap:** A phase whose recorded spend has reached its cap refuses to start. A running phase stops when the spend reaches the cap (design 10.3 "Cap stop"). One table-driven test.
6. **Infra limit:** A phase stops when its infra attempts, counting every earlier attempt of the phase's runs, reach 10% of its planned runs rounded down, with a minimum of 2. It also stops when 3 runs in a row end F1 after all their attempts (design 10.3 "Infra limit" and "Resume does not clear it"). Each stop gives its reason as one line of text. One table-driven test, with 120 planned runs giving 12 and 24 giving 2.
7. **Old schedule gone:** `build_schedule` and the `pharma-eval schedule` command are deleted. `pharma-eval run` and `dry-run` use the new order for a one-section plan built from their current options. Delete the freeze file and block hash checks in `src/pharma_eval/agent/cli.py` (`frozen_manifest_hash`, `check_holdout_key`, `check_layer_snapshots`) and their options and tests, because proposal section 6 replaces them with the input manifest that R part 2 adds.

## Paths

```paths
src/pharma_eval/agent/plan.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/cli_options.py
src/pharma_eval/agent/infra.py
```

The fast check adds the matching test folders. If you need a path outside this list, stop and report it. Do not touch `pyproject.toml`, `scripts/runs/` or anything under `src/pharma_eval/scoring/`. Do not add a module directly under `src/pharma_eval/`, because the exhaustive `eval-layers` contract would need a `pyproject.toml` line (BLK-3).

## Line budget

The eval package is far over its budget: about 8,700 source lines against 3,400. The fast check fails a branch that raises the package's source count. This branch must not raise it: the deletions in rule 7 pay for `plan.py`. If the count still rises, report the numbers and stop.

## Docs to update

The docstrings of the changed modules. No docs under `docs/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/r-plan-model` and run `uv run python scripts/b2/ci_wait.py wp/r-plan-model <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 150 added and 200 deleted source lines, and a net drop in test lines. At most about 400 changed lines.

## Rulings already made

- The committed `eval/plans/b2.yaml` with the O-26 values is written at the tag by Track R later. This branch tests on fixture plans in `tmp_path` only.
- The `pharma-bench` entry point and the section loop wait on BLK-3. Add no entry point and no new top-level module.
- The infra class rule in `src/pharma_eval/agent/infra.py` decides what counts as F1 (design 10.1). Reuse it. Do not write a second classifier.
- The input manifest, the tree check and the run record field that holds the manifest hash are R part 2, not this branch.
- The cap counts spend from the run records' cost field. Reuse `pharma_eval.agent.cost` and the existing record fields. Add no new cost source.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
