# Brief: b2-design

**Track:** Phase 2, step B-2 of the proposal. **Branch:** `wp/b2-design`. **Written:** 2026-11-27T22:03:08Z by the lead.

## Goal

Make `docs/b2/design.md` the final B2 design doc, ready to merge as the pre-registered design. The lead already copied the draft into it verbatim. The draft has had one builder pass and one review, so this pass is small: fill the slots the lead owns, turn the remaining proposed slots into reviewed values, drop the draft framing and confirm the doc agrees with its sources.

The proposal and the plan are the sources of truth. `CLAUDE.md` gives their paths. Read them, but do not edit them. Part 2 of the shared author brief, `codex-questions.md` in the same plans folder, is also a source and also read only.

## Acceptance rules

1. **Title and header:** The title is `# B2 design`. The Status paragraph no longer calls the doc a draft or says the lead will copy it. It says the doc is the B2 design for proposal step B-2, revision 4, and that its merge hash is the pre-registered one. Keep the Sources, No leaks, Pre-registration, Slots and Rule form paragraphs, and change only the words that describe the draft stage.
2. **O-1 filled:** The seed is `1795816704`. Write it in section 8.1 "Seed" and in the O-1 row of section 14, marked Filled, with "Lead, 2026-11-27, taken from the clock before any question exists". Every other `[O-1]` mention may stay as a pointer.
3. **O-22 seed filled:** The bootstrap seed is `298895000`. Write it in section 11.2 "Ranges" and in the O-22 row. The row reads Accepted for the resamples and p-value method, and Filled for the seed.
4. **O-36 filled:** The sealed folder path is `~/projects/neo4j-field/semantic-pharma-b2-sealed`. Write it in section 8.2 "Where" and in the O-36 row, marked Filled, with the Phase 1 kit as the source.
5. **No proposed slot left:** Each slot now marked Proposed (O-23, O-30, O-31, O-32, O-33, O-41, O-42), in section 14 and at every inline `[O-n, proposed]` mark in the body, becomes Accepted with its current value. The reviewer's APPROVED on this branch's tip is that acceptance. A reviewer who wants a different value requests changes, and you apply the replacement word for word. Update the Slots paragraph in the header and the section 14 intro so they no longer describe a pending proposed state. Keep each slot's Open part where one remains, such as the O-23 docs check.
6. **Sources agree:** Check every rule the doc states against the proposal's section 5 and step B-2, and against plan Phase 2 to Phase 8. List any disagreement you find in your report under follow-ups, with section numbers on both sides. Fix it in the doc only when the doc is plainly wrong against the proposal. A disagreement that would change the proposal or the plan goes in your report, not in the doc.
7. **No new content:** Add no section, rule, slot or table. Every other line stays as it is.

## Paths

```paths
docs/b2/design.md
```

## Docs to update

Only `docs/b2/design.md`. Load the `no-emdash` skill before you write.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/b2-design` and run `uv run python scripts/b2/ci_wait.py wp/b2-design <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

Under 80 changed lines. All in one file.

## Rulings already made

- The seeds O-1 = 1795816704 and O-22 = 298895000 come from the clock at 2026-11-27T21:58:24Z, before any question exists. The audit log records them.
- O-36 is the sealed folder the Phase 1 kit made.
- The operator approved the H2 equivalence change on 2026-11-27, so O-42's margin of plus or minus 0.10 stays unless the reviewer replaces it.
- No B1 question id, answer value, transcript path or layer content goes in the doc.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least change that meets the acceptance rules above.
- Each acceptance rule gets one test where code is involved. This branch changes one doc only, so it has no tests.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
