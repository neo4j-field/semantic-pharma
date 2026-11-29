# B3 audit log

- 2026-11-29T09:29Z Phase 1 Complete, by the operator's word: fence `2829f25b`, APPROVED `9cfcafa7`, allow rules (F) added by the user, pre-start checks passed, start pointers `c1232327`, seq row present, start at 09:28Z per the watcher log.
- 2026-11-29T09:29Z Phase 2 start.
- 2026-11-29T09:29Z Ruling: a new first branch, `records-tests`. `test_the_b3_records_start_empty_with_b3_headings` fails once any brief or board row exists, and `test_the_b3_approval_record_is_approved_and_pins_the_kit` fails on every plan tick until toq re-pins. Every full CI run would go red, so both get fixed first. The pin test keeps failing on drift in every pinned file except the plan.
- 2026-11-29T09:29Z Ruling: `launch.py` and `watcher.py` are pinned, so the config, `ready` and `rules` ship as new scripts under `scripts/b2/`, and the launcher and watcher wiring waits on BLK-1.
- 2026-11-29T09:29Z Ruling: the config names its results folder, and Phase 2 adds the `.gitignore` line and the tree-check test. The eval harness reads the config's results folder only when Phase 4's harness work puts the config into the harness.
- 2026-11-29T09:29Z Operator note for Phase 4 item D: `key-checker.md`, `question-author.md` and `scripts/b2/worktree.py` still read the B2 inputs in `docs/b2/` (business spec, data dictionary, author examples). D's brief decides whether B3 copies them or keeps reading B2's.
- 2026-11-29T09:34Z Stop: the first builder start failed, because the lead tree has no `data/manifest.json` and the guard refuses the data step. BLK-2. Phase 2 Blocked.
- 2026-11-29T09:34Z Phase 3 start, with the backlog list only, which is lead docs work and needs no builder.
- 2026-11-29T09:37Z Phase 3 backlog list done, `docs/b3/backlog.md`, 27 items. Ruling: the "Later" notes on stale docs and comments go to one lead docs pass, not to branches. Ruling: the `builder.md` Grep note is a pinned file, so it is out of B3 code scope.
- 2026-11-29T09:37Z Ruling: backlog item 14, `next` keeps the marker, edits pinned `launch.py`, so it is added to BLK-1.
- 2026-11-29T09:38Z Stop: the lead cannot Read the B2 tree, because no allow rule exists for it, so the diagnosis cannot run. BLK-3. Phase 3 Blocked.
- 2026-11-29T09:38Z Ruling: Phase 4 does not start, because its stated assumption, the diagnosis, is not met, and the pool and harness items also wait on BLK-2. Every track waits on the operator, so the lead runs the stop procedure.
- 2026-11-29T09:38Z Ruling: the stage-end full run is known to go red on the two `test_b3_bootstrap.py` tests until `records-tests` merges, and that fix needs a builder (BLK-2). The lead starts the run anyway. If the only red tests are those two, the lead writes the stage report with that noted and stops, rather than sitting idle with no fix possible.
- 2026-11-29T09:43Z Stage-end full run 46248489860 on `3f50dfb4`: red only on the two known `test_b3_bootstrap.py` tests. Stage O1 report written. Stage stop O1: every track waits on BLK-1, BLK-2 or BLK-3.
- 2026-11-29T10:10Z Stage O2 start, after the watcher logged stage O1 done at 09:48:34Z. Operator rulings from toq, 10:15Z: BLK-2 closed (data step run, manifest f9650b5a); BLK-1 closed with a go for a branch that edits `launch.py` and `watcher.py` plus backlog item 14, reviewed by olliz, re-pinned by toq; BLK-3 is a user item, worked around. Phase 2 In progress again. Phase 3 In progress except the diagnosis.
- 2026-11-29T10:10Z Ruling: the new branch is `launch-config`, after `batch-config`. Once it merges, the approval pin test fails on the two script hashes until toq re-pins. The lead tells toq at the merge.
- 2026-11-29T10:10Z `records-tests` builder started. `launch-config` brief written. Ruling: its branch CI is red on the pin test for `launch.py` and `watcher.py` by design, because toq re-pins only after the merge. The lead accepts that one named failure at merge and nothing else.
- 2026-11-29T10:16Z Merged `op/b3-records-tests` at 994ea30c as `ed418cd0`: APPROVED, CI 46251223043 green.
- 2026-11-29T10:29Z Merged `op/b3-batch-config` at 9818f968: APPROVED after one nit pass (absolute paths refused; `.gitignore` comment made true), CI 46252296008 green. Plan item Results outside the tree done. Ruling: the three old `eval/results/` ignore lines fold into `/eval/results/`.
- 2026-11-29T10:49Z Merged `op/b3-launch-config` at ee9bcb46 as `be983f69`: APPROVED after fix round 1 (docstring wrap; bounded 5 s lead recheck in `next`), CI 46253861344 red only on the expected pin test. Plan item Batch config done; backlog 14 done. BLK-4 opened: toq re-pins both scripts before any restart. Ruling: while BLK-4 is open, a branch whose only CI failure is that named pin test may merge; any other red stops merges.

## Later

- 2026-11-29T10:16Z From the `records-tests` reviewer: `docs/plans/b3-plan.md` is typed out at several places in `tests/scripts/test_b3_bootstrap.py`; one module constant would hold it.
- 2026-11-29T10:30Z From the `batch-config` reviewer: `_outside_tree` in `scripts/b2/batch_config.py` compares path text only, so a `results` path that reaches into `tree` through `..` or a symlink passes; and `state` and `records` may be absolute. Neither is in the brief.
- 2026-11-29T10:50Z From the `launch-config` reviewer: a `ps` failure in the first `lead_alive` call inside `next` reports as "the kickoff failed"; a YAML parse error in `batch_config.load` prints several lines, not one; `test_a_bad_config_refuses_to_start` would run the real watcher loop to its 60 s timeout if the refusal regressed.
- 2026-11-29T10:49Z From the `launch-config` round 1 reviewer: a `next refused:` line does not say whether the kickoff already went out, so the operator reads `status` before running `next` again.
