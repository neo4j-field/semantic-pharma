# B3 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| op/b3-records-tests | Phase 2, CI upkeep | docs/b3/briefs/records-tests.md | tests/scripts/test_b3_bootstrap.py | blocked, BLK-2 | - | 0 |
| op/b3-batch-config | Phase 2, batch config and results | docs/b3/briefs/batch-config.md | scripts/b2/batch_config.py, eval/config/batches/b3.yaml, .gitignore | briefed, queued | - | 0 |

Totals: not measured yet.

## Calls

- 2026-11-29T09:29Z Queue, one builder at a time: records-tests, batch-config, rules, ready. Launcher and watcher wiring waits on BLK-1.
- 2026-11-29T09:29Z Plan ticks move the plan pin. toq re-pins before any restart. records-tests lets CI pass while only the plan pin drifts.
- 2026-11-29T09:34Z No worktree can be made until `data/manifest.json` exists in the lead tree (BLK-2). Nothing in Phases 2 to 4 that needs a builder can run. The lead writes `docs/b3/backlog.md` meanwhile.
- 2026-11-29T09:37Z Denied calls, not retried: `git ls-tree` (no allow rule), and Bash `grep` plus Read on the B2 tree's `docs/b2/audit-log.md` (guard: "B3 sessions may not use the B2 folders"; Read has no allow rule there). The plan allows B2 reads of `docs/b2/`, but the lead's tools cannot reach the B2 tree. The backlog used the `b2-start` copy in this tree. Known gap, no new rule asked for.
- 2026-11-29T09:37Z Backlog written, 27 items. Item 14 (`next` marker) edits pinned `launch.py`, so it joins BLK-1. All others wait on BLK-2.
- 2026-11-29T09:37Z b3 CI green at cb920a09.
