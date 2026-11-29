# Brief: r-bench-run

**Track:** R, step B-9 part 3: the `pharma-bench` command. **Branch:** `wp/r-bench-run`. **Written:** 2026-11-28T05:48:33Z by the lead.

## Goal

Add `pharma-bench run --plan <file>` in `src/pharma_eval/bench.py`, the one command proposal section 6 "The runner" names. It runs the plan's phases in order with the start checks, resume and stops that B-9 parts 1 and 2 built (`pharma_eval.agent.plan`, `pharma_eval.agent.manifest`). Add `pharma-bench manifest --plan <file>`, which writes the manifest with `write_manifest`. That command was cut from `r-input-manifest` and moved here (audit log, Later). Pay for it by deleting `pharma-eval run`, which the new command replaces.

The end-of-section steps (extract, score, audit, the section report and the go rules) are not in this branch. They follow in a later R branch, after Track S's `s-scores` merges. Here a phase runs all its sections and the next phase starts.

Read these first:

- `docs/plans/fix-benchmarking.md` section 6 "The runner".
- `docs/b2/design.md` section 10 (run classes, infra limit, cap stop, manifest stop, "No silent stop").
- `src/pharma_eval/agent/plan.py`, `manifest.py`, `runner.py`, `cli.py` and `cli_options.py`, and their tests.

## Acceptance rules

1. **Plan file:** The plan names everything a run reads, so `--plan` is the command's only option. Besides `phases`, the `Plan` model gains the manifest path, the eval question files, the holdout folder and the holdout question files under it. A holdout file outside the holdout folder fails validation. `pharma-bench run` also stops when the plan's holdout folder is not the manifest's `holdout_dir`.
2. **Start checks:** Before any backend connects, `run` loads the plan and the questions, checks every phase's question ids exist, and calls `check_manifest`. Any failure exits 2, and its reason is the last line printed.
3. **Phases and resume:** Phases run in plan order. Each phase writes under `<results root>/<phase name>/`, with its runs from `planned_runs` and only the ones `pending_runs` leaves. A phase with no pending runs is skipped. A rerun of the same plan starts no finished run again and needs no flag.
4. **Cap stop:** A phase whose earlier records already reach its cap does not start. A running phase stops after the record that reaches its cap. Both use `cap_stop`, and the command exits nonzero with its line last.
5. **Infra stop:** A running phase stops after the record that makes `infra_stop` fire over all the phase's attempts, earlier runs included, with `attempts_per_run` of `1 + harness.infra_retries`. The command exits 3 with its line last. A gateway refusal keeps today's exit 2.
6. **Manifest command:** `pharma-bench manifest --plan <file>` writes the plan's manifest with `write_manifest`, for HEAD and the plan's holdout folder, and prints its path.
7. **Old command gone:** `pharma-eval run`, its options and `--rerun-infra` are deleted, with any code only they used, such as `select_questions`, `Runner.failed_ids` or the `only_failed` path, if nothing else calls them. `pharma-eval dry-run` and `gateway-check` stay and work as before. Move the run setup `cmd_run` does today into one function that `bench.py` calls, rather than copying it. The `cmd_run` tests in `tests/pharma_eval/test_harness_environment.py` move to the new command.

Rules 4 and 5 go in one table-driven test over fake records. The tests use the fakes in `pharma_eval.agent.fakes` and `tests/pharma_eval/_harness_fakes.py`, and connect to nothing.

## Paths

```paths
src/pharma_eval/bench.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/cli_options.py
src/pharma_eval/agent/plan.py
src/pharma_eval/agent/manifest.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/
docs/pipeline.md
docs/walkthrough.md
```

`pyproject.toml` already has `pharma-bench = "pharma_eval.bench:main"`, and the `eval-layers` contract already lists `(bench)` as the top layer. Do not edit `pyproject.toml`.

**Line budget:** The eval package is over its source budget, so this branch must not raise the eval source count, and tests may add at most 1.2 lines per added source line. Report the source and test deltas. If the deletions in rule 7 do not cover the new code, cut the manifest command (rule 6) first and say so, then stop and report rather than widen the paths.

**Budget ruling (lead, 2026-11-28T06:11:00Z):** The first pass at 1aa1444 was eval source +102 and eval tests +180. The budgets stand, so the branch must end with eval source and eval tests each at or below the merge base count. Keep rule 6. Pay for the new code by deletion:

- `src/pharma_eval/agent/` is now in the paths, only to delete code that has no caller once this branch lands and to make `bench.py` smaller. Do not touch `src/pharma_eval/agent/prompts.py`, which `wp/l-metadata-graph` owns.
- In `tests/pharma_eval/`, delete tests that only covered deleted code, and fold repeated cases into existing table tests. Do not touch the files that other open branches change: `test_tools.py`, `test_extract.py`, `test_compare.py`, `test_run_facts.py`, `test_scores_report.py`, `test_scoring_cli.py`, `test_holdout_redaction.py`, `test_llm_gateway_cli.py` and `test_grader.py`.
- Every acceptance rule keeps its one test.
- The size stop counts added lines only from here: at most about 500 added. Deleted lines are not capped.

If a real pass still leaves either count above the base, stop and report the remaining gap with what you tried. The lead then writes a `blocked.md` entry for the budget.

## Docs to update

- The module docstrings of `bench.py` and `cli.py`.
- `docs/pipeline.md` and `docs/walkthrough.md`: the lines that name `pharma-eval run`, `--rerun-infra`, `--layer-snapshot` or the `schedule` command now name `pharma-bench run --plan` and the plan file. Keep each change to the lines that name them. `docs/runbooks/eval-and-teardown.md` describes the bash phase scripts and waits for the B-10 run script rows, so leave it.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/r-bench-run` and run `uv run python scripts/b2/ci_wait.py wp/r-bench-run <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 400 changed lines

## Rulings already made

- **No section loop yet:** Extract, score, audit, the section report and the go rules wait for `s-scores`. No placeholder hook for them.
- **No plan file for B2 yet:** `eval/plans/b2.yaml` needs the final question ids, so it is written after C-5. Tests use their own plan files under `tmp_path`.
- **Run scripts:** `scripts/runs/*.sh` still call `pharma-eval run`. Their tests use a stub, so they keep passing. The B-10 run script rows delete them. Do not touch `scripts/runs/`.
- **Exit codes:** Reuse `EXIT_CONFIG` (2) and `EXIT_INFRA` (3). A cap stop may take its own nonzero code in `bench.py`. Add no other exit code.
- **Workers:** The plan model keeps `workers: 1`. Runs go one at a time.
- **Imports:** `bench.py` is the top `eval-layers` layer, so it may import `pharma_eval.agent` and `pharma_eval.scoring`. It needs only `agent` here.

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
