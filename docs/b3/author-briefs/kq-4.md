# Author brief: calibration round 2, ids KQ31 to KQ60

Written 2026-12-06 by the B3 driver for step B3-2. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

W, the raw warehouse arm, ran once on each of your 30 round 1 questions. After the reviewer's miss check, W missed 8 of 30, so its miss rate is 0.267. The pass line is 0.40, or 12 of 30. So round 1 is a first miss, and the pre-registration calls for a harder brief and one more round of 30.

| Group | W misses |
|---|---|
| `raw-schema` | 4 of 10 |
| `Databricks` | 3 of 10 |
| `Graph` | 1 of 10, a weak group |

A layer can only show a gap where W misses. Round 2 questions join the dev set and are never scored.

## Your task

Write 30 new dev questions with their keys, `KQ31` to `KQ60`, in `<YOUR_FOLDER>/author/`. Do not change `KQ01` to `KQ30`.

These still apply, except where this brief replaces them:

- Part 2 of your agent file.
- `kq-1.md`: the three skill groups and their tags, 10 per group, `set: dev`, `author: Claude`, no traps, no Task B, the kind rules, the fairness rule, the "inside what B2's layers serve" rule, honest `w_answerable` and `difficulty` tags, and at most 2 policy questions in `raw-schema`.
- `kq-2.md` R1 and R1a: the main and supporting weight rule, and the pack identity rule.
- `kq-3.md`: take each `role` only from the four runnable roles, `FIELD_SALES`, `COMP_ANALYST`, `MARKET_ACCESS` and `SUPPLY_PLANNER`.

Use the ids `KQ31` to `KQ60` in random order. An id must not show the group, the skill or the difficulty.

## What W did in round 1

Read `<YOUR_FOLDER>/inbox/cal1-w-answers.yaml`. For each round 1 question it gives:

- the skill group;
- whether W missed after the miss check;
- the strict and policy-break flags;
- W's final answer;
- the SQL W ran.

It also gives the miss rate per group. Study where W found the right route and where it went wrong. It has no layer run. You never see a layer run, and you have no layer access.

Three misses were not knowledge gaps, so do not study them as such. KQ19 and KQ26 missed on the form of the answer, and KQ08 missed because W read a table its role may not read.

## The aim

Make each group harder for W. Make it harder only through knowledge that the raw warehouse does not show. Aim for at least 4 misses of 10 in each group.

- **Graph first:** W found the route on all 10 round 1 Graph questions, so the names and keys in the raw schema gave the routes away. Aim at routes that the table and column names do not reveal. Here are some ways:
  - a key that must be translated along the way;
  - a hop through a table that looks current but is not;
  - three or four hops;
  - an impact chain whose last step needs a business rule.
- **Databricks:** Aim at ratified metrics with filters or exclusions that no column name shows. Also aim at grains or units that differ between sources, and at periods that need care.
- **raw-schema:** Aim at definitions, rules and stale tables that the warehouse does not flag. W's round 1 misses show which kinds of knowledge it lacks. Do not repeat a round 1 need.
- **Fair:** Every question still has one correct reading for a careful reader of the business spec. Do not make a question hard through vague wording, trick phrasing or facts that the business spec and the data do not hold.
- **Distinct needs:** Section 5.4's dedupe applies across all 60 questions. No round 2 question may test the same need as a round 1 question.

## Fact prompt and key rules

The reviewer's miss check found these faults in round 1. Each rule below applies to every round 2 fact.

1. **One figure per prompt:** Tie each fact prompt to the exact measure, rank count or subject that the question names. A full answer often gives several totals, extra ranked items or figures for other subjects. The prompt must pick out only the one the key holds.
2. **The pack form in the prompt:** Every pack fact's prompt names the form its key uses.
3. **The pack form in the question:** When a question asks for a pack, its text asks for the pack "by its NDC or its product name". A main pack fact keyed by NDC fails an answer that names the pack only by its material code. Keep the key and `also` as R1a says, so the scorer takes either form.
4. **No range sets:** Do not write a set fact whose members an answer could give as a range, such as consecutive codes. The extractor needs every member word for word, so a written range fails. If the need is a run of codes, ask for a count, or for one named member.

## What you must not read

Read only the author view and your own folder, as section 3 says. Never read B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path. In B3's sealed folder, never read `review/` or the key checker's folder.

## Self-check

- Run section 9's checks on every new question, with check 3 read as the B3 mix above.
- Run the validator, `<CHECK_CMD> <YOUR_FOLDER>`. It checks `KQ01` to `KQ60`, with 10 per group in each round. Record the result in `summary.yaml`.
- In `summary.yaml`, give round 2's counts per group, per skill tag, per hop count, per difficulty and per `w_answerable`. Under `open_items`, list each new question by id and group, with one line on the knowledge W must lack to miss it. Write no question text, keys or SQL there.

## Report

Your final answer lists every file you wrote, each self-check result, the round 2 counts above and any denied calls. It holds no question text, keys or SQL.
