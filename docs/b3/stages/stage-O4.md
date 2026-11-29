# Stage O4

Written 2026-11-29T21:44Z by the B3 lead, at the O4 checkpoint. The stage ran from 17:07Z, after the O3 clean stop. Its middle followed plan rev 9 and rev 10. Running work goes on across this checkpoint, and stage O5 runs to the 03:00Z stop.

## Merged

Eleven branches merged on `b3` this stage, each in its own merge commit. A fresh reviewer APPROVED each one, and each had a CI run with every test shard green.

| Branch | Merge | Track |
|---|---|---|
| `drift-sections` | `9e074f8c` | Phase 3 backlog 34, Table 12 takes any number of sections |
| `eval-budget-2` | `a849a01d` | The `eval` budget `(8557, 7922)` for the metric branches |
| `context-cost` | `cba1cc64` | Backlog 28, metrics 1 and 2 |
| `context-ratios` | `fbd9f87c` | Backlog 29, metrics 7, 5 and 6 |
| `context-precision` | `b5d500e3` | Backlog 30, 31 and 32, metrics 3, 4 and 8 |
| `stage-mypy-1` | `325a250a` | Stages, the stage mypy fix |
| `semantic-budget` | `c659f5e2` | The `semantic` budget for fix 1 |
| `uc-context` | `5fce34a9` | Phase 4 fix 1, tuned arm D's Unity Catalog context tool |
| `new-arms` | `bcbc8d96` | Phase 4, harness code for arms T and K, cut to 5 arms by rev 10 |
| `eval-budget-3` | `a37ec010` | The `eval` budget `(8586, 7922)` for `haiku-harness` only |
| `stage-mypy-2` | `040e89af` | Stages, the fix for the 4 full mypy errors from `uc-context` |

- **Three waivers:** Three branches each merged alone under a test ratio waiver. Each `b3` push run was red on the ratio line only, and a fully green docs push followed it.
  - **`uc-context`:** olliz's waiver at 1.60, for 237/148, under condition (C).
  - **`new-arms`:** olliz's waiver at 1.71, for 190/111, under condition (C).
  - **`stage-mypy-2`:** The lead granted this waiver at 5/1, for a type-only fix. olliz ratified it at 21:40Z. From then on, the lead grants no waiver itself.
- **The first O4 full run:** Run 46311826781 on `d94a6c4f` was red only in Stage mypy, with 4 errors from `uc-context`. Every test shard was green. `stage-mypy-2` fixed them.
- **Backlog 33:** The B2 numbers on `b3` are in `docs/b3/b2-diagnosis.md`. Every number in B2's own report came out the same.
- **Design and pre-registration:** `docs/b3/benchmark-design.md` and `docs/b3/preregistration.md` are updated to rev 10, with olliz's points folded in. Both wait for seq's review.
- **Plan:** toq re-pinned the plan for rev 9, rev 10, the direct API section in `9b25a269`, and the lead's 21:14Z plan pass in `7f98eabd`.

## Stage-end full run

- **First run, red:** Run 46311826781 on `d94a6c4f` was red only in Stage mypy, and every test shard was green. `stage-mypy-2` fixed the 4 errors.
- **Second run, green:** Run 46313494795 on `801c44f31a3eaf00d9701f6996ac5ca32e50d6d8` is green, with Stage mypy and every test shard. That tip holds every merge listed above. It is not `5fce34a9`.

## In flight

- **`eval-budget-4`:** This branch sets the `eval` budget to `(8596, 7948)`, for `haiku-harness` only, as olliz confirmed at 21:40Z. It is CLEAN at `0b08b854` with CI 46313219030 green, and it is in review. It does not merge before 22:15Z.
- **`haiku-harness`:** It brings in the Haiku harness file and prices each call on its own card. The builder built all 4 rules and stopped unpushed at `57e05afa`, over the budget and the 1.2 ratio. After `eval-budget-4` merges, the same builder trims its tests under olliz's three MUSTs:
  - at most 68 added test lines, with 7948 as the ceiling;
  - two more test rows;
  - a diff of at most 190 lines.

## Waiting

None of these is a hard limit, so none has a `blocked.md` entry.

- **`knowledge-gaps`, backlog 19:** It is held, and it joins the tuned layer plan, with its redeploy After B3.
- **Scoring and report rows:** The brief waits for seq's review of the pre-registration.
- **Question pool:** It starts tonight only if the author and key-check runs can be committed before 02:00Z. Otherwise it waits for the next session.
- **Direct Anthropic API:** It is planned as the next session's first item, and it waits for the user's go.

## Open blocked entries

None.

## Counts this stage

From the builder reports and the board:

- **Fast check exit 3s:** 0.
- **Denied calls:**
  - **Builders:** 9, none retried. They were `context-cost` 1, `context-precision` 1, `semantic-budget` 2, `uc-context` 1 and `new-arms` 4. Most were read-only git plumbing, such as `git ls-tree`, or a pattern the guard reads as a shell `eval`. The `stage-mypy-2`, `eval-budget-4` and `haiku-harness` builders had none.
  - **Reviewers:** 6. They were `context-ratios` 2, `uc-context` 1, `new-arms` 1, `eval-budget-3` 1 and `stage-mypy-2` 1. That last one was a `uv run python -c` probe.
  - **Lead:** 7 named on the board. They were a `git fetch`, a `gh run watch`, a `git ls-files` with a bare `eval` path, WebSearch for the Pricing page, two Bash `grep` patterns with `\$` or backticks, and one merge the guard refused because `b3` had moved by a tested doc.
- **Fix rounds:** 1, in `uc-context`. Three branches had one nit pass each: `drift-sections`, `context-precision` and `new-arms`.
- **Builder `git merge b3` commits:** 8, each one the lead asked for. They were `eval-budget-2` 2, `context-cost` 1, `semantic-budget` 1, `uc-context` 2 and `new-arms` 2.

## Next stage

O5 runs to the 03:00Z stop on 2026-11-30. New builders may start until 01:00Z, and fix rounds until 02:00Z. 02:00Z to 03:00Z is the stage-end full run and the stage file.

1. Merge `eval-budget-4`, then trim, review and merge `haiku-harness`. Neither merges before 22:15Z. If the honest trim cannot reach 68 test lines, the lead cuts scope, such as rule 4's report fixture.
2. The scoring and report rows brief, when seq has reviewed the pre-registration.
3. The question pool, only if its runs can be committed before 02:00Z.
4. The clean stop: every branch merged or pushed, and the board's "What is left" line names the rest.
