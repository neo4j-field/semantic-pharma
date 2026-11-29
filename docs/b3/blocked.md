# B3 blocked

One entry per question, block or stop. Each new line of `runs-local/b3/watcher.log` is copied here.

## Watcher log

- 2026-11-29T09:28:31Z watcher: started
- 2026-11-29T09:28:31Z watcher: B1 done: phase check ALL PASS, wrote the B1 done marker

## Open

- **BLK-1, 2026-11-29T09:29Z, editing pinned files:** Phase 2's batch config item says "The launcher and watcher read it". `scripts/b2/launch.py` and `scripts/b2/watcher.py` are pinned in `docs/b3/approval.md`, so a change to them is a hard limit. The lead builds the config model, the B3 batch file, `ready` and `rules` as new unpinned scripts and does not touch the two pinned files. **Needs:** the operator's go for a branch that makes `launch.py` and `watcher.py` read the batch config. The user sees that diff, and toq re-pins both files after the merge. Until then the batch config item stays open, and the "bad config refuses to start" criterion is met only at the config loader.

## Closed
