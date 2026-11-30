# Stage O6

Written 2026-11-30 by the B3 lead, at the O6 stage end. The stage ran from 14:31Z on 2026-11-30, on the user's go relayed by toq. It held the O6 offline code in the order toq gave: retire the `eval` line budget, the validity fixes, the D−N rows by skill group, then `direct-api-extract`.

## Merged

These branches merged on `b3` this stage, each in its own merge commit. A fresh reviewer APPROVED each one, and each had a green CI run, or one under the waiver the table names.

| Branch | Merge | Track |
|---|---|---|
| `eval-budget-retire` | `42f74fa7` | The `eval` line budget becomes `(None, None)`. Every other budget and the 1.2 ratio stay |
| `validity-fixes` | `687e07b6` | M-a, M-b, M-d with olliz's types 6, and the scrub entry with its table test |
| `k-reference` | `a878f4fc` | Audit MUST 5: K's reference files in K's text, with their hash and size in the manifest |
| `extract-check` | `39cf8f14` | The extractor blind check: the blind sheet, the verdict file and the report table |
| `dn-skill-groups` | `93427f40` | The three D−N rows by skill group, with the stratified bootstrap and its seed |
| `direct-api-extract` | `a12b28f5` | The scoring extractor follows `llm.route`, as the runner does. Merged under a one-branch test ratio waiver at 34 test lines for 9 source lines, with every test shard green |

- **Docs:** These changed this stage, as docs-only commits:
  - The plan's progress line, ticked after each merge. toq re-pinned it after each tick.
  - The board records three rules from the user and olliz, relayed by toq: small follow-ups fold into the branch that caused them, olliz's boundary on that fold, and branch deletes at each stage end.
  - The lead's own rule from the `extract-check` scope fence red: the lead pushes `b3` before asking a builder to merge it.
- **Stage mypy fix:** `stage-mypy-4` merged as `12c53312`. It fixes the 3 full mypy errors the first full run found, all from `extract-check`, and it is type-only.

## Merged branches to delete

The user deletes these at the stage end. The lead deletes no branch.

- `op/b3-eval-budget-retire`
- `op/b3-validity-fixes`
- `op/b3-k-reference`
- `op/b3-extract-check`
- `op/b3-dn-skill-groups`
- `op/b3-direct-api-extract`
- `op/b3-stage-mypy-4`

The lead deleted the local `op/b3-extract-check` and `op/b3-dn-skill-groups` branches with `git branch -d` before toq's 16:16Z rule. Their origin branches are left to the user.

## Stage-end full run

- **First run, red:** Run 46461516572 on `3604bd71` was red only in Stage mypy, and every test shard was green. It found 3 errors in 2 files, all from `extract-check`. `stage-mypy-4` fixes them.
- **Second run, green:** Run 46464355245 on `55a93e82`, after `stage-mypy-4` merged, is green in every job, Stage mypy included.
- **Third run:** toq's `591ac1db` then unpinned the plan and changed `tests/scripts/test_b3_bootstrap.py`, so the stage end needs a run that covers it. Run 46465313295 on `7495f2c0` is green in every job.

## In flight

None. No builder or reviewer is out.

- **Local only:** `op/b3-genie-error-sql` at `1f536721` stays as the record of the 2026-11-29 15:30Z drop. Its gap is under Later in the audit log.

## Open blocked entries

None.

## Counts this stage

From the builder reports and the board:

- **Fast check exit 3s:** 0.
- **Denied calls:** No denied call was retried, except the one the lead logged as a finding.
  - **Builders:** 3. `extract-check` had 2. `dn-skill-groups` had 1, a `git grep` with several `-e` flags. Its builder then ran a plainer `git grep`, which is a retry in another form. The lead logged it as a finding, and the later briefs say a narrower or plainer form of a denied command counts as a retry. The other builders had none.
  - **Reviewers:** 0.
  - **Lead:** 3: `git push origin 433fedd5:b3`, `gh run rerun ... --failed` and `gh run watch`.
- **Fix rounds:** 0. Nit passes went to `validity-fixes`, `k-reference` and `direct-api-extract`.
- **Builder `git merge b3` commits:** 5, each one the lead asked for: `validity-fixes` 1, `k-reference` 1, `extract-check` 2 and `stage-mypy-4` 1. The first `extract-check` merge took a local `b3` commit the lead had not pushed, so CI's scope fence went red, and a second clean merge fixed it. `direct-api-extract` fast-forwarded to `941dac8b` before its first commit, with no merge commit.

## Next stage

O7 starts in this session, by the user's decision of about 16:55Z. Every item is docs or offline work until a live step gets the user's go.

1. Pre-registration 2: one page with a run manifest, from olliz's "Watch for O7" list. It names the AI Gateway as the batch's one model route, and it is hashed before the first scored run. seq reviews it.
2. seq's reviews of the design file and the B2 diagnosis.
3. The 30 calibration questions, written and keyed by question author and key checker subagents under the pool rules in Phase 4 of the plan. seq reviews the keys.
4. Live and paid steps wait for the user's go: each calibration round of W at about $6. B3 stays on the AI Gateway, so the direct API switch, with its key, guard and settings change and its paid smoke call, moves to B4.
5. The lead's denied `git ls-tree` call at about 16:43Z counts in O7.
