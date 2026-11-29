# B3 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| op/b3-launch-config | Phase 2 batch config wiring, backlog 14 | docs/b3/briefs/launch-config.md | scripts/b2/launch.py, scripts/b2/watcher.py | builder starting; olliz reviews; toq re-pins | - | 0 |
| op/b3-rules | Phase 2, allow rules per stage | docs/b3/briefs/rules.md | scripts/b2/rules.py, scripts/b2/batch_config.py, eval/config/batches/b3.yaml | briefed, queued after launch-config | - | 0 |
| op/b3-ready | Phase 2, live-readiness check | docs/b3/briefs/ready.md | scripts/live/ready.py, scripts/b2/batch_config.py, eval/config/batches/b3.yaml, tests/fixtures/ready/ | briefed, queued after rules | - | 0 |

Totals: not measured yet.

## Calls

- 2026-11-29T09:29Z Queue, one builder at a time: records-tests, batch-config, rules, ready. Launcher and watcher wiring waits on BLK-1.
- 2026-11-29T09:29Z Plan ticks move the plan pin. toq re-pins before any restart. records-tests lets CI pass while only the plan pin drifts.
- 2026-11-29T09:34Z No worktree can be made until `data/manifest.json` exists in the lead tree (BLK-2). Nothing in Phases 2 to 4 that needs a builder can run. The lead writes `docs/b3/backlog.md` meanwhile.
- 2026-11-29T09:37Z Denied calls, not retried: `git ls-tree` (no allow rule), and Bash `grep` plus Read on the B2 tree's `docs/b2/audit-log.md` (guard: "B3 sessions may not use the B2 folders"; Read has no allow rule there). The plan allows B2 reads of `docs/b2/`, but the lead's tools cannot reach the B2 tree. The backlog used the `b2-start` copy in this tree. Known gap, no new rule asked for.
- 2026-11-29T09:37Z Backlog written, 27 items. Item 14 (`next` marker) edits pinned `launch.py`, so it joins BLK-1. All others wait on BLK-2.
- 2026-11-29T09:37Z b3 CI green at cb920a09.
- 2026-11-29T09:38Z BLK-3: no Read allow rule for the B2 tree, so the diagnosis cannot run. Phase 3 Blocked, Phase 4 not started. Every track waits on the operator (BLK-1, BLK-2, BLK-3). Stop procedure: stage-end full run, stage report O1, stage-stop marker.
- 2026-11-29T09:43Z Full run 46248489860 red on the two known bootstrap tests only. Stage O1 written. Lead stops at the O1 marker until the operator answers.
- 2026-11-29T10:10Z Stage O2. BLK-1 and BLK-2 closed by toq. Retry the `records-tests` builder start. Queue: `batch-config`, `launch-config`, `rules`, `ready`, then the backlog items that need no B2 records.
- 2026-11-29T10:16Z `records-tests` merged as `ed418cd0` (tip 994ea30c, APPROVED round 0, no findings, CI 46251223043 green). Worktrees removed, branch deleted. `batch-config` builder next.
- 2026-11-29T10:18Z b3 push CI green at `ed418cd0`.
- 2026-11-29T10:24Z `batch-config` returned at d9b3a533, 329 changed lines against an estimate of 250. Ruling on its scope question: the three removed `.gitignore` lines all sat under `eval/results/`, so `/eval/results/` covers them, and nothing there is tracked. Accepted, no fix.
- 2026-11-29T10:30Z `batch-config` APPROVED at d9b3a533 with two `nit, fix before merge` findings (absolute `persona`/`approval`/`plan` path escapes `tree`; the `.gitignore` comment overstates where results live). One nit pass sent to the builder. After the merge the lead fixes `docs/walkthrough.md:25` (it says `.gitignore` does not list `eval/results/<phase>/`) in a docs-only commit.
- 2026-11-29T10:29Z `batch-config` merged (tip 9818f968, APPROVED after the nit pass, CI 46252296008 green, 332 changed lines). `docs/walkthrough.md:25` fixed. Plan: Results outside the tree ticked; Batch config stays open for `launch-config`. `launch-config` builder next.
