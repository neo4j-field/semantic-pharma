# Brief: q-regenerate-data

**Track:** Q, the data the author view needs. **Branch:** `wp/q-regenerate-data`. **Written:** 2026-11-28T00:24:25Z by the lead.

## Goal

Write the body of the approved live script `scripts/live/regenerate_data.py`. Today it is a stub that refuses to run. The lead runs it from its own worktree to write the seed-42 data set to `data/` there. The author view copies `data/` from the lead worktree, so Track Q cannot start authoring until this runs. The same body serves the one B-4 generator change later, because it calls the generator and does not copy its logic.

## Acceptance rules

1. The script calls `guard.require_ready()` before it does anything else. When the guard refuses, nothing is written.
2. It then calls `pharma_data.generate.generate(42, <repo root>/data)`, where the repo root is the folder two levels above the script, as `guard.ROOT` gives it. The seed is the CLI's default seed, 42.
3. It prints one line per step: guard passed, generating, and done with the manifest hash and the output folder.
4. It loads no credentials and calls no live service. The data generator is local.

## Paths

```paths
scripts/live/regenerate_data.py
```

Matching tests go in `tests/scripts/`. Use a new test file such as `tests/scripts/test_regenerate_data.py`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file.

## Docs to update

Only the script's own docstring. Keep the stub's first line, "Approved live action: regenerate the data."

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/q-regenerate-data` and run `uv run python scripts/b2/ci_wait.py wp/q-regenerate-data <full sha> < /dev/null` in the background. It must exit 0.
- Do not run the live script yourself. The guard hook allows it only from the lead's worktree, and the lead runs it after the merge.

## Expected size

About 20 lines of script and 40 lines of test. One test per rule: rule 1 with the guard patched to exit, checking that `generate` is never called; rules 2 and 3 with the guard and `generate` patched, checking the seed, the path and the printed lines. Rule 4 needs no test.

## Rulings already made

- `uv run pharma-data generate` is not on the allow list, and the approval names "Regenerate the data" as a live action. So this script is the only route to `data/` in the lead worktree.
- The body is not pinned. When the lead merges it, the lead records its sha256 in the audit log, and a later change to the body is a `blocked.md` entry. So keep the body to the call above, with no option or flag.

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
