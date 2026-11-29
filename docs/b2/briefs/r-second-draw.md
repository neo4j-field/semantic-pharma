# Brief: r-second-draw

**Track:** R, C-12, the O-25 draw. **Branch:** `wp/r-second-draw`. **Written:** 2026-11-29T00:43:16Z by the lead.

## Goal

Design section 12.2 and slot O-25 say a seeded draw picks the 5 hard eval questions that the second model runs at C-12, before the tag. The draw rule is at most one question per skill among the eval questions tagged hard. The seed is in slot O-25. No tool makes the draw today. This branch adds a fixed script that only the lead runs, on the sealed run folder, in the same style as `scripts/b2/question_set.py`.

## Acceptance rules

1. `uv run python scripts/b2/second_draw.py <run folder> <seed> < /dev/null` reads every `<run folder>/schemas/*.yaml`. Those are byte copies of the author files, so each has `id`, `set`, `difficulty`, `skill` and an optional `dropped`. The pool is the files with `set: eval`, `difficulty: hard` and no `dropped: true`.
2. The draw sorts the pool by id and shuffles it with `random.Random(seed)`. It then walks the shuffled list and takes each question whose skill it has not yet taken, until it has 5. It prints the 5 ids in id order, one per line, and exits 0. The same folder and seed always give the same ids.
3. When the pool has fewer than 5 skills, it prints one line saying how many skills the pool has and exits 1. A file that does not load or lacks a field also exits 1, with one line that names the file. No output line ever holds a question's text, key or SQL.
4. Tests on files made in the test's temp folder. Put them in one table-driven test in `tests/scripts/test_second_draw.py`: a pool with more than 5 skills gives 5 ids with distinct skills, the same seed gives the same ids twice, dev, easy, medium and dropped files are left out, a pool with 4 skills exits 1, and a file with no `skill` exits 1 and names the file.

## Paths

```paths
scripts/b2/second_draw.py
tests/scripts/test_second_draw.py
```

## Docs to update

- The script's module docstring gives the usage line and the rule, as `question_set.py` does. No other doc changes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 300 uv run pytest tests/scripts/test_second_draw.py < /dev/null`.
- Push `wp/r-second-draw` and run `uv run python scripts/b2/ci_wait.py wp/r-second-draw <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 110 changed lines

## Rulings already made

- **A fixed script, not product code:** The draw runs once, before the tag. It goes in `scripts/b2/`, which has no line budget, and it uses only the standard library and `yaml`.
- **The seed is an argument:** The lead passes 20261129 from slot O-25. The script names no seed.
- **Ties to the plan file:** The lead puts the drawn ids in the C-12 plan file through a later Track R branch.
- **Never:** Never read the sealed area or `runs-local/`. Your tests make their own files. Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Builders cannot remove untracked files, so make no probe files outside the test temp folder. Do not merge b2 until the lead asks.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 300 uv run pytest tests/scripts/test_second_draw.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
