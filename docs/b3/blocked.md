# B3 blocked

One entry per question, block or stop. Each new line of `runs-local/b3/watcher.log` is copied here.

## Watcher log

- 2026-11-29T09:28:31Z watcher: started
- 2026-11-29T09:28:31Z watcher: B1 done: phase check ALL PASS, wrote the B1 done marker
- 2026-11-29T09:41:24Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T09:45:25Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T09:47:41Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T09:48:34Z watcher: stage O1 done

## Open

- **BLK-3, 2026-11-29T09:38Z, editing pinned files:** The plan lets B3 read B2 data, and the guard's `B2_READS` opens Read, Grep and Glob on `eval/results/b2`, `eval/results/p0`, `runs-local/b2`, `eval/questions`, `eval/golden` and `docs/b2` in the B2 tree. But `.claude/settings.json` allows Read only on the B3 sealed folder, there is no `.claude/settings.local.json`, and this session has no Grep or Glob tool. So the lead's Read of the B2 tree's `docs/b2/audit-log.md` was denied by dontAsk. The Phase 3 diagnosis reads the B2 run records and cannot run. `.claude/settings.json` is pinned. **Needs:** the operator adds Read allow rules for the `B2_READS` paths in the B2 tree to a settings file the lead reads, or names another approved way for the lead to read B2 records. Until then the diagnosis waits, and so does Phase 4, whose design rests on it.
  - **Operator ruling, toq, 10:15Z, recorded 10:10Z by the lead's clock:** a user item, because allow rules are a permission edit that toq cannot make. Logged under "### toq" in section 8 of the main `b3-plan`, with options. toq recommends a `settings.local.json` Read rule. Work around it: do the Phase 2 parts and the Phase 3 backlog items that need no B2 records, and leave the diagnosis Blocked on BLK-3.

## Closed

- **BLK-1, 2026-11-29T09:29Z, editing pinned files:** Phase 2's batch config item says "The launcher and watcher read it". `scripts/b2/launch.py` and `scripts/b2/watcher.py` are pinned in `docs/b3/approval.md`, so a change to them is a hard limit. **Needs:** the operator's go for a branch that makes `launch.py` and `watcher.py` read the batch config. Phase 3 backlog item 14 also edits `launch.py`.
  - **Closed, operator ruling, toq, 10:15Z:** go. Plan rev 5 Phase 2 says the launcher and watcher read the batch config, so the approved plan covers a branch that edits `scripts/b2/launch.py` and `scripts/b2/watcher.py` for it, plus backlog item 14. olliz reviews. toq re-pins both in `docs/b3/approval.md` after the merge. The lead tells toq when it is merged and before any restart.
- **BLK-2, 2026-11-29T09:34Z, a live script not approved for B3:** The first builder start failed in the WorktreeCreate hook because the lead tree had no `data/manifest.json`, and the guard refuses the data step.
  - **Closed, operator ruling, toq, 10:15Z:** toq ran the local seed-42 data step in the lead tree. `data/manifest.json` exists (hash f9650b5a). Retry the builder start.
