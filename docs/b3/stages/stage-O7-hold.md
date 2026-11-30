# Stage O7, hold

Written 2026-11-30T20:57Z by the B3 lead. The user told toq at about 19:00Z to put B3 on hold after O7's blind keying. toq confirmed it in toq's own words at 19:27Z. This file follows `docs/b3/stages/stage-O7.md`, which records the stop on BLK-6.

- **O7 is not complete:** The 30 calibration questions are written and keyed blind. seq's rulings on the key comparison are still open, so O7 is Blocked on them.
- **The marker is O7:** By toq's word, the stop marker is `O7`.
- **This file holds no question text, keys or SQL:** They stay in the sealed area, out of git. The paths and file counts are below.

## Finished

1. **BLK-6 closed at 19:00Z:** The user chose option (a), and toq's `50616fcf` lets `question-author` and `key-checker` run.
2. **Calibration author:** The author wrote KQ01 to KQ30 from `docs/b3/author-briefs/kq-1.md`, 10 per skill group. Its counts are 4 easy, 16 medium and 10 hard, with `w_answerable` true on 18 and false on 12.
3. **Lead checks on the author:** The validator returns OK, and its rerun mode passes all 30. Every `reads.log` path is in the author view or the author's folder. Neither duck log names a forbidden path.
4. **Blind key checker:** The lead wrote the inbox with id, role, purpose and question only. A fresh key checker keyed all 30. Its validator run is OK, and its reads are clean.
5. **Key comparison:** The lead paired the facts of all 30. Every paired fact agrees at the stricter tolerance, and every crossing key matches. The lead names no query wrong.

## Left open

These wait on seq's rulings through toq. The board's 20:57Z FOR TOQ line gives each one with the lead's proposed call.

- **Main facts with no main partner:** 7 questions, KQ01, KQ03, KQ07, KQ13, KQ22, KQ28 and KQ29.
- **`w_answerable` splits:** 10 questions, KQ01, KQ02, KQ03, KQ04, KQ08, KQ09, KQ18, KQ22, KQ24 and KQ30. The author tags them false and the checker true. KQ01, KQ04 and KQ22 are on the W floor, so they need `true`.
- **Tables of record:** 17 questions, where the checker adds lookup tables that the author leaves out.
- **Dropped supporting facts:** 3, one each in KQ01, KQ16 and KQ19, logged in the audit log.
- **Checker ambiguities:** 11 questions have other readings recorded in the checker's key files.
- **Fold-ins:** Each fold-in is an author revision run or a checker rekey. Under the hold, none starts until toq says so.
- **Calibration round of W:** It waits for the user's go.

## Sealed files

All paths are under `~/projects/neo4j-field/semantic-pharma-b3-sealed/`. The lead's allow list has no sha256 command for the sealed area. toq computes the sha256 hashes so that a later session can check these files.

| Path | Files | What |
|---|---|---|
| `question-author/reads.log` | 1 | The author's read log, 157 lines |
| `question-author/summary.yaml` | 1 | The author's counts and self-checks |
| `question-author/duck-20261130T190111Z.log`, `question-author/duck-20261130T190616Z.log` | 2 | The author's duck logs |
| `question-author/explore/` | 29 | The author's scratch queries, `e01.sql` to `e29.sql` |
| `question-author/author/trap-notes.yaml` | 1 | The author's trap notes |
| `question-author/author/questions/` | 30 | `KQ01.yaml` to `KQ30.yaml` |
| `question-author/author/sql/` | 111 | The author's main, hop and misreading queries |
| `key-checker/reads.log` | 1 | The checker's read log |
| `key-checker/summary.yaml` | 1 | The checker's counts and self-checks |
| `key-checker/duck-20261130T202025Z.log` | 1 | The checker's last duck log |
| `key-checker/keycheck/inbox/` | 31 | `KQ01.yaml` to `KQ30.yaml` and `run-1.yaml`, written by the lead |
| `key-checker/keycheck/keys/` | 30 | `KQ01.yaml` to `KQ30.yaml` |
| `key-checker/keycheck/sql/` | 72 | The checker's queries |
| `key-checker/probe/` | 22 | The checker's probe queries, `p01.sql` to `p22.sql` |

## Merged

No branch merged since `stage-O7.md`. Docs-only commits on `b3` this stage: `e7ffd289`, `8bb3d4d9`, `babd2a72`, `d52d9bbb` and the commit that holds this file.

## Merged branches to delete

The user deletes this at the stage end. The lead deletes no branch.

- `op/b3-question-check`

## Stage-end full run

No product code changed since the O7 stop, whose full run 46473757579 on `9e5c7470` is green. toq's `50616fcf` changed the guard, and its push run is green. The push run of this file runs full mypy. The lead also starts a full run on this file's commit and gives its result to toq before it writes the marker.

## In flight

None. No builder, reviewer, author or key checker is out.

## Open blocked entries

None in `docs/b3/blocked.md`. The open points above wait on seq through toq, not on a hard limit.

## Counts this stage

- **Fast check exit 3s:** 0.
- **Denied calls:** 5.
  - **Question author:** 3, none retried.
  - **Key checker:** 2, none retried.
  - **Builders, reviewers and the lead:** 0.
- **Fix rounds:** 0.
- **Builder `git merge b3` commits:** 0.
- **Other findings:**
  - The author rebuilt `reads.log` from its folder listing after its history was cut.
  - The author left an `explore/` folder that its report did not name.
  - The checker's key files have no `forbidden_tables` field.
  - `duck.py` overwrites its log on each run, so only the last run's log is kept.
  - The checker's notes counted 18 questions at 0 hops, but its summary gives the recount of 16.
  - At 19:02Z the lead first wrote a board time without `date -u` and corrected it.

## Next stage

When the user or toq ends the hold:

1. seq rules on the open points. The lead folds them in with one author revision run and, for changed questions, one checker rekey.
2. O7 ends when the questions and keys are settled. The calibration round of W, at about $6, waits for the user's go.
