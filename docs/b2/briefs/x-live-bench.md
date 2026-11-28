# Brief: x-live-bench

**Track:** X, for C-4 and the later runs. **Branch:** `wp/x-live-bench`. **Written:** 2026-11-28T21:55:50Z by the lead, on the operator's BLK-28 ruling.

## Goal

The lead needs one fixed live script that runs the benchmark and scoring commands, behind the live guard and the shared-warehouse refusal. Build `scripts/live/bench.py`. The operator set its rules, and they are the acceptance rules below.

## Background you need

- `pharma-bench` is `pharma_eval.bench:main` and `pharma-score` is `pharma_eval.scoring.cli:main` (`pyproject.toml:41-42`). Both take `argv: list[str] | None` and return an `int` exit code. Both call `cli_common.load_settings`, which loads the settings file.
- `scripts/live/deploy_layers.py` `main()` shows the pattern: `guard.require_ready()` first, then `require_openssl3()`, then the settings, then the refusal of `SHARED_WAREHOUSE_ID` from `pharma_infra.databricks.warehouse`. Import that constant. Never type the shared warehouse id in code, tests or docs. The guard hook blocks it.
- `pharma_settings.load_env()` copies the settings file into `os.environ`, and the shell wins.

## Acceptance rules

1. **Order:** `main()` calls `guard.require_ready()`, then `require_openssl3()`, then `pharma_settings.load_env()`. Then, if `os.environ.get("DATABRICKS_WAREHOUSE_ID")` equals `SHARED_WAREHOUSE_ID`, it prints one refusal line and exits 2. It also prints one refusal line and exits 2 if `DATABRICKS_HTTP_PATH` is set at all, to any value. B2 never needs it, because the harness builds the path from `DATABRICKS_WAREHOUSE_ID`, and a stray value could point at the shared warehouse. The refusal line names the variable, never its value.
2. **Allowlist:** The first argument names the command and the second its subcommand. The script accepts only `pharma-bench manifest`, `pharma-bench run`, `pharma-score extract`, `pharma-score audit`, `pharma-score scores` and `pharma-score report`. Anything else prints one refusal line and exits 2, before the guard, so a typo never loads settings.
3. **Exit code:** The script calls the entry function in-process with the remaining argv, starting at the subcommand, and exits with its return code unchanged. A `SystemExit` from the child passes through as it is.
4. **Output:** Before it forwards, the script prints one line with the command and the argv it forwards. It never prints or logs an env value.
5. **Test:** One offline table-driven test in `tests/scripts/test_live_bench.py`. One row is a command outside the allowlist, one is the shared warehouse id, which the test reads from `SHARED_WAREHOUSE_ID`, and one has `DATABRICKS_HTTP_PATH` set. Each row exits 2 and calls neither entry function. Patch the guard, the OpenSSL check and `load_env` so the test touches no settings file.

## Paths

```paths
scripts/live/bench.py
```

The test goes in `tests/scripts/test_live_bench.py`. Do not use the `test_b2_` prefix.

## Docs to update

The script's docstring: what it runs, the allowlist, the order of the checks and the exit codes. Load `no-emdash` before writing it.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_live_bench.py < /dev/null`.
- Push `wp/x-live-bench` and run `uv run python scripts/b2/ci_wait.py wp/x-live-bench <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 90 changed lines

## Rulings already made

- **Operator, BLK-28:** These five rules, one reviewer, green CI, then merge. The lead records the body hash at merge.
- **Guard first:** `guard.require_ready()` runs before `load_env`, by `guard.py`'s rule that a live script loads settings only after the guard.
- **OpenSSL:** `require_openssl3()` runs on every call, by the standing rule that the OpenSSL check runs before live Fabric steps. It is a local check.
- **Operator addition, 2026-11-28T22:00:20Z:** The `DATABRICKS_HTTP_PATH` refusal in rule 1 and its test row in rule 5.
- **Four scoring steps:** `pharma-score holdout-audit` is not on the allowlist. The operator named four scoring steps.
- **No live run:** Never run the script against a live service. Only the lead runs it.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Builders cannot remove untracked files, so make no probe files.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_live_bench.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
