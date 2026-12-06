# Author brief: replace the round 2 questions that read open-gap tables

Written 2026-12-06 by the B3 driver for step B3-2, after seq's task 2.4 key compare. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

The round 2 brief, `kq-4.md` at `929d8872`, and the round 1 brief, `kq-1.md`, are appended verbatim to the end of this prompt. Their "Your task" sections are done. Use them for the kind rules, the group aims, the fact rules and the summary contents. Where this brief and an appended brief differ, this brief wins. Where `kq-4.md` and `kq-1.md` differ, `kq-4.md` wins, because `kq-1.md` is round 1's brief.

## What happened

`kq-1.md` bars questions that read four tables, and `kq-4.md` names that rule without stating it. 13 round 2 questions read those tables:

- **Graph:** `KQ38`, `KQ46`, `KQ48`, `KQ50`, `KQ51`, `KQ54` and `KQ59`.
- **raw-schema:** `KQ32`, `KQ34`, `KQ43` and `KQ60`.
- **Databricks:** `KQ47` and `KQ58`.

The driver moved those 13 question files and their SQL files out of your folder. You write a new question under each of those ids.

## The open-gap bar

No layer in this benchmark describes these four warehouse tables:

- `core.account`
- `core.call_act`
- `core.call_plan`
- `core.territory`

So the following rules apply to every question you write:

- **No table reads:** No question, query, hop query or fact may read any of the four tables.
- **No topics that need them:** Business rule BR-CUST-01 needs `core.account`. So no question may ask about customer rollups through the account table, distribution center areas by account state or rep calls.
- **No names in SQL:** No new SQL file may name `account`, `call_act`, `call_plan` or `territory` as a table, bare or schema-qualified. An id column on another table, such as `territory_id`, is fine, because that table's own metadata describes it.
- **No qualified names in text:** No field of a new question file may hold `core.<name>` or `pharma_demo.core.<name>` for any of the four names.

## Your task

Replace the 13 questions listed above. Do not change `KQ01` to `KQ30`, and do not change the 17 other round 2 questions.

1. **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run. Then log every file you open, as your agent file says.
2. **New questions:** Write one new question, with its keys and SQL, under each of the 13 ids.
   - Each new question keeps the skill group of the id it replaces, so round 2 still holds 10 questions per group.
   - The kind rules, the aims for its group, the fair rule and the fact rules of `kq-4.md` all apply.
   - The bar above applies to each new question in full.
   - **Distinct needs:** Section 5.4's dedupe applies across all 60 questions. A new question may not test the same need as any other question, kept or new.
3. **Fact rule 3:** Ask for a pack by its national drug code or its product name. Spell the term out in full. The validator reads the abbreviation as a column name, so it fails on it.
4. **Self-checks:** Run section 9's checks on each new question, with check 3 read as the B3 mix in `kq-4.md`. Also search each new SQL file with the Grep tool for the four names as whole words, case ignored, and each new question file for their `core.` forms. Rename any whole-word match in SQL, a column alias included, so the file has none. Fix any `core.` form in a question file. Fix a failure with the smallest change that passes.
5. **Validator:** Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK on `KQ01` to `KQ60`.
6. **Summary:** Write `summary.yaml` as soon as the validator prints OK, then update it as you go. Give round 2's counts again: per group, per skill tag, per hop count, per difficulty and per `w_answerable`. Under `open_items`, list each new question by id and group, with one line on the knowledge W must lack to miss it. Add the validator result, the result of the Grep check and each file this run wrote, by id. Write no question text, keys or SQL there.

## What you must not read

Read only the author view and your own folder. Never read B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path. In B3's sealed folder, never read `review/`, `superseded-cal2/` or the key checker's folder.

## Report

Your final answer must hold no question text, keys or SQL. It lists:
- every file you wrote or changed
- each self-check result and the Grep check result
- the validator result
- the round 2 counts
- any denied calls
