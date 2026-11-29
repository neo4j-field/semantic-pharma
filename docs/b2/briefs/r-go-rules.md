# Brief: r-go-rules

**Track:** R, B-9, the go rule checks. **Branch:** `wp/r-go-rules`. **Written:** 2026-11-28T22:49:03Z by the lead.

## Goal

Design section 10.4 names the go rules, and design section 15 says that after each section the runner extracts, scores, audits, writes the section report and checks the go rules. No code checks them today. This branch adds that check to `pharma-score report`. The check runs offline, on the records, `extract.jsonl` and the plan, and it is tested on simulated records.

The rules, from design 10.4:

- **G1:** No infra-limit stop. Reuse `infra_stop` in `src/pharma_eval/agent/plan.py`, over every attempt of the phase in run order.
- **G2:** Every planned run has a finished record. Reuse `planned_runs` and `finished_ids` in `plan.py`.
- **G3:** Every run that needs an extraction has an `extract.jsonl` row. Reuse `scores.needs_extract`.
- **G4, for P0 only:** The mean cost per run is at most $0.37. That cost includes extraction. A run's cost is its record's `cost_usd`, plus its extraction row's usage priced with the harness prices from the default harness config, through `pharma_eval.agent.cost.cost_usd`. A phase is P0 when its plan name is `p0`.
- **G6:** Every run record's `manifest_hash` matches the plan's manifest, read the same way `pharma-bench run` reads it in `src/pharma_eval/agent/cli.py`.

G5 is the leak scan at the tag, in `scripts/b2/leak_scan.py`. It stays out of this branch.

## Acceptance rules

1. `pharma-score report` takes a required `--plan <plan file>` and checks each phase in the plan that has records in `--results-dir`. The report gains a `## Go rules` section, with one row per phase and rule: the rule id, PASS or FAIL, and a one-line reason on a FAIL. G4 has a row only for `p0`.
2. When any rule fails, `report` still writes the whole report, prints one line per failed rule to stderr, and exits with `common.EXIT_FAILED`. When every rule passes, it exits `common.EXIT_OK`.
3. Each rule passes on good simulated records and fails on one broken case. Put these in one table-driven test with one row per rule:
   - G1: too many infra attempts.
   - G2: a planned run with no finished record.
   - G3: a run that needs extraction but has no row.
   - G4: a `p0` phase over $0.37 a run.
   - G6: one record with another `manifest_hash`.
   Add one row for a passing set with every rule PASS. A last row checks that a non-`p0` phase over $0.37 still passes, because it has no G4.
4. The eval source line count must not rise. Pay for the new lines by folding or removing code in `src/pharma_eval/scoring/` that this change makes redundant, or by tightening code on the lines you touch. The fast check holds the budget.
5. `scripts/live/bench.py` does not change. It forwards `report --plan ...` as is, because it passes argv through.

## Paths

```paths
src/pharma_eval/scoring/
src/pharma_eval/agent/plan.py
docs/pipeline.md
docs/runbooks/eval-and-teardown.md
```

## Docs to update

- The `pharma-score` usage lines in the `src/pharma_eval/scoring/cli.py` docstring.
- `docs/pipeline.md` and `docs/runbooks/eval-and-teardown.md`, where they show the `report` command line without `--plan`.

## Lead ruling, 2026-11-28T23:02:58Z, after the first return

- **Budgets:** The line budgets are pinned in `docs/b2/approval.md`, so the lead cannot let either eval count rise. Rule 4 now covers both counts. The eval source and the eval tests each end at or below their count at the merge base, 8002 and 7304.
- **Wider paths:** The paths above now cover all of `src/pharma_eval/scoring/`, and the matching `tests/` paths come with them. Pay for the new lines there. Look first in the new code itself, then for lines that the go rules code makes redundant, then for tests of one rule that can fold into one table-driven test. Name each cut in the report, with the reason it is safe.
- **Size:** The stop is now 400 changed lines.
- **`scripts/runs/benchmark-phase.sh`:** It may break on the required `--plan`. Proposal section 6 replaces `scripts/runs/*.sh` with the Python runner, and B-10 removes them. Leave it unchanged.
- **Read errors:** A missing `runs.jsonl` or manifest may raise a plain read error. Leave it so.

## Lead ruling, 2026-11-28T23:12:59Z, after the second return

- **Tightening:** Rule 4 now also allows tightening code this change does not touch, anywhere under the paths above. That covers the wrapped blocks in `holdout_audit.py` and `auditor.py`, and the `cap_stop` and `infra_stop` messages in `plan.py`. A tightened line keeps its behavior and its message text. It must also pass `ruff format`. Name each tightened function in the report.
- **The test ratio:** The fast check counts added lines, not net lines, for both the source and the tests. Tightening adds source lines, so it raises the test cap. Keep the test folds only while the ratio holds. If it fails, pay for the test lines by deleting a test whose check another test already makes, which adds no lines. Do not rewrite a test only to save lines.
- **Size:** The stop is now 450 changed lines.
- **`scripts/runs/`:** `r-run-scripts` deleted it on b2 at 93c5edc, so its `report` calls are gone. Do not merge b2 until the lead asks.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/pharma_eval/scoring < /dev/null`.
- Push `wp/r-go-rules` and run `uv run python scripts/b2/ci_wait.py wp/r-go-rules <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 220 changed lines

## Rulings already made

- **Where the check lives:** It goes in `report`, not in a new subcommand, because `bench.py` allows only the four `pharma-score` steps, and a change to a merged live body is a stop.
- **`--plan` is required:** G2 and G6 need the plan, and the design names no report without go rules.
- **No live call:** The tests use simulated records and a fake harness price table. Nothing calls a model or a warehouse.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. Builders cannot remove untracked files, so make no probe files.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/scoring < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
