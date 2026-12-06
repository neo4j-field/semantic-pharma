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

## Next: B3-2, W calibration

The user's go covers up to 2 rounds, about $12. seq does the miss check.
