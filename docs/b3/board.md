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
