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

## Later

