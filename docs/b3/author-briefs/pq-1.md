# Author brief: the scored pool, one skill group per run

Written 2026-12-06 by the B3 driver for step B3-3, task 3.3. Its last two sections were filled after round 2's miss check, task 2.8. seq checks the brief and the inbox before the first pool run.

It is the task for three `question-author` runs, one per skill group. The driver sends it as each run's prompt, because the author cannot read the driver's tree. In each prompt the driver fills `<GROUP>` and `<IDS>`. This copy is the record. It holds no question text, keys or SQL.

The round 2 brief, `kq-4.md` at `929d8872`, and the round 1 briefs, `kq-1.md`, `kq-2.md` and `kq-3.md`, are appended verbatim to the end of this prompt. Their "Your task" sections are done. Use them for the kind rules, the group table, the fair rule and the pack identity rule. Where this brief and an appended brief differ, this brief wins. Where `kq-4.md` and an older brief differ, `kq-4.md` wins.

## What this run is for

B3 tests whether B2's layers beat the raw warehouse, W, on a scored pool of 90 questions, `PQ01` to `PQ90`. A layer can only show a gap where W misses. These questions are scored, so each one must be fair, keyed and final.

Calibration round 1 and round 2 measured how often W misses. Those 60 questions, `KQ01` to `KQ60`, are the dev set and are never scored.

## What W did

W must miss at least 4 of 10 questions per round for the layers to have room to show a gap. It missed fewer in both rounds.

| Group | Round 1 | Round 2 |
|---|---|---|
| raw-schema | 4 of 10 | 1 of 10 |
| Databricks | 3 of 10 | 3 of 10 |
| Graph | 1 of 10 | 2 of 10 |
| All | 8 of 30 | 6 of 30 |

- **Weak groups:** Graph was weak in both rounds. raw-schema fell from 4 to 1 under the round 2 brief.
- **What W lacked:** In round 2, W missed where a ratified metric definition settled a reading that the raw columns leave open, where a governance policy barred a table, and where the answer needed a business fact that the warehouse does not hold.
- **What W found:** W found most routes from table and column names, and it computed plain sums and counts correctly.
- **Inbox files:** Read `<YOUR_FOLDER>/inbox/cal1-w-answers.yaml` and `<YOUR_FOLDER>/inbox/cal2-w-answers.yaml` before you write. Each lists, for every dev question in your group, whether W missed it, W's final answer and W's SQL. Learn from both the misses and the questions W answered: do not write a pool question on a need that W already answered correctly.

## Your task

Write 30 scored questions with their keys, all in the skill group `<GROUP>`, in `<YOUR_FOLDER>/author/`. Use exactly these ids: `<IDS>`. The driver drew them at random, so an id must not show the group, the skill or the difficulty. Do not change `KQ01` to `KQ60` or any pool question already in the folder.

1. **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run. Then log every file you open, as your agent file says.
2. **Fields:** Every question has `set: eval`, `author: Claude`, `skill_group: <GROUP>`, `key_status: final`, `current_output: {}` and `trap_notes: []`. There are no traps and no Task B, as in `kq-1.md`.
3. **Kinds and tags:** The kind rules and the group's skill tags in `kq-1.md` apply. Spread the 30 over at least two tags.
4. **Roles:** Take each `role` only from the four runnable roles, `FIELD_SALES`, `COMP_ANALYST`, `MARKET_ACCESS` and `SUPPLY_PLANNER`.
5. **Save as you go:** Write each question's file, keys and SQL as soon as it is done, and keep `summary.yaml` current. If the run stops early, the next run starts from what is on disk.

## Hop mix

Round 1 is the reference for hops. Round 2 has no 3- or 4-hop questions, because its author ran out of budget.

- **Graph:** At least 12 of the 30 have 3 or 4 hops, about 9 at 3 and 3 at 4. This is round 1's share of 4 in 10.
- **raw-schema and Databricks:** The hop counts follow the kind rules. There is no 3- or 4-hop target.

## The aim

Aim for at least 4 misses of 10 in each group. W missed 2 or fewer of 10 in Graph and raw-schema in round 2, so those two groups aim harder than `kq-4.md` asks.

- **Graph, harder:** Aim at routes that the table and column names do not reveal, as `kq-4.md` lists. Put the 3- and 4-hop questions from the hop mix on those routes. A deep hop count alone does not make W miss: W follows names well, so a deep route must also need a key translation, a stale-looking table or a business rule along the way.
- **raw-schema, harder:** Aim at the kinds of knowledge W lacked in round 2: a ratified definition that settles a reading the raw columns leave open, a governance policy that bars a table, and a business fact the warehouse does not hold. Do not write a plain filter, count or sum over well-named columns. W answered those in both rounds.
- **Policy cap:** raw-schema: at most 6 of 30 policy questions. This is the same share as `kq-1.md`'s 2 of 10, so most questions test knowledge, not refusals.
- **Databricks:** Keep `kq-4.md`'s aims. Ratified metrics with filters or exclusions that no column name shows held W to 3 of 10 in both rounds. Aim for more such needs, each one distinct.

These hold for every group:

- **Hard only through knowledge:** Make a question hard only through knowledge that the raw warehouse does not show. The group aims in `kq-4.md` list the kinds.
- **Fair:** Every question has one correct reading for a careful reader of the business spec. Do not make a question hard through vague wording, trick phrasing or facts that the business spec and the data do not hold.
- **Distinct needs:** Section 5.4's dedupe applies across `KQ01` to `KQ60` and every pool question in the folder. No pool question may test the same need as another question.
- **Fresh wording:** Write each question in your own new words. Do not start from the text of a dev question. A script later compares each pool question's wording with the dev set, with B2's questions and with the rest of the pool, and a near copy is replaced.

## The open-gap bar

No layer in this benchmark describes these four warehouse tables:

- `core.account`
- `core.call_act`
- `core.call_plan`
- `core.territory`

So these rules apply to every question you write:

- **No table reads:** No question, query, hop query or fact may read any of the four tables.
- **No topics that need them:** Business rule BR-CUST-01 needs `core.account`. So no question may ask about customer rollups through the account table, distribution center areas by account state or rep calls.
- **No names in SQL:** No SQL file may name `account`, `call_act`, `call_plan` or `territory` as a table, bare or schema-qualified. An id column on another table, such as `territory_id`, is fine, because that table's own metadata describes it.
- **No qualified names in text:** No field of a question file may hold `core.<name>` or `pharma_demo.core.<name>` for any of the four names.
- **Out of scope:** The business spec's "Platforms and names" and "Teams, roles and purposes" sections and the standards stay out of scope, as `kq-1.md` says.

## Days of supply

A question about days of supply uses the 28 days ending on the last week-ending Friday in the data, as the business spec's note on week-ending Fridays says. State that window in the question, so a careful reader computes the same figure.

## Windows that can flip the answer

For a question that asks which of two or more items is larger, test the winner under each other plausible date window, such as calendar dates against week-ending weeks, and record each test as a misreading entry with its output. If the winner flips, state the window in the question, or replace the question.

## Fact prompt and key rules

Each rule applies to every fact.

1. **One figure per prompt:** Tie each fact prompt to the exact measure, rank count or subject that the question names. A full answer often gives several totals, extra ranked items or figures for other subjects. The prompt must pick out only the one the key holds.
2. **The pack form in the prompt:** Every pack fact's prompt names the form its key uses.
3. **The pack form in the question:** When a question asks for a pack, its text asks for the pack "by its national drug code or its product name". Spell the term out in full, because the validator reads the abbreviation as a column name. A main pack fact keyed by national drug code fails an answer that names the pack only by its material code. Keep the key and `also` as `kq-2.md` R1a says, so the scorer takes either form.
4. **No range sets:** Do not write a set fact whose members an answer could give as a range, such as consecutive codes. The extractor needs every member word for word, so a written range fails. If the need is a run of codes, ask for a count, or for one named member.
5. **Name the code in a set fact:** When a set fact is keyed by national drug code, the question asks for the packs' "national drug codes" by that name. Never ask for "product codes" or plain "codes". In round 2, that wording led an answer to give material codes, and the extractor took those in place of the keyed national drug codes.

## Self-checks

- Run section 9's checks on each new question, with check 3 read as this brief's group and hop mix.
- Search each new SQL file with the Grep tool for the four open-gap names as whole words, case ignored, and each new question file for their `core.` forms. Rename any whole-word match in SQL, a column alias included. Fix any `core.` form in a question file.
- Run any DuckDB check your agent file names on each new SQL file.
- Fix a failure with the smallest change that passes.

## Validator

Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK. It checks `KQ01` to `KQ60` and the pool questions in the folder. Each skill group that holds pool questions must hold 30.

## Summary

Write `summary.yaml` as soon as the validator prints OK, then update it as you go. Under a `pool_<GROUP>` section, give this run's counts per skill tag, per hop count, per difficulty and per `w_answerable`. Under `open_items`, list each new question by id, with one line on the knowledge W must lack to miss it. Add the validator result, the Grep check result and each file this run wrote, by id. Write no question text, keys or SQL there.

## What you must not read

Read only the author view and your own folder. Never read B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path. In B3's sealed folder, read only your own folder.

## Report

Your final answer holds no question text, keys or SQL. It lists:
- every file you wrote or changed
- each self-check result and the Grep check result
- the validator result
- this run's counts
- any denied calls
