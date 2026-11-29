# B2 hand-off

**Written:** 2026-11-29T11:19:19Z by the B2 lead, for step C-14, under daz's 11:19:07Z ruling. quick's review of `docs/b2/write-up.md` at 31ee226 found no high or medium item, and its 6 approved fixes land in the same commit as this file, under daz's 11:20:17Z ruling. The step that stops the lead and the watcher waits for daz's go.

## Final SHA

- **Branch:** `b2` on `origin`. The hand-off SHA is the b2 commit that holds this file's last edit. The lead sends it to daz when the CI run on it is green.
- **Last commit:** After daz's go, one last docs commit ticks the stop step in the plan, just before the stop. The lead sends its SHA to daz too.
- **Tag:** `b2-start` is at e6518569 and never moved after B2.a started.
- **Main:** No session pushed `main`. The operator merges `b2` and pushes `main`.

## What B2 holds

- **Plan:** `docs/plans/fix-benchmarking-plan.md`. Phases 0 to 7 are Complete. Phase 8 is C-13, the write-up, and C-14, this hand-off.
- **Write-up:** `docs/b2/write-up.md`. It carries the tagged report's 39-question tables as the code-of-record view. It cites the 38-question headline by reference to MAIN `docs/runs/b2-report.md`, with quick's script hashes.
- **Section notes:** `docs/b2/steps.md`.
- **Questions and keys:** `docs/b2/questions/`, from R10 at b2 3ba062fc52b6827f097caa7011c3fdbf73046cb5. The folder hashes to the manifest's `holdout_sha256`, `7e9cf917…a87`.
- **Stage reports:** `docs/b2/stages/`.
- **Results:** `eval/results/` is git-ignored and stays in this worktree.

## Audit log

- **File:** `docs/b2/audit-log.md`. Each ruling, phase start, phase end and Codex run has its own entry, with the time from `date -u`, newest first.
- **Later:** The "Later" section at the end lists the post-B2 backlog. Its top items are the following.
  - The 38-question report from the tagged CLI on a CQ19-filtered copy.
  - The O-16 relaxed parse rescore.
  - A Genie space or arm filter for the query-history audit.
  - Arm D route and SQL-quality rows from Genie SQL that never reached `runs.jsonl`.

## Blocked list

`docs/b2/blocked.md` holds 33 entries, BLK-1 to BLK-33. Every one is Closed or Resolved, so none is open at hand-off. Some closed entries sit under the file's "Open" heading, kept there in order next to the entries they explain.

| Entries | What they were | How they closed |
|---|---|---|
| BLK-1 to BLK-4 | Kit and permission gaps for builders: git in worktrees, the pre-commit config, the `pharma-bench` lines and probe files | Operator kit fixes |
| BLK-5 to BLK-10 | Codex auth, the leak scan rule, the C-2 federation check and the Codex read check flag | Operator answers and kit fixes |
| BLK-11 to BLK-17 | The parity test budget, scoring allow rules, the build output row, Docker and the C-1 re-score input | Operator rulings and kit fixes |
| BLK-18 to BLK-25 | C-3 live steps: the Aura id, live env settings, OpenSSL, the page owner, certifi, knowledge pages, the Genie title and the Fabric lakehouse name | Operator answers and the C-3 ruling |
| BLK-26 to BLK-31 | Pilot setup: the ic_goal key mismatches, slow CQ21, `DATABRICKS_HOST`, the role keys, warehouse use and the governance compile | Operator answers and reruns |
| BLK-32 and BLK-33 | The untracked P0, B2 and C-12 results that tripped the manifest tree check | daz's local exclude, option (a) |

## Spend

| Step | Spend | Cap |
|---|---|---|
| C-4 pilot | $5.19 | $15 |
| C-9 P0 | $4.57 | $25 |
| C-10 B2.a | $21.95 | $60 |
| C-11 B2.b | $21.68 | $60 |
| C-12 second model | $4.24 | $20 |

No cap was passed.

## Left for the operator

- Merge `b2` into `main` and push it.
- The operator worktrees under the B2 scratch folder, such as `op-b2-scope` and `op-b2-leakscan`, are the operator's to keep or remove. No B2 builder or reviewer worktree is open.

## Last step

After daz's go, the lead runs `uv run python scripts/b2/launch.py stop < /dev/null` to stop the lead and the watcher. That ticks the plan's last Phase 8 item.
