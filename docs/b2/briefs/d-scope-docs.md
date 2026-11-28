# Brief: d-scope-docs

**Track:** lead docs, the stage break edits from the scope ruling file. **Branch:** `wp/d-scope-docs`. **Written:** 2026-11-28T09:59:54Z by the lead.

## Goal

Apply the design and proposal edits that `docs/b2/inputs/scope-1128/scope-1128.md` gives, in `docs/b2/design.md` and `docs/plans/fix-benchmarking.md`. The lead makes the plan edits itself, on `b2`, so do not touch `docs/plans/fix-benchmarking-plan.md`.

Read the whole scope file first. It is the spec. Its line numbers cite `origin/b2` at `fd3d93b`, and both files have moved since, so find each line by its text, not its number. Grep each file for `holdout`, `draw`, `32`, `C-5`, `C-6`, `ug`, `gateway`, `gpt-6.2` and `source of truth` before you edit, as R9 says.

## Acceptance rules

1. **Design edits:** `docs/b2/design.md` carries every design change the scope file names:
   - R2: a 1b row in the section 7.3 stop rule table.
   - R8: the 10% query-history trigger as a dated rule beside the "Missing Genie SQL" rule in section 9.4.
   - R9: the holdout split, H6, table 8, the C-5 draw and stage L4 go, at every line R9 lists. Slots O-2 and O-40 close, and O-1 keeps only its dedupe seed. The question-set forms in section 11.3 change to 40 scored questions.
   - R10: the section 8.2 step that commits 32 eval questions goes. The commit of all 40 under `docs/b2/questions/`, after the last scored run and the second-model check, takes its place.
   - R12: the two holdout audit lines (section 8.3 and go rule G5) point at the `s-leak-scan` scan instead.
   - R13: C-6 goes, the section 8.3 gap-fix rule applies to dev questions only, and the list review line follows.
   - R17: each unbuilt rare branch it lists becomes "stop, one `blocked.md` entry". Slots O-37, O-38 and O-41 close, O-32 closes for the excess shuffle, and O-9, P4 and O-35 follow the pilot rerun ruling.
   - R18: line 5 says the design binds the rules and only proposal sections 6 and 9 stay live as scope. The Codex stop rule drops the gateway.
2. **Table 19:** Section 11.4's table 19 gets one line per scope file entry that gives a "Table 19" line, plus the Codex line at the top of the file. Copy each line word for word. For R17, also record which of O-9, P4 and O-35 are built and which became stops.
3. **Proposal edits:** `docs/plans/fix-benchmarking.md` carries the R18 changes: a line near the top that marks the proposal as history except sections 6 and 9, the R7 "lower bound" note on the history audit line, the R12 fix to the line that claims the holdout audit checks layer content, and the R18 Codex, ug, model and gateway rewrites. Do not rewrite dated history or changelog lines, as the R18 writer's notes say.
4. **Only moved or ruled text:** Change no rule the scope file does not name. Where a ruling and the current text disagree in a way the scope file does not settle, leave the line and name it in your report.
5. **Power at n = 40 (R9):** Read the section 11.3 method. If it is a closed-form calculation you can do by hand, update the numbers and show the working in your report. If it needs a simulation or any script, do not run one. Leave the old numbers, add one line that says the n = 40 rerun is pending, and say so in your report.

## Paths

```paths
docs/b2/design.md
docs/plans/fix-benchmarking.md
```

## Docs to update

The two files above. They are the whole change.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/d-scope-docs` and run `uv run python scripts/b2/ci_wait.py wp/d-scope-docs <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0. Some tests read docs, such as the pins in `docs/b2/approval.md`, so a red run here matters.

size estimate: 300 changed lines

## Rulings already made

- **No code:** This branch touches only the two docs above.
- **Load `no-emdash`** before you write, and keep the files' current style.
- **Do not read** the sealed question area, `runs-local/` or the Codex logs. No question text, key or SQL goes into either file.
- **Merge of b2:** Do not merge `b2` unless the lead asks.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. This branch is docs only, so it adds no test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
