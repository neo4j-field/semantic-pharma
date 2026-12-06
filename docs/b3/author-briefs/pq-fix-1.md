# Author brief: pool fixes before the freeze, ids PQ01 to PQ90

Written 2026-12-06 by the B3 driver for step B3-3, task 3.6. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

The pool brief, `pq-1.md`, is appended verbatim to the end of this prompt for reference. Its "Your task" section is done. Use it for the days-of-supply rule, the open-gap bar, the fact rules and the self-checks. It names older briefs as appended. They are not appended this time, and this run needs no rule from them.

## What happened

You wrote all 90 pool questions in three groups of 30. A blind key checker then keyed all 90, and every main key matched yours. The review found a few items to settle before the pool is frozen. After the freeze, no key changes.

## Your task

Change only what the steps below name. Do not write a new question. Do not change any key value, fact, fact prompt or SQL file, except where a step says so.

1. **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run. Then log every file you open, as your agent file says.
2. **Days-of-supply window, `PQ01` and `PQ35`:** Neither question states its days-of-supply window. Reword the `question` field of each so it states the window, as the appended brief's "Days of supply" section says. Keep the reading, the key and the tolerance. If a careful reader of the new wording would compute a different figure, find another wording.
3. **The rep in `PQ70`:** An answer may name the rep by id or by name. Add the form that the key does not use to the `also` list of that fact, so the scorer takes either form. Do not change the key.
4. **`w_answerable` reread, raw-schema:** The tags of `PQ10`, `PQ12`, `PQ19`, `PQ21`, `PQ26`, `PQ27`, `PQ28` and `PQ30` were set before you had read the inbox W-answer files in full. Read `<YOUR_FOLDER>/inbox/cal1-w-answers.yaml` and `<YOUR_FOLDER>/inbox/cal2-w-answers.yaml` in full. Then check each of the 8 tags and its reason. Change a tag or reason only if it is wrong.
5. **`PQ52` and `PQ68`:** You tagged both as ones W can answer. For each, name by id the nearest dev question in the inbox files and say whether W answered that dev question correctly. Do not change either question. Record both lines under this run's `open_items`.
6. **Summary, Graph section:** The `pool_Graph` section's `status` and `counts` still describe run 2, at 12 of 30, and its `open_items` lists 17 of the 30 ids. Update `status`. Rewrite `counts` for all 30 Graph questions, per skill tag, per hop count, per difficulty, per `w_answerable` and per role. Add an `open_items` line for each of the 13 missing ids, with one line on the knowledge W must lack to miss it.
7. **Summary, YAML form:** `summary.yaml` does not load as YAML. Near the top, the round 1 `files_written` block mixes list items and a mapping key at the same level. Fix the form so the whole file loads, and keep every value.
8. **Self-checks:** Run section 9's checks on `PQ01`, `PQ35` and `PQ70`. Search the two reworded question files for the `core.` forms of the four open-gap names. Fix a failure with the smallest change that passes. If a fix would change a key, a fact or a fact prompt, do not make it. List it under `open_items` by id, with the check that failed.
9. **Validator:** Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK. It must pass on all 150 questions.
10. **Summary, this run:** Add a `pool_fix_1` section to `summary.yaml`. Give each file this run changed by id, each step's result, the validator result and `open_items`. Write no question text, keys or SQL there.

## What you must not read

Read only the author view and your own folder. Never read B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path. In B3's sealed folder, read only your own folder.

## Report

Your final answer lists every file you changed, each step's result, the validator result and any denied calls. It holds no question text, keys or SQL.
