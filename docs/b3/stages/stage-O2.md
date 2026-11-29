# Stage O2

Written 2026-11-29T15:30Z by the B3 lead. The stage ran from 10:10Z, when toq closed BLK-1 and BLK-2. The lead goes on to stage O3 by itself.

## Merged

Seventeen branches merged on `b3` this stage, each APPROVED by a fresh reviewer with a green CI run, or a run red only on the BLK-4 pin test while that ruling held.

| Branch | Merge | Track |
|---|---|---|
| `records-tests` | `ed418cd0` | Phase 2 CI upkeep |
| `batch-config` | `5798ff30` | Phase 2 batch config, results outside the tree |
| `launch-config` | `be983f69` | Phase 2 launcher and watcher read the config, backlog 14 |
| `rules` | `a42c970d` | Phase 2 allow rules per stage |
| `ready` | `d4595777` | Phase 2 live-readiness check |
| `grants` | `8ec6e890` | Phase 2 live-readiness check, grants item |
| `launch-pin` | `7159c861` | Phase 2, the BLK-4 fix |
| `go-rules` | `220d173e` | Phase 3 backlog 1 |
| `holdout-audit` | `f0f7be02` | Phase 3 backlog 2 |
| `layer-snapshot` | `45cf3e38` | Phase 3 backlog 3 |
| `history-route` | `51c0652c` | Phase 3 backlog 4 |
| `report-wording` | `98647b79` | Phase 3 backlog 5 |
| `validator` | `1798dbb8` | Phase 3 backlog 6 |
| `leak-scan-dropped` | `68ad35c6` | Phase 3 backlog 8 |
| `key-check-entry` | `bac02ef2` | Phase 3 backlog 9 |
| `stage-mypy-o2` | `fdb45b23` | Stage mypy fix |
| `arms-config-dir` | `912b98cc` | Phase 3 backlog 10 |

- Backlog 7 closed with no branch, because an existing test already covers it.
- Backlog 11 closed with no branch at 15:30Z. The `genie-error-sql` builder could not reach a CLEAN fast check, and item 4's query-history fill already gives route rows to the runs it names. See the board.
- toq's `83cf5ad8` re-pinned `launch.py`, `watcher.py` and the plan, and newly pinned `b3.yaml` and `batch_config.py`.
- Phase 2 is Complete since 11:59Z.

## Stage mypy

The first stage-end full run, 46275733405 on `668d082a`, was red only in Stage mypy, at `src/pharma_eval/scoring/report.py:342`. The fix branch `stage-mypy-o2` merged as `fdb45b23`, with full mypy clean on 366 files.

## Stage-end full run

Run 46278333973 on `4972396c` is green. Since then `b3` moved by docs only: the diagnosis, this file and the lead records.

## In flight

- **B2 diagnosis:** `docs/b3/b2-diagnosis.md` is written and committed. It waits for seq's review, which goes through the operator.
- No builder or reviewer is running.

## Open blocked entries

None. BLK-1 to BLK-4 are closed.

## Counts this stage

From the builder reports:

- fast check exit 3s: 0
- denied calls: 7 (`ready` 2, `launch-pin` 3, `history-route` 1, `arms-config-dir` 1), none retried
- fix rounds: 4 (`launch-config`, `rules`, `report-wording`, `leak-scan-dropped`)
- builder `git merge b3` commits: 3, each one the lead asked for (`go-rules`, `history-route`, `arms-config-dir`)

## Next stage

1. Backlog 26: the O-16 relaxed-parse rescore code, briefed next. Its result goes to quick as a disclosure item only.
2. seq reviews the diagnosis. Phase 4 starts once Phase 3 is Complete.
3. The rest of the Phase 3 backlog, one builder at a time: items 27, 13, 15 to 18, 20 to 23 and 25, and the item 19 layer content before any Phase 4 deploy.
4. Each `eval` brief now sizes its tests to the fast check's test ratio of 1.2 added test lines per added source line, as well as net zero.
