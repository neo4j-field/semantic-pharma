# Brief: r-input-manifest

**Track:** R, step B-9 of proposal section 9, part 2: the input manifest, the tree check and the manifest hash in every run record. **Branch:** `wp/r-input-manifest`. **Written:** 2026-11-28T02:18:56Z by the lead, after `wp/r-plan-model` merged at b2 3641423.

## Goal

Replace the deleted freeze files and block hash checks with one input manifest per batch (proposal section 6, row "Freeze files and block hash checks"). The manifest is written at the tag. Every run checks it at start and carries its hash. Pay for the new code by deleting the Fabric sign-in code that no route uses since `l-one-sql-tool`.

Read these first. They are the spec:

- `docs/plans/fix-benchmarking.md` section 5.4 "Seal" and "Tag", section 5.8 "Run setup", and section 6, the row "Freeze files and block hash checks" and the "Start" paragraph below the table.
- `docs/b2/design.md` section 10.3 "Manifest stop" and "No silent stop", section 10.4 G6, and section 12.2 "Run setup".

## Acceptance rules

1. **Manifest model:** A frozen Pydantic model with `extra="forbid"` holds: `commit`, the full SHA of the commit it was written at; `run_setup`, the model id, effort, max turns, max tokens and LLM endpoint copied from the harness config; `genie_space_id`, the space the harness resolves when it is written; `holdout_dir`, the absolute path of the holdout questions and keys subfolder; and `holdout_sha256`, that folder's hash. A manifest file that fails validation raises an error that names the field. Test: one round trip, plus the broken variants in one table.
2. **Holdout hash:** The hash covers each file's path relative to the folder and its bytes, in sorted path order, so the same folder gives the same hash on every machine and a changed, added or removed file changes it. Test: one table over those four cases in `tmp_path`.
3. **Manifest stop:** At start, `pharma-eval run --manifest <path>` stops before any backend connects when:
   - the manifest does not validate;
   - the run setup or Genie space id the harness resolves differs from the manifest;
   - the holdout hash differs;
   - any tracked file outside `docs/` differs from the manifest commit, or an untracked file that git does not ignore exists outside `docs/`.
   Changed, new or untracked files under `docs/` and in git-ignored folders never stop it. Each stop exits nonzero and prints one line naming the first differing field or file (design 10.3 "No silent stop"). Use the `git` command with `--porcelain` or `--name-only` output. Test: one table over a `git init` repo in `tmp_path`, one row per stop and one row each for a `docs/` change and an ignored file that do not stop it.
4. **Writing it:** `pharma-eval manifest <path> --holdout <dir>` writes the manifest for the current commit. It refuses to write when the tree outside `docs/` has changes, with the same one-line reason as rule 3. Test: written then checked clean in the same `tmp_path` repo, in the rule 3 test file.
5. **Hash in every record:** The manifest hash is the SHA-256 of the manifest file's bytes. With `--manifest`, every new run record holds it in `manifest_hash`, and the runner's input check on a rerun compares it. A G6 helper takes the manifest hash and the records and returns the run ids whose `manifest_hash` differs. Without `--manifest`, records keep the default. Test: one table for the G6 helper.
6. **Part 1 review fixes:** Extend the existing tests in `tests/pharma_eval/test_plan.py` and the CLI test, with no new test functions:
   - `pharma-eval run --replicates 0`, `--arms W W` or `--ids Q1 Q1` exits 2 with a config error, raised before any backend connects (`src/pharma_eval/agent/cli.py` near line 295).
   - The seeded order uses the phase name as well as the seed and section (`plan.py` near line 91), so two phases with the same seed and section get different orders.
   - A run that ends F1 again on resume counts once toward the 3 in a row (`plan.py` near line 140).
7. **Dead Fabric sign-in gone:** Delete `FabricAuth`, `parse_fabric_auth`, `HarnessConfig.fabric_auth`, the runner's `fabric_auth` input check and write, and `infra.fabric_capacity_paused`, plus their tests and the `auth:` line and comments for the Fabric sign-in in `eval/config/harness.yaml`. Delete only what has no caller after the change. Keep the `fabric_auth` field in `src/pharma_eval/records.py` with its default, because the B1 records carry it. Drop `layer_snapshots` from the runner and its input check, and write `layer_snapshot` as `"none"`; the record field stays for the same reason.

## Paths

```paths
src/pharma_eval/agent/manifest.py
src/pharma_eval/agent/plan.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/cli_options.py
src/pharma_eval/agent/cli_check.py
src/pharma_eval/agent/config.py
src/pharma_eval/agent/config_common.py
src/pharma_eval/agent/infra.py
src/pharma_eval/agent/principals.py
src/pharma_eval/agent/arm_adapters.py
src/pharma_eval/agent/arm_tools.py
src/pharma_eval/agent/base_tools.py
src/pharma_eval/agent/cost.py
src/pharma_eval/agent/fakes.py
src/pharma_eval/agent/gateway.py
src/pharma_eval/agent/genie.py
src/pharma_eval/agent/governance_check.py
src/pharma_eval/agent/llm.py
src/pharma_eval/agent/loop.py
src/pharma_eval/agent/registry.py
src/pharma_eval/agent/sql_backends.py
src/pharma_eval/agent/sql_guard.py
eval/config/harness.yaml
```

**Widened 2026-11-28T03:37:01Z, budget ruling:** after the rule 7 deletions the branch was still +51 eval source and +26 eval test lines. The paths now take every `src/pharma_eval/agent/` module except `prompts.py`, which `wp/l-certified-sql` owns. Use them only to delete code that has no caller after this change, and to merge single-finding tests into table-driven tests (proposal section 6, row "Tests"). Change no behavior there.

The fast check adds the matching test folders. If you need a path outside this list, stop and report it. Do not touch `pyproject.toml`, `scripts/runs/`, `src/pharma_eval/records.py`, `src/pharma_eval/holdout_key.py` or anything under `src/pharma_eval/scoring/`. Do not add a module directly under `src/pharma_eval/`, because the exhaustive `eval-layers` contract would need a `pyproject.toml` line (BLK-3).

## Line budget

The eval package is far over its budget: about 8,700 source lines against 3,400. The fast check fails a branch that raises the package's source count, and the test ratio allows at most 1.2 added test lines per added source line. This branch must not raise the source count: the deletions in rule 7 pay for `manifest.py`. If the count still rises, report the numbers and stop.

## Docs to update

The docstrings of the changed modules. No docs under `docs/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/r-input-manifest` and run `uv run python scripts/b2/ci_wait.py wp/r-input-manifest <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 140 added and 150 deleted source lines. At most about 400 changed lines.

## Rulings already made

- The manifest pins the commit, and the tree check covers every tracked input at once: the plan file and its seeds, the knowledge files, the parity list, the certified SQL, the questions and the harness config. So it holds no per-file hashes for tracked files.
- The extractor model id (design O-27) is not a field yet. The Track S extractor branch adds it to the manifest model.
- One Genie space id. If the O-23 docs check finds that Genie learns from query history, per-section space ids are added later.
- The `pharma-bench` entry point and the section loop wait on BLK-3. They reuse these functions. Add no entry point and no new top-level module.
- Writing the committed manifest at the tag is a C-8 step for the lead, not this branch. Tests use `tmp_path` repos only. No live call.
- `holdout_key.py` and its callers in scoring stay as they are.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. A review fix extends an existing test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
- Make no probe or scratch files in your worktree. Builders cannot delete untracked files (BLK-4, closed). Every file you create must be one you commit.
- Do not merge `b2` again when it has moved only by docs commits. The lead can merge a branch that lacks only docs-only `b2` commits.
