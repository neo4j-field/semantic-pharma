# Stage O7

Written 2026-11-30T17:33Z by the B3 lead, at a stop to wait. O7 started at 16:47Z on 2026-11-30, by the user's decision of about 16:55Z. It holds pre-registration 2 and the 30 calibration questions with keys, with seq's reviews.

- **O7 is not complete:** Pre-registration 2 is done and governs. The 30 calibration questions and their keys wait on BLK-6, the user's guard change. Nothing else in O7 is left, so the lead stops here.
- **The marker is O7:** By toq's correction, the stop marker is `O7` even though O7 still waits on BLK-6. The launcher accepts only names like O7, so it refused the earlier marker `O7a`. `docs/b3/stages/stage-O7a.md` records that first stop, at 17:14Z, and this file replaces it.

## Merged

A fresh reviewer APPROVED this branch, and it had a green CI run on its tip.

| Branch | Merge | Track |
|---|---|---|
| `question-check` | `ec4df593` | The question validator takes B3's `KQ` and `PQ` ids, the `skill_group` field and the B3 mix. B2's rules are unchanged. Merged after one nit pass |

- **Docs:** These changed this stage, as docs-only commits:
  - Pre-registration 2, draft 2.0 at `cebef18c` and draft 2.1 at `1407243d`, with a time stamp fix in `9ffbf8a7`. seq found draft 2.1 READY, so it governs in place of 1.9. The plan's Pre-registration row says so.
  - seq found `benchmark-design.md` and `b2-diagnosis.md` READY, and their fixes are applied with no re-review, by toq's ruling.
  - The calibration author brief, `docs/b3/author-briefs/kq-1.md`.
  - The plan's progress line and Pre-registration row, the board, the audit log and BLK-6. toq logged BLK-6 in the plan's section 8 in `935a9a31`.

## Merged branches to delete

The user deletes this at the stage end. The lead deletes no branch.

- `op/b3-question-check`

## Stage-end full run

- **First stop:** Run 46470150519 on `08f964cd` is green in every job.
- **This stop:** Run 46473757579 on `9e5c7470` is green in every job.

## In flight

None. No builder, reviewer or author is out.

## Open blocked entries

- **BLK-6, editing pinned files, the user's:** The pinned guard runs only the builder and the reviewer, so the question author and the key checker cannot run. toq logged it in the plan's section 8, with option (a) recommended: the one-line `AGENT_TYPES` change at `guard_rules.py:191`, with a new pin. The lead starts no author or key checker until the user answers.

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
  - The lead wrote the stop marker as `O7a`, which the launcher refuses. toq removed it by hand.

## Next stage

O7 goes on when the user answers BLK-6:

1. With the guard change, the lead starts the calibration author with `kq-1.md`. A fresh key checker then keys the 30 questions blind, and every disagreement goes to seq.
2. O7 ends when the questions and keys are done. The calibration round of W, at about $6, waits for the user's go.
