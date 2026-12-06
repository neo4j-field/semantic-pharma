# Author brief: calibration round 1, revision run 1, ids KQ

Written 2026-12-05 by the B3 driver for step B3-1, the fold-in of seq's O7 key rulings. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

You wrote KQ01 to KQ30 under `docs/b3/author-briefs/kq-1.md`. A blind key checker keyed all 30, and every paired fact agrees. An independent reviewer then ruled on the open points. This run applies those rulings to your 30 questions. It writes no new question.

## Your task

Revise the files in `<YOUR_FOLDER>/author/` as listed below. Part 2 of your agent file and `kq-1.md` still apply, except where this brief replaces them. Change nothing that this brief does not name. Rerun the queries of every fact whose key, SQL or weight you change, and update its `key` from the new output.

## Rulings to apply

### R1. Main facts with no main partner

The rule for a fact's weight:

- **Main:** A fact that the question asks for in a clause of its own, with "which", "how many" or "what".
- **Supporting:** A pick that the question only uses as a step, with "take the one" or "among".

| Question | Change |
|---|---|
| KQ01 | `shortfall_units` becomes `main`. |
| KQ13 | `top_sharing_material` becomes `main`, keyed as the pack (see R1a). The step pack `pa_material` stays `supporting`. |
| KQ22 | `gaining_material` becomes `main`, keyed as the pack (see R1a). `low_paid_material` stays `supporting`. KQ22 also gets the R5 rewording. |
| KQ28 | `abandon_material` becomes `main`, keyed as the pack (see R1a). |
| KQ07 | `start_material` becomes `main`, keyed as the pack (see R1a). `best_material` is a "take the one" step, so it stays `supporting`. |
| KQ29 | No change. Keep your main nothing-is-declined fact. |
| KQ03 | No change. |

### R1a. Pack identity

- **The key form:** Key each pack fact by the pack's NDC, and set `also` to the pack's name exactly as `core.product` gives it.
- **Where this applies:** Every main fact that R1 changes, in KQ07, KQ13, KQ22 and KQ28. Also apply it to your other main pack facts in KQ01, KQ10, KQ16 and KQ19.
- **Where a material code stays:** Keep a material-code key only where the question asks for a finished good.
- **Why:** The scorer matches text exactly after case folding, and its lenient aliases cover no pack names. A digits-only NDC key is compared on digits, so a dashed NDC still matches.

### R2. `w_answerable`

Your tag, `false`, stands on KQ01, KQ02, KQ03, KQ04, KQ08, KQ09, KQ18, KQ22, KQ24 and KQ30. The W floor in Part 2 does not apply to this round, as `kq-1.md` says. Do not change these tags or rewrite these questions for them.

### R3. Tables of record

In each question below, add the lookup tables that a compliant answer must read to resolve a named entity, apply a needed filter or give a scored fact's key. The tables in question are:

- `core.product` for pack names, brands and the company flag;
- `ref.chnl` for channel names that a question filters on;
- `dbo.material` for `MATERIAL_TYP` in a bill-of-materials walk;
- `dbo.supplier` where a question names a supplier;
- `material_ndc_xref` where a question names a pack that maps to a DC material.

**The exact additions:** The driver wrote them to `<YOUR_FOLDER>/inbox/revision-1-tables.yaml`, by question and platform. It covers 14 questions: KQ01, KQ10, KQ11, KQ13, KQ14, KQ15, KQ16, KQ17, KQ18, KQ20, KQ24, KQ26, KQ27 and KQ29. Add exactly those tables to `route_key.tables_of_record`, and nothing else.

**Exception:** Do not add `supply_demo.dbo.plant` to KQ07, KQ22 or KQ28. There the plant is reached by its ID and its name is never asked. The inbox file already leaves it out.

If an addition does not fit your reading, do not add it. List it under `open_items` with one line saying why.

### R4. Dropped supporting facts

No change. The dropped supporting facts in KQ01, KQ16 and KQ19 stay dropped.

### R5. Rewording

| Question | Change |
|---|---|
| KQ08 | Ask for the prescriptions "in total". An answer that gives only per-pack figures must not fail a one-value main fact for a wording reason. |
| KQ22 | Write "all the packs made at that plant", so the switch pack is clearly included. |

No other question's text changes. Every other reading the checker raised is settled by the business spec, so keep those keys.

## Self-check

- Run `<CHECK_CMD> <YOUR_FOLDER>` and record the result in `summary.yaml`.
- Run section 9's checks 1, 2, 4, 5 and 6 on every question you changed.
- Under `open_items` in `summary.yaml`, list each change you made, by question id and fact name, with no question text, keys or SQL.

## Report

Your final answer lists every file you changed, each self-check result and any denied calls. It holds no question text, keys or SQL.
