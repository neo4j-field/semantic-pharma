# B3 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| op/b3-records-tests | Phase 2, CI upkeep | docs/b3/briefs/records-tests.md | tests/scripts/test_b3_bootstrap.py | briefed | - | 0 |

Totals: not measured yet.

## Calls

- 2026-11-29T09:29Z Queue, one builder at a time: records-tests, batch-config, rules, ready. Launcher and watcher wiring waits on BLK-1.
- 2026-11-29T09:29Z Plan ticks move the plan pin. toq re-pins before any restart. records-tests lets CI pass while only the plan pin drifts.
