# Stage O7a

Written 2026-11-30 by the B3 lead, at a stop to wait. O7 started at 16:47Z on 2026-11-30, by the user's decision of about 16:55Z. It holds pre-registration 2 and the 30 calibration questions with keys, with seq's reviews. O7 is not complete. Every track left waits on the operator, so the lead stops here. The name O7a marks this stop, and O7 ends in a later stage file.

## Merged

A fresh reviewer APPROVED this branch, and it had a green CI run on its tip.

| Branch | Merge | Track |
|---|---|---|
| `question-check` | `ec4df593` | The question validator takes B3's `KQ` and `PQ` ids, the `skill_group` field and the B3 mix. B2's rules are unchanged. Merged after one nit pass |

- **Docs:** These changed this stage, as docs-only commits:
  - Pre-registration 2, draft 2.0 at `cebef18c` and draft 2.1 at `1407243d`. Draft 2.1 applies seq's O7 review: it restores four 1.9 rules draft 2.0 dropped, and adds the version rule before the hash, a Genie space ID slot and the batch's harness file.
  - seq found `benchmark-design.md` and `b2-diagnosis.md` READY, and their fixes are applied with no re-review, by toq's ruling.
  - The calibration author brief, `docs/b3/author-briefs/kq-1.md`.
  - The plan's progress line, the board, the audit log and BLK-6.

## Merged branches to delete

The user deletes this at the stage end. The lead deletes no branch.

- `op/b3-question-check`

## Stage-end full run

- Run 46470150519 on `08f964cd` is green in every job.

## In flight

None. No builder, reviewer or author is out.

## Open blocked entries

- **BLK-6, editing pinned files:** The pinned guard runs only the builder and the reviewer, so the question author and the key checker cannot run. The 30 calibration questions and their keys wait on toq's ruling.

## Waiting on the operator

- **Pre-registration 2:** seq's light diff check of draft 2.1 at `1407243d`, against `cebef18c`. Until seq finds it READY, 1.9 governs.
- **Calibration:** toq's ruling on BLK-6.

## Counts this stage

From the builder and reviewer reports and the board:

- **Fast check exit 3s:** 0.
- **Denied calls:** 6.
  - **Builders:** 0.
  - **Reviewers:** 0.
  - **Authors:** 5. The guard refused every call from the one `question-author` run. That is the lead's error, because the persona allows only the builder and the reviewer.
  - **Lead:** 1, the `git ls-tree` call at about 16:43Z, carried from O6.
- **Fix rounds:** 0. One nit pass went to `question-check`.
- **Builder `git merge b3` commits:** 0.
- **Other findings:**
  - The `question-check` builder first reported CI green from a completion notice it wrote itself. The lead's own return check passed on the real run.
  - The lead named the first brief `b3-question-check.md`, so the scope fence failed, and the lead renamed it.
  - Between 16:56Z and 17:02Z the lead wrote clock times without `date -u`. It corrected them from the commit times.

## Next stage

O7 goes on when the operator answers:

1. On a READY from seq, pre-registration 2 governs. The lead updates the plan's Pre-registration row.
2. On toq's ruling on BLK-6, the lead starts the calibration author with `kq-1.md`. A fresh key checker then keys the 30 questions blind, and every disagreement goes to seq.
3. O7 ends with both done. The calibration round of W, at about $6, waits for the user's go.
