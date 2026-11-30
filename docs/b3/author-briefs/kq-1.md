# Author brief: calibration round 1, ids KQ

The lead wrote this brief at 2026-11-30T16:54Z for O7. It is the task for one `question-author` run. The lead sends it as the run's prompt, because the author cannot read the lead's tree. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

B3 tests whether B2's layers beat the raw warehouse. A layer can only show a gap where the raw warehouse arm, W, misses. Calibration measures how often W misses on new questions before the 90-question pool is written. W runs once on each of these 30 questions later, as a separate live step. These questions join the dev set and are never scored.

## Your task

Write 30 dev questions with their keys, in `<YOUR_FOLDER>/author/`. Part 2 of your agent file applies, except where this brief replaces it.

## What this brief replaces in Part 2

- **Ids:** Use `KQ01` to `KQ30`, in random order. An id must not show the group, the skill or the difficulty.
- **Counts:** Section 5.1's counts table, platform split, dev skills, W floor, difficulty mix and policy kinds do not apply. So do section 5.2's hop spread minimums. In their place:
  - Write 10 questions in each of the three skill groups below, 30 in all.
  - Every question has `set: dev` and `author: Claude`.
- **Skill group:** Every question has the field `skill_group`, set to `raw-schema`, `Graph` or `Databricks`.
- **No traps:** The data is fixed and no generator change follows. Section 5.3 does not apply. Every key is final on today's data, so every question has `key_status: final` and `current_output: {}`. Write `trap-notes.yaml` as an empty mapping, `{}`, and give each question `trap_notes: []`.
- **No Task B:** This run keys nothing for another author. Write nothing in `keycheck/`.
- **Distinct needs:** Section 5.4's dedupe applies within your own 30. There is no other author's set this round.

## The three skill groups

| Group | What it targets | Fitting skill tags |
|---|---|---|
| `raw-schema` | Knowledge the warehouse cannot show: a deprecated or sandbox table that looks current, a ratified definition that differs from the naive formula, a business rule or a filter rule | S3, S4, S5, S6, C3, C6 |
| `Graph` | Multi-step routes and lineage across the platforms: three or four hops, key translation along the way, and impact questions that follow a chain of links | C1, C2, C5 |
| `Databricks` | Complex governed metrics and time grains: a ratified metric with its exact filters, a grain or unit that differs between sources, or a period that needs care | S2, S3, C4 |

- **Skill tags:** Each question still has one skill tag, C1 to C6 or S1 to S7, with the meanings in section 5.1's "What it tests" column. The tag must fit the group. Spread each group over at least two tags.
- **Kind rules:** These still hold, and the validator checks them. A C skill is cross-source, with both platforms and 1 to 4 hops. An S skill is single-source, with one platform and 0 hops. An S7 question is Databricks only and lists no tables of record.

## The aim

- **Hard on the raw schema:** Aim each question at what a careful agent would likely get wrong with only the raw warehouse: the table and column names, the table comments and the data. That means a definition, a rule or a stale table the warehouse does not flag, or a route with several translated keys. A question W gets right shows no layer gap.
- **Fair:** Each question still has one correct reading for a careful reader of the business spec. Do not make a question hard through vague wording. Section 5.4's wording rules all hold.
- **Inside what B2's layers serve:** The answer must rest on facts the business spec states or the data holds. Do not write a question whose answer needs the business spec's "Platforms and names" section or its "Teams, roles and purposes" section, or any standards. Do not write a question that reads the account, call activity, call plan or territory tables. You still take each question's `role` and `purpose` from the business spec, as section 5.2 says.
- **Tags:** Set `w_answerable` and `difficulty` honestly, with the usual note. There is no target mix for either.
- **Policy questions:** A policy question may fit `raw-schema`. Use at most 2 of them in that group, so most questions test knowledge, not refusals.

## What you must not read

Read only the author view and your own folder, as section 3 says. Never read B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path.

## Self-check

Run section 9's checks, with check 3 read as the B3 mix above. The validator, `<CHECK_CMD> <YOUR_FOLDER>`, checks the ids, the `skill_group` field, 10 per group, `set: dev` and `key_status: final`. Record each result in `summary.yaml`. The summary gives the counts per group, per skill tag, per hop count, per difficulty and per `w_answerable`.

## Report

Your final answer lists every file you wrote, each self-check result, the counts above and any denied calls. It holds no question text, keys or SQL.
