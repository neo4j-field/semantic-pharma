# Brief: k-fence-certifi

**Track:** K, the kit fix for BLK-18. **Branch:** `wp/k-fence-certifi`. **Written:** 2026-11-28T18:56:56Z by the lead.

## Goal

The user approved certifi as a declared dependency, as option (a) on BLK-18, relayed by the operator at 18:49Z. The scope fence in `scripts/b2/fast_checks.py` fails any branch whose `pyproject.toml` or `uv.lock` gains a line. So `wp/x-aura-certifi` can never pass the fast check. This branch lets the fence accept added lines that name certifi, and only certifi.

## Acceptance rules

1. **Approved adds pass:** `fast_checks.py` gains one constant, `APPROVED_DEPENDENCY_ADDS = ("certifi",)`, with a one-line comment that names the BLK-18 ruling. A dependency file whose every added line holds the quoted name `"certifi"` passes the fence. Examples are `    "certifi",` in `pyproject.toml` and `    { name = "certifi" },` in `uv.lock`.
2. **Everything else still fails:** An added line in a dependency file that does not hold a quoted approved name still fails with the same message as now. That covers another package, a version bump and a changed specifier. A file that only loses lines still passes.

**Test:** Extend the existing fence test in `tests/scripts/test_b2_fast_checks.py` with table rows for rules 1 and 2:
- a certifi line in `pyproject.toml`: passes;
- two certifi lines in `uv.lock`: pass;
- a certifi line plus a line for another package: fails;
- a version bump on another package: fails.

Add no new test function if the existing test is table-driven.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

**Line budget:** The fewest lines, about 5 in `fast_checks.py`. The pinned 1.2 test ratio applies. If the fast check fails a budget or the ratio, stop before you push and report the counts.

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`.
- Push `wp/k-fence-certifi` and run `uv run python scripts/b2/ci_wait.py wp/k-fence-certifi <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call.

size estimate: 25 changed lines

## Rulings already made

- **Approval:** The operator relayed the user's approval of certifi at 18:49Z. Certifi stays at 2026.11.20 in `uv.lock`.
- **Scope:** Add no flag, no brief-driven allow list and no reading of `docs/b2/approval.md`. The approval record is pinned, so the lead does not edit it. The constant names the one approved add.
- **Pinned files:** Do not touch `.claude/`, `.github/`, `CLAUDE.md`, `scripts/b2/codex-run.sh` or `scripts/live/guard.py`.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
