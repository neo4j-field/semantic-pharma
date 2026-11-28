# Brief: q-business-spec-2

**Track:** Q, step B-3 of proposal section 9. **Branch:** `wp/q-business-spec-2`. **Written:** 2026-11-28T05:28:27Z by the lead.

## Goal

Carry the approved `wp/q-business-spec` tip onto `b2`. The reviewer approved that branch at `65728c091ee131ec054f3a90d588a85d7386e843` with no findings. Its builder cannot be resumed, because each resume ends at once on a model-not-found API error. A fresh builder cannot check out the old branch, because the guard allows only `git switch -c` and `git switch --detach`. So this branch starts at the approved tip under a new name.

The goal, acceptance rules and design of `docs/b2/briefs/q-business-spec.md` still hold. This branch adds no new work.

## Steps

1. `git switch -c wp/q-business-spec-2 65728c091ee131ec054f3a90d588a85d7386e843`
2. `git merge b2`. If it has a conflict, stop and report the conflicting paths. Do not resolve it with new edits.
3. Run the fast check: `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
4. `git push origin wp/q-business-spec-2`.
5. In the background, with no `timeout`: `uv run python scripts/b2/ci_wait.py wp/q-business-spec-2 <new tip> --worktree <your worktree> --reviewed 65728c091ee131ec054f3a90d588a85d7386e843 < /dev/null`. It must exit 0.

Make no other commit and edit no file. If a freshness test fails after the merge, stop and report it.

## Acceptance rules

1. The new tip is one clean merge of `b2` onto `65728c091ee131ec054f3a90d588a85d7386e843`, and the `ci_wait.py` call above exits 0. No test is added, because the branch adds no code.

## Paths

```paths
scripts/b2/spec_docs.py
docs/b2/business-spec.md
docs/b2/data-dictionary.md
```

The test file `tests/scripts/test_spec_docs.py` is the one the approved tip holds.

size estimate: 0 changed lines

## Docs to update

None.

## Report

The new tip SHA, the fast check's `diff:` and `exit:` lines, the `ci_wait.py` result, and four counts: fast check exit 3s, denied calls, fix rounds and `git merge b2` commits.

## Rulings already made

- This branch replaces `wp/q-business-spec` for the merge. The old remote branch stays as it is.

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
- Wrap every run that can take more than a minute in `timeout`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
