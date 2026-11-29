# B3 blocked

One entry per question, block or stop. Each new line of `runs-local/b3/watcher.log` is copied here.

## Watcher log

- 2026-11-29T09:28:31Z watcher: started
- 2026-11-29T09:28:31Z watcher: B1 done: phase check ALL PASS, wrote the B1 done marker

## Open

- **BLK-1, 2026-11-29T09:29Z, editing pinned files:** Phase 2's batch config item says "The launcher and watcher read it". `scripts/b2/launch.py` and `scripts/b2/watcher.py` are pinned in `docs/b3/approval.md`, so a change to them is a hard limit. The lead builds the config model, the B3 batch file, `ready` and `rules` as new unpinned scripts and does not touch the two pinned files. **Needs:** the operator's go for a branch that makes `launch.py` and `watcher.py` read the batch config. The user sees that diff, and toq re-pins both files after the merge. Until then the batch config item stays open, and the "bad config refuses to start" criterion is met only at the config loader. **Added 09:37Z:** Phase 3 backlog item 14, "`next` keeps the marker until the resume succeeds", also edits `launch.py` and waits on the same go.
- **BLK-2, 2026-11-29T09:34Z, a live script not approved for B3:** The first builder start failed in the WorktreeCreate hook: "make_worktree.py refused: /Users/ryanknight/projects/neo4j-field/semantic-pharma-b3 has no data/manifest.json: run the data step, scripts/live/regenerate_data.py, in the lead tree first". The lead tree has no `data/` folder. `regenerate_data.py` runs the local generator with seed 42 and calls no live service. The b3 guard refuses every `scripts/live/` script ("live scripts and pharma-bench run do not run on b3"), and the script also calls `guard.require_ready()` first. So no builder or reviewer worktree can be made, and every Phase 2 branch waits. **Needs:** the operator runs the data step in the lead tree, `uv run python scripts/live/regenerate_data.py < /dev/null`, or names another approved way to get `data/manifest.json` there. The lead does not copy data from another tree. The stage-end full run will also be red until `records-tests` merges, so no stage report can follow a green run before this clears.
- **BLK-3, 2026-11-29T09:38Z, editing pinned files:** The plan lets B3 read B2 data, and the guard's `B2_READS` opens Read, Grep and Glob on `eval/results/b2`, `eval/results/p0`, `runs-local/b2`, `eval/questions`, `eval/golden` and `docs/b2` in the B2 tree. But `.claude/settings.json` allows Read only on the B3 sealed folder, there is no `.claude/settings.local.json`, and this session has no Grep or Glob tool. So the lead's Read of the B2 tree's `docs/b2/audit-log.md` was denied by dontAsk. The Phase 3 diagnosis reads the B2 run records and cannot run. `.claude/settings.json` is pinned. **Needs:** the operator adds Read allow rules for the `B2_READS` paths in the B2 tree to a settings file the lead reads, or names another approved way for the lead to read B2 records. Until then the diagnosis waits, and so does Phase 4, whose design rests on it.

## Closed
