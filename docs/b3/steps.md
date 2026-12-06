# B3 steps

One driver session runs the rest of B3 from the runbook in `semantic-benchmark-results/agent-workflow.md` section 5.3. This file is the one log: one entry per step, with no question text, keys or SQL. It replaces the board, the stage files and the lead's progress line from 2026-12-05 on.

## Resume, 2026-12-05

- **Authority:** The user resumed B3 in the driver's session ("then start on b3 implementation"). In a dialog on 2026-12-05, the user chose to finish B3 on `b3` with no branch protection, sent the driver's sealed table script to seq, and gave the go for up to 2 W calibration rounds, about $12.
- **Checks:** All 334 sealed files matched `o7-hold-sealed-sha256.txt`. `b3` equaled `origin/b3` at `5c9f8382`. seq's O7 rulings file matched sha256 `1966b3fe...`.
- **Driver calls,** taking over toq's two open points:
  - **Short pack names:** These stay a miss-check call, counted as a format miss. The pre-registered scorer is unchanged.
  - **Days-of-supply window:** The window is the 28 days ending on the last week-ending Friday, per spec L100. It goes into the O8 author brief, and seq checks it in the pool review.

## B3-1: fold in seq's O7 rulings. Done 2026-12-06.

- **Author revision run:**
  - **Run:** It used the brief `docs/b3/author-briefs/kq-2.md` and took 02:49Z to 02:54Z, at $2.04.
  - **Changes:** It applied R1, R1a, R3 and R5, and changed 19 question files. It added a supporting hop fact each to KQ07, KQ13, KQ22 and KQ28, so that hop facts stay supporting.
  - **Tables:** No R3 table was disputed.
- **R3 table list:**
  - **How it was made:** Before plq and seq set the rule, the driver wrote the table list to the author's sealed inbox with a script over both sealed folders. The script printed only table names.
  - **seq's ruling:** seq ruled option (b) and checked the list itself. The ruling is `seq-b3-1-sealed-script-ruling.md` in scratch, sha256 `c3d584cf3348d94d9f03d3d7df3aa09eb78f8f7a770b0618e2aaa9b835153151`.
  - **Report:** The B3 report must disclose this.
  - **Rule from now on:** The driver reads no sealed content, and seq checks any inbox the driver writes before a sealed agent reads it.
- **Validator fix:**
  - **Problem:** R1a's `also` field failed the validator, because its fact model lacked the field the scorer already has.
  - **Fix:** Fixed test-first in `4229ab2c`, and the author view was rebuilt. Both folders now validate OK.
- **Tables of record:** A verdict-only check printed PASS 30 of 30, with author and checker equal apart from R3's plant rule.
- **Checker rekey of KQ08 and KQ22:**
  - **Inbox:** It was written by script, and seq checked it before the run.
  - **Run:** It used the brief `docs/b3/author-briefs/kq-rekey-1.md` and took 02:56Z to 02:58Z, at $1.05. The validator prints OK.
  - **Keys:** Both keys are unchanged. The KQ22 split reading is closed.
- **Key compare:**
  - **Result:** seq's compare passed on all 9 changed questions, KQ01, KQ07, KQ08, KQ10, KQ13, KQ16, KQ19, KQ22 and KQ28. It is `seq-b3-1-key-compare.md` in scratch, sha256 `62b8711e59b9d71dd57da7ed1c201e826d01025283147d756b90a91b11081f49`.
  - **Dropped as unpaired:** The new finished-good hop facts in KQ07, KQ22 and KQ28, plus KQ01 `compared_codes`, KQ16 `matched_codes` and KQ19 `peer_material`. KQ13's finished-good fact has a partner and stays.
- **New sealed hash list:** `b3-1-sealed-sha256.txt` in scratch lists 343 files, the hold's 334 plus 9 new. 27 files changed. Its sha256 is `9987c3ffeac638d9e13ce04b0a66fe20b2b11e8ec4628eab2fb4637e8153e7cb`.
- **Cost:** $3.09.

## B3-2: W calibration

The user's go covers up to 2 rounds, about $12. seq does the miss check.

### Role fix. Done 2026-12-06.

- **Problem:** 5 of KQ01 to KQ30 had the role `COMMERCIAL_ANALYST`. That role has no service principal, so `question_set.py` refused the set. The B3 report must disclose the role counts.
- **User's choice:** In a dialog on 2026-12-06, the user chose to re-role the 5. The author moves them to the 4 runnable roles, the checker rechecks, and seq checks both.
- **Author runs:**
  - **Briefs:** `docs/b3/author-briefs/kq-3.md` and `kq-3-resume.md`.
  - **Hook breakage:** The first run stopped after 3 edits. The driver edited the guard hook during the run, and the new code did not parse on the hook's Python 3.9. The first resume run could not make any call. The second resume run finished the task. From now on, the driver never edits the hook during a sealed run, and checks it on `/usr/bin/python3` first.
  - **Result:** KQ05 is now `MARKET_ACCESS`, KQ23 is `SUPPLY_PLANNER`, and KQ06, KQ12 and KQ30 are `FIELD_SALES`. Purposes and keys are kept, and the self-checks and validator pass.
  - **Cost:** $1.74 over 3 runs.
- **Checker recheck:**
  - **Inbox:** It was written by script as run 3, and seq checked it before the run.
  - **Run:** It used the brief `docs/b3/author-briefs/kq-rekey-2.md` and took 03:16Z to 03:18Z, at $0.77. All 5 keys are unchanged, and the validator prints OK.
  - **Process note:** The guard refused a listing of the checker's own folder. The checker then ran the same listing with the paths typed out, and its `open_items` entry says "not retried", which is not exact. seq ruled that validity is not affected.
- **seq's review:** It passed. The file is `seq-b3-2-rerole-review.md` in scratch, sha256 `1a2c34b571539ab624cac5ce9052ccd3911ff755bd0538ac9b67257510a92945`. No question reads `ic_goal` or `pathpt_lvl`, so no key or policy behavior changes with the role.
- **New sealed hash list:** `b3-2-sealed-sha256.txt` in scratch lists 346 files. Its sha256 is `f473b0f98d9bcba27b44b69bb7232e70e593b120a13abf78fd4135f2fe315772`.
- **Cost:** $2.51.

### Live gate and extractor. Done 2026-12-06.

- **Live gate:** The user chose "Change the guard" in the same dialog. In `9def9116`, the guard lets the lead, and no subagent, run `ready.py` and `bench.py` over the plans `b3-cal1` and `b3-cal2` and their results folders. An independent review found bypasses, such as option abbreviations, `..` paths and env assignments. They were fixed before the commit, and the user approved the `approval.md` update.
- **Extractor:** The user chose Sonnet 5.5, with `--config-dir eval/config/sonnet`, for calibration and by default the scored batch.

### Next: calibration round 1

It waits for `b3-live.env`, which the user writes.
