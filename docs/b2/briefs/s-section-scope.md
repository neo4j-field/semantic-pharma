# Brief: s-section-scope

**Track:** S, pre-tag items S-2, S-3, S-4, S-5 and S-9. **Branch:** `wp/s-section-scope`. **Written:** 2026-11-29T01:45Z by the lead.

## Goal

The go rules and the infra stop are scoped per phase, but B2 runs per section. The `b2` phase in `eval/plans/b2.yaml` has two sections, `b2a` and `b2b`, and `pharma-bench run --plan` runs one section per call.

- **S-2, critical:** `go_rules` in `src/pharma_eval/scoring/report.py` takes `planned_runs(phase, asked)` across both sections. So G2 fails after B2.a, because B2.b has no records yet, and the G1 limit is phase-wide.
- **S-3:** `bench.py` passes `len(planned)` for the whole phase to `plans.infra_stop`, with every record of the phase.
- **S-4:** `pending_runs` treats a run whose every attempt ended in an infra error as not done, so the phase can never move past its section.
- **S-5:** An infra attempt records no spend, though it may have used tokens.
- **S-9:** `infra_stop` in `src/pharma_eval/agent/plan.py` checks `in_a_row == F1_IN_A_ROW`.

Write the fixture tests first, then the code.

## Acceptance rules

1. **Go rules per section (S-2):** `go_rules` scores each (phase, replicate) that has records as its own row group, labelled with the phase name and the section name from `phase.sections`. G1, G2, G3 and G6 use only that section's planned runs and records. G4 stays P0 only.
2. **Infra stop per section (S-3):** In `bench.py` and in `go_rules`, the infra count, its limit and the in-a-row check use only the current section's planned runs and its records.
3. **Exhausted runs (S-4):** A run is exhausted when it has `1 + infra_retries` attempts and every one ended in an infra error.
   - For moving to the next section, `pharma-bench run` counts an exhausted run as done.
   - G2 still fails a section with an exhausted run, as now.
   - **Resume:** `pharma-bench run --plan <plan> --resume <section>` reruns only that section's exhausted and unfinished runs, then stops. Its spend is capped by `RESERVE_USD = 50` in `plan.py`, from design section 10.6, and counts only the records this call writes. Without `--resume`, nothing reruns an exhausted run.
4. **Infra attempt spend (S-5):** If the agent loop exposes the partial usage of an attempt that ends in an infra error in about 30 changed lines, record it in that attempt's `cost_usd`, so the cap counts it. If it does not, the cap check charges each infra attempt at the mean `cost_usd` of the section's finished runs so far, and the go rules section prints one line that says so. Say in the report which one you built and why.
5. **In a row (S-9):** The consecutive-failure check is `in_a_row >= F1_IN_A_ROW`.
6. **Plan file:** Remove CQ04 from the `b2` phase's `questions` in `eval/plans/b2.yaml`. It is dropped from the scored set, and `pharma-bench run` refuses a plan that names an id the question files do not hold. Change nothing else there.
7. **Tests:** Use a two-section fake plan fixture, because P0 has one section. Use synthetic records only.
   - Rule 1 gets one table-driven test: after section 1 only, the section 1 rows pass G2 and no section 2 row appears. After both, each section has its own rows.
   - Rules 2 and 5 share one table-driven test of `infra_stop` on a section's records, including 3 and 4 exhausted runs in a row.
   - Rule 3 gets one table-driven test: an exhausted run lets the next section start, G2 fails it, and `--resume <section>` reruns it and stops at the reserve.
   - Rule 4 gets one test for the path you built.
   - Extend `tests/pharma_eval/test_plan.py`, `tests/pharma_eval/test_bench.py` and `tests/pharma_eval/test_scores_report.py`. Add no new test file if one of those fits.
8. **Size and scope:** `scripts/live/bench.py` does not change. Its CLI call must still work with the new option left off. Nothing under `semantic/` changes. The fast check caps test lines added at 1.2 per source line added.

## Paths

```paths
src/pharma_eval/agent/plan.py
src/pharma_eval/bench.py
src/pharma_eval/scoring/report.py
src/pharma_eval/agent/runner.py
eval/plans/b2.yaml
src/pharma_eval/agent/
src/pharma_eval/records.py
src/pharma_eval/questions.py
tests/pharma_eval/test_loop_runner.py
tests/pharma_eval/test_tools.py
tests/pharma_eval/test_infra.py
tests/pharma_eval/test_harness_tools.py
tests/pharma_eval/_gateway_fakes.py
tests/pharma_eval/test_llm_gateway.py
tests/pharma_eval/test_llm_gateway_auth.py
tests/pharma_eval/test_llm_gateway_cli.py
docs/pipeline.md
```

The paths after `eval/plans/b2.yaml` were added at 2026-11-29T02:35Z, for cuts only, under Return 1. `src/pharma_eval/agent/manifest.py` is not yours, because `wp/s-score-normalize` owns it.

**Test file owners, 2026-11-29T02:07Z:** Three branches are open in `tests/pharma_eval/` at once. This branch owns `test_plan.py`, `test_bench.py` and `test_scores_report.py`, plus `tests/scripts/test_live_bench.py`. `wp/s-prompt-shape` owns `test_loop_runner.py`, `test_prompts.py`, `test_tools.py`, `test_infra.py`, `test_harness_tools.py`, `_gateway_fakes.py` and the `test_llm_gateway_*.py` files. `wp/s-score-normalize` owns the rest. Pay for new lines under the pinned eval budgets with cuts in your own files, each keeping its behavior and message text.

`runner.py` is listed only for rule 4's partial usage path. Leave it unchanged if you build the other path.

## Docs to update

- The module docstrings of `plan.py` and `bench.py`, and the `go_rules` docstring, where the behavior they describe changes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/pharma_eval/test_plan.py tests/pharma_eval/test_bench.py tests/pharma_eval/test_scores_report.py tests/scripts/test_live_bench.py < /dev/null`.
- Push `wp/s-section-scope` and run `uv run python scripts/b2/ci_wait.py wp/s-section-scope <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 300 changed lines. Stop and report at 400.

## Rulings already made

- **Scope:** This branch covers items S-2, S-3, S-4, S-5 and S-9 from daz's ruling received at 01:42:48Z, settled with toq. It is not a layer change.
- **Resume cap:** The resume's cap is the $50 reserve, as daz ruled. It is an extra cap on top of the section's own cap.
- **No live call:** The tests use simulated records and fakes. Nothing calls a model or a warehouse.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area, `runs-local/` or `eval/results/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.
- **Return 1, 2026-11-29T02:35Z:** The tip 80ecd27 is 36 eval source lines and 45 eval test lines over the budgets. The budgets are pinned in `docs/b2/approval.md`, so they do not rise.
  - **Merge first:** Run `git merge b2` now, as the lead asks, because b2 holds the `wp/s-prompt-shape` code.
  - **Cut paths:** `wp/s-prompt-shape` has merged. Its test files, the rest of `src/pharma_eval/agent/` except `manifest.py`, and `records.py` and `questions.py` are now yours, for cuts only, as in the paths block. Each cut keeps its behavior, its checks and its message text, and the report names each one.
  - **Kinds of cut:** In source, joining wrapped lines, folding a docstring and removing dead lines are all allowed. In tests, prefer whole-line deletions that remove no check, such as comments, section markers and docstring lines, because a joined line counts as an added test line under the 1.2 ratio. Merging tests that cover different rules is not allowed.
  - **Resume after an infra stop:** This is the gap you found, and it is a bug in rule 3. Under `--resume`, the infra count, its limit and the in-a-row check use only the records this call writes, as the reserve cap does. Add one row to the rule 3 table for it.
  - **Runner docstring:** Fix the line that says a restart reruns the runs whose last attempt failed, so it matches bench now.
  - **Return check:** Run `ci_wait.py ... --checked <the sha of your b2 merge commit>`, because that is the merge the lead asked for.
  - The other follow-ups stand as reported. The untestable `>=`, the reserve stop wording and rule 3's G2 test place need no change.
- **Fix round 1, 2026-11-29T02:52Z:** The review of 8860141 asked for changes. The lead sends the findings word for word. Rulings:
  - **Findings 1, 2 and 3:** Fix them as the reviewer says. Add the `infra_retries=1` row to the existing rule 3 table, and set `infra_retries=0` in the existing G2 test.
  - **Stale docs:** `docs/pipeline.md` is added to the paths block, for its two lines on rerun and the infra stop only.
  - **G1 after a resume:** This is not built here. The lead logs it under "Later" and tells the operator.
  - **Added finding 4, daz and toq ruling, received 2026-11-29T02:58Z:** A G2 resume after a cap stop is dead. On a resume, `check()` still runs `plans.cap_stop(phase, records, place)` on all the section's records. So a section stopped at its cap stops again at the first check and never uses the reserve. Design 10.6 says the reserve is the resume's cap. Fix: on a resume, check only the reserve cap, for example `line := (spare if resume else plans.cap_stop(phase, records, place))`. Add one row to the existing rule 3 table, where a section at its cap resumes and stops at the reserve. That is about +1 source line net.
  - **Return check:** Run `ci_wait.py ... --checked 8860141e2b4557f8a29bec03a6d671e11574ff78`.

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
- Add no option, flag, setting, abstraction or process that the plan does not name. The `--resume` option is named by daz's ruling.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/test_plan.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
