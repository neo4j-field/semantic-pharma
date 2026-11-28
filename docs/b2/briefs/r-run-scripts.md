# Brief: r-run-scripts

**Track:** R, B-10, the run-script rows. **Branch:** `wp/r-run-scripts`. **Written:** 2026-11-28T23:04:11Z by the lead.

## Goal

Proposal section 6 replaces `scripts/runs/*.sh` and their tests with one Python runner. That runner is `pharma-bench run --plan` and the fixed live script `scripts/live/bench.py`, and both are on b2. B1 is done, so the bash phase scripts have no caller on b2. This branch deletes them, with their tests, and fixes the docs that point at them.

## Acceptance rules

1. Every file under `scripts/runs/` is gone.
2. Every test of those scripts is gone: `tests/scripts/test_run_scripts.py` and `tests/scripts/test_databricks_layer_deploy.py`, `test_databricks_layer_dryrun.py` and `test_databricks_layer_gate.py`. Delete a test file only when every test in it runs a deleted script. If a file also tests something that stays, keep that part and report it.
3. No file left on the branch runs or sources a deleted script. Check this with `grep -rn "scripts/runs" --include="*.py" --include="*.sh" --include="*.toml" --include="*.yml" --include="*.yaml" --exclude-dir=.venv --exclude-dir=.git .` and put its output in your report. These hits may stay:
   - `scripts/b2/watcher.py` runs `phase-check.sh` from the main checkout, before the B1 done marker exists, so it does not read b2.
   - `tests/scripts/test_b2_fast_checks.py` uses the path only as a string in a fence test row.
   - Your own brief and the other files under `docs/b2/`.
4. The docs no longer send a reader to a deleted script:
   - `docs/benchmark-overview.md` lines that name `scripts/runs/` now name `pharma-bench run --plan` and `scripts/live/bench.py`, or `scripts/live/deploy_layers.py` for the arm D deploy. Keep each fix to the sentence it is in.
   - `docs/runbooks/setup-databricks.md` step 10: the last sentence names the dry run in `scripts/live/deploy_layers.py`, or goes if no live script makes that check. Read that script to decide. Do not change it.
   - `docs/runs/runbook.md` is the B1 runbook. Add one line under its title saying that B2 removed these scripts and that they are at the B1 tag. Leave the rest of the file as is.
   - `docs/freeze/TEMPLATE.md`, `docs/runs/b1-plan.md` and `docs/runs/run-log.md` are B1 records. Leave them.
5. The deletion needs no new test, because there is no new behavior. The CI suite passing on the tip is the proof.

## Paths

```paths
scripts/runs/
tests/scripts/test_run_scripts.py
tests/scripts/test_databricks_layer_deploy.py
tests/scripts/test_databricks_layer_dryrun.py
tests/scripts/test_databricks_layer_gate.py
docs/benchmark-overview.md
docs/runbooks/setup-databricks.md
docs/runs/runbook.md
```

## Docs to update

The three docs in rule 4.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts < /dev/null`. It must pass with the deleted files gone.
- Push `wp/r-run-scripts` and run `uv run python scripts/b2/ci_wait.py wp/r-run-scripts <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 30 changed lines, plus the deleted files. Pure file deletions do not count toward the 400-line stop, by the lead's ruling below. List each deleted file with its line count in the report.

## Rulings already made

- **Deletions:** A file deleted whole is checked by `grep` and CI, not line by line, so it does not count toward the size stop.
- **The watcher:** `scripts/b2/watcher.py` stays unchanged.
- **`r-go-rules`:** That open branch owns `src/pharma_eval/scoring/`, `src/pharma_eval/agent/plan.py`, `docs/pipeline.md` and `docs/runbooks/eval-and-teardown.md`. Do not touch them.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. Never run a deleted script, or any live script. Builders cannot remove untracked files, so make no probe files. Delete tracked files with `git rm <path>`.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test folders named above locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
