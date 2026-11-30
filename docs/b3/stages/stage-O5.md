# Stage O5

Written 2026-11-30 by the B3 lead, at the O5 clean stop. The stage ran from the O4 checkpoint at 2026-11-29T21:44Z. From about 23:49Z it followed the user's choices for the night, and from about 00:40Z the user's cuts, as the rev 11 note in the plan records.

## Merged

These branches merged on `b3` this stage, each in its own merge commit. A fresh reviewer APPROVED each one, and each had a green CI run.

| Branch | Merge | Track |
|---|---|---|
| `eval-budget-4` | `085174f2` | The `eval` budget `(8596, 7948)` for `haiku-harness` only |
| `haiku-harness` | `787c52a0` | The Haiku harness with the long-prompt price tier. The user's cut 2 leaves it dormant in B3 |
| `eval-budget-5` | `1ce489bc` | The `eval` budget `(8691, 8061)` for `b3-families` only |
| `eval-budget-6` | `1215fdc6` | The `eval` budget `(8780, 8217)` for `direct-api` |
| `direct-api` | `9b92be47` | The direct Anthropic API route for the runner, offline code only |
| `b3-families` | `6baaa898` | The scoring rows under pre-registration 1.9: A1 to A6 on W, K, D and N, with Holm over those 6 |
| `eval-budget-7` | `e6ea304f` | The `eval` budget `(8781, 8220)` for `stage-mypy-3` only, on olliz's GO |
| `stage-mypy-3` | `bc21c3f9` | The Stage mypy fix for 24 full mypy errors, type-only |

- **Docs:** These docs changed this stage, as docs-only commits:
  - The pre-registration went from version 1 to 1.9 under seq's checks and olliz's and toq's rulings. seq's last light check, of `8d1b7e45..7b09bba2`, is READY.
  - The design file follows the user's cuts.
  - Four read-only audits are in `docs/b3/audits/`.
  - The tuned layer plan doc is written. The user's cut moved tuning to B4.
  - toq committed gogogo's review as `docs/b3/review-v2.md`.
- **The user's cuts:** The user made three cuts at about 01:15Z. Each benchmark arm runs once. The new questions go from 180 to 90. Haiku, tuning and the W screen leave B3. After that, the user's "yes let's do that" brought the D−N rows by skill group back into B3's report, as descriptive rows.

## Stage-end full run

- **First run, red:** Run 46335265826 on `3305abb7` was red only in Stage mypy, and every test shard was green. It found 24 errors in 3 files, from `direct-api` and `b3-families`. `stage-mypy-3` fixes them.
- **Second run, green:** Run 46338537530 on `bc21c3f9`, after `eval-budget-7` and `stage-mypy-3` merged, is green in every job, Stage mypy included. It finished at about 02:08Z.

## In flight

None. No builder or reviewer is out.

- **Local only:** `op/b3-genie-error-sql` at `1f536721` stays unpushed. It is the record of the 15:30Z drop, and its gap is under Later in the audit log.

## Open blocked entries

None.

## Counts this stage

From the builder reports and the board:

- **Fast check exit 3s:** 0.
- **Denied calls:** Every count here is from the board, and no denied call was retried.
  - **Builders:** 7. `direct-api` had 2. `b3-families` had 2, both `git fetch origin b3`. `eval-budget-7` had 3: a `git grep` refused for the word `eval`, and two `find -exec wc -l` calls. Its builder then counted with `wc -l` globs, which is a retry in another form, and the lead logged it as a finding. The other builders had none.
  - **Reviewers and audits:** 4. `haiku-harness`'s reviewer had 1, a bare `eval` path. The agent-libraries audit had 1, a Read of the SDK's credentials code. `eval-budget-7`'s reviewer had 1, a `git ls-tree`.
  - **Lead:** 4. One was a grep with backticks in its pattern. One was the guard refusing a merge of `eval-budget-7`, because `b3` had moved by the tested `docs/b3/approval.md`.
- **Fix rounds:** 5. `haiku-harness` had 1, the trim. `direct-api` had 2, and `b3-families` had 2. Nit passes went to `haiku-harness`, `direct-api` and `eval-budget-6`.
- **Builder `git merge b3` commits:** 6, each one the lead asked for: `eval-budget-4` 1, `haiku-harness` 1, `direct-api` 1, `b3-families` 1, `eval-budget-7` 1 and `stage-mypy-3` 1. The `stage-mypy-3` builder reported its asked merge as a fix round. The lead counts it as a merge, not a round.

## Next stage

1. Retiring the `eval` line budget, as olliz ruled at the `eval-budget-7` GO. It is O6's first item.
1. One branch for the D−N rows by skill group, with the stratified bootstrap and its seed. It follows pre-registration 1.9's 4 conditions and folds in the `b3-families` round 3 nits from Later. It merges before the batch tag, and it starts with an `eval` budget sized from its measured counts.
2. `direct-api-extract`, the extractor switch to the direct API.
3. The audit MUSTs M-a to M-e that the user's cut 1 keeps.
4. Pre-registration 2, which lists the descriptive gap set.
5. The question pool, under the rules in Phase 4 of the plan. The calibration run of W is a live step and needs the user's go.
