# Author brief: finish calibration round 2, ids KQ31 to KQ60

Written 2026-12-06 by the B3 driver for step B3-2. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

The round 2 brief, `kq-4.md` at `929d8872`, is appended verbatim to the end of this prompt for reference. Its "Your task" section is done. Use it for check 3's group mix, the four fact rules, the aims and the summary contents.

## What happened

The last author run wrote `KQ31` to `KQ60` from the brief `kq-4.md`, then hit its 60-minute limit before it finished. These things are missing:

- **Validator:** The validator fails on 4 files with one message, "question: a table or column name": `KQ36`, `KQ38`, `KQ42` and `KQ57`.
- **Self-checks:** No section 9 self-check results were recorded for the new questions.
- **Summary:** `summary.yaml` was not updated for round 2.
- **Read log:** `reads.log` was not updated. The driver checked that run's file reads from its transcript.

## Your task

Finish round 2. Do not write new questions. Do not change `KQ01` to `KQ30`.

1. **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run, then log every file you open, as your agent file says.
2. **The 4 flagged questions:** Reword the `question` field of `KQ36`, `KQ38`, `KQ42` and `KQ57` so it names no table or column. Keep each question's need, its facts and its keys. If a rewording changes what a careful reader would answer, the key no longer fits, so find another wording. If a question cannot be reworded without changing its key, leave it as it is and list it by id under `open_items` with one line on why.
3. **Self-checks:** Run section 9's checks on each of `KQ31` to `KQ60`, with check 3 read as the B3 mix in `kq-4.md`. Fix a failure with the smallest change that passes. A fix that changes a key, a fact or a fact prompt goes under `open_items` by id, with the check that failed.
4. **Validator:** Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK.
5. **Summary:** Write `summary.yaml` as soon as the validator prints OK, then update it as you go. Give what `kq-4.md` asks for: round 2's counts per group, per skill tag, per hop count, per difficulty and per `w_answerable`, and under `open_items` each new question by id and group with one line on the knowledge W must lack to miss it. Add the validator result and each file this run changed, by id. Write no question text, keys or SQL there.

All rules of `kq-4.md` still apply, including the four fact rules and the aims. They apply to any wording you change.

## What you must not read

Read only the author view and your own folder. Never read B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path. In B3's sealed folder, never read `review/` or the key checker's folder.

## Report

Your final answer lists every file you changed, each self-check result, the validator result, the round 2 counts and any denied calls. It holds no question text, keys or SQL.
