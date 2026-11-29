# Brief: r-input-manifest-2

**Track:** R, step B-9 of proposal section 9, part 2. **Branch:** `wp/r-input-manifest-2`. **Written:** 2026-11-28T05:33:31Z by the lead.

## Goal

Carry the approved `wp/r-input-manifest` tip onto `b2` with its nit pass. The reviewer approved that branch at `99a6e6c71d0d6cd1826ce8f88ae74333eb0f8fd2` with two nits marked fix before merge. Its builder cannot be resumed, and the guard allows only `git switch -c` and `git switch --detach`, so this branch starts at the approved tip under a new name.

The goal, acceptance rules, paths and rulings of `docs/b2/briefs/r-input-manifest.md` still hold. Read it first.

## Steps

1. `git switch -c wp/r-input-manifest-2 99a6e6c71d0d6cd1826ce8f88ae74333eb0f8fd2`
2. Fix the two nits below in one commit. Add no test function.
3. `git merge b2`. If it has a conflict, stop and report the conflicting paths. Do not resolve it with new edits.
4. Run the fast check: `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again. The eval source count must not rise.
5. `git push origin wp/r-input-manifest-2`.
6. In the background, with no `timeout`: `uv run python scripts/b2/ci_wait.py wp/r-input-manifest-2 <new tip> --worktree <your worktree> --reviewed <new tip> < /dev/null`. It must exit 0.

Keep this order: the nit commit first, then the merge, so the nit diff stays apart from the `b2` changes.

## Nits, word for word from the review

1. nit, fix before merge. `tests/pharma_eval/test_manifest.py:105`: `HARNESS = HarnessConfig(**SETUP)` is defined after `test_manifest_file_is_validated` (line 84), which uses it. It works only because the test runs after the module loads. Fix: move it up beside `SETUP` and `MANIFEST`.
2. nit, fix before merge. `src/pharma_eval/agent/cli.py:5-15`: the module docstring shows `--manifest` in an example but never says what it does. The brief asks for the docstrings of changed modules. Fix: add one sentence saying that `--manifest` stops the run before any backend connects when the run setup, the Genie space, the holdout hash or the tree outside `docs/` differs, and that every record carries the manifest's SHA-256.

## Acceptance rules

1. Each nit is fixed as written. The new tip is the nit commit plus one clean merge of `b2`, and the `ci_wait.py` call above exits 0.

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

This is the original paths block, so the approved tip's files stay inside the fence.

size estimate: 6 changed lines

## Docs to update

The `cli.py` module docstring, as nit 2 says.

## Report

The nit commit SHA, the new tip SHA, the fast check's `diff:` and `exit:` lines, the `ci_wait.py` result, and four counts: fast check exit 3s, denied calls, fix rounds and `git merge b2` commits.

## Rulings already made

- This branch replaces `wp/r-input-manifest` for the merge. The old remote branch stays as it is.
- The review's Later items (no caller of `write_manifest` before C-8, `--holdout-questions` not tied to `holdout_dir`, the stale Fabric sign-in text in `principals.yaml` and `docs/architecture.md`) are not this branch.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_manifest.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
- Make no probe or scratch files in your worktree. Every file you create must be one you commit.
