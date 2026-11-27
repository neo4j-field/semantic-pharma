# B2 audit log

- 2026-11-27 Phase 1 note: The Claude agent files differ from brief Part 2 by one line, the brief-only No stalls line. Each agent file's header holds its own no-stall rules, so the difference is harmless.
- 2026-11-27 Phase 1 note: The leftover kill finds processes by working folder under the sealed `codex/` folder. A child that moves out of that folder escapes the kill. The stall check and `ps` are the backstop.
- 2026-11-27T21:55:58Z setup: on b2, no .env, 29 pinned hashes match.
- 2026-11-27T21:56:09Z B1 done: the watcher wrote the B1 done marker after the phase check passed. Codex runs and live steps are no longer held for B1.
- 2026-11-27T22:03:08Z Phase 1 Complete: setup passed, the watcher and the lead are running.
- 2026-11-27T22:03:08Z Phase 2 start: the lead copied the B2 design draft verbatim to `docs/b2/design.md` (diff empty).
- 2026-11-27T22:03:08Z Seeds, ruling: taken from the clock at 2026-11-27T21:58:24Z, before any question exists. O-1 = 1795816704, the epoch seconds. O-22 bootstrap seed = 298895000, the nanosecond field of the same reading. The b2-design builder writes both into the doc.
- 2026-11-27T22:03:08Z O-36, ruling: the sealed folder path is `~/projects/neo4j-field/semantic-pharma-b2-sealed`, as the Phase 1 kit and `CLAUDE.md` give it.
- 2026-11-27T22:03:08Z X Cleanup, ruling: Phase 2 runs only two pure deletions, `record_azure_fixtures.py` and `eval_sqlglot_guard.py`. The lint trackers wait, because their counts are not zero and the CI workflow names them. The replay grader and `OLD_SCORE_FILES` wait for track S in Phase 3, because the scoring code imports them.
- 2026-11-27T22:09:09Z b2 at 89eb39f is green in CI run 46074450810. wait_b1.py exited 0. Builders started for b2-design, x-record-azure-fixtures and x-sqlglot-guard-harness.
- 2026-11-27T22:10:39Z Both X builders returned with no commit: every `cd <worktree> && git ...` call from a subagent was denied. Logged as BLK-1 in `blocked.md`. The lead did not run git for them.
- 2026-11-27T22:10:39Z The b2-design builder returned with uncommitted edits and the same denial (BLK-1). It listed three source disagreements for the review, none applied: (1) the proposal and plan rerun C-3 after any ceiling, while design 7.1, 7.3 P1 and 8.4 rerun it in full only after a generator change; (2) proposal 5.3 sends any step's second Codex failure to a whole-half rewrite, while design 10.5 does that only for authoring and gives no action for a revision run that fails twice; (3) design 12.1 "Basis" says B1 actual costs while its "Cost risk" bullet and proposal 5.8 use the B1 plan's $0.21 to $0.30 range. These go to the b2-design reviewer when the branch can be reviewed.
- 2026-11-27T22:10:39Z Phase 2 Blocked on BLK-1. No track is runnable, so the lead writes stage O1 and stops.
- 2026-11-27T23:40:50Z Stage O2 start. The operator fixed BLK-1 (`61a28b0`, hook-made `agent-<id>` worktrees for builders and reviewers) and re-approved the kit (`bc289f9`). BLK-1 closed. Phase 2 back to In progress. Plan Phase 1 Notes updated for the new worktree route.
- 2026-11-27T23:40:50Z Ruling: fresh builders for the same three briefs. The b2-design and x-sqlglot-guard-harness builders may reuse the saved uncommitted diffs in `semantic-pharma-b2-scratch/blk1-saved/`, after checking each line against the brief.

## Later

