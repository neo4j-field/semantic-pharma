# Key-checker brief: the scored pool, ids PQ01 to PQ90

Written 2026-12-06 by the B3 driver for step B3-3, task 3.5. It is the task for three `key-checker` runs, runs 7, 8 and 9, one per skill group. The driver sends it as each run's prompt. This copy is the record. It holds no question text, keys or SQL.

## What these runs are for

The author wrote the 90 scored pool questions, `PQ01` to `PQ90`, 30 in each skill group. You key them blind, as in Task B in section 6 of your agent file. The lead then compares your keys with the author's. These questions are scored, so each key must be exact.

The driver wrote the four blind fields of all 90 questions into `<YOUR_FOLDER>/keycheck/inbox/`. The work is split into three runs, so that no run hits its time limit:

- **Run 7:** `keycheck/inbox/run-7.yaml` lists the 30 raw-schema ids.
- **Run 8:** The driver writes `keycheck/inbox/run-8.yaml` after run 7 ends. It lists the 30 Databricks ids.
- **Run 9:** The driver writes `keycheck/inbox/run-9.yaml` after run 8 ends. It lists the 30 Graph ids.

## Your task

- **Which ids:** Key every id in the highest-numbered run list, and only those. Read each question fresh from its inbox entry. Open no inbox entry outside that list.
- **What to write:** For each id, write everything section 6 lists:
  - your main and hop queries, with their outputs as the key
  - your answer schema
  - your route key
  - your `w_answerable` tag, with its reason
  - one `reading:` line
  Record other readings under `ambiguities`.
- **Run number:** Write each key file with the run number of its list, 7, 8 or 9.
- **Other files:** Change no key or SQL file for `KQ01` to `KQ60`, or for any id outside this run's list. Do not change any inbox file.
- **Order:** Key the ids in the order the list gives. Write each key file as soon as it is done, and run the validator after every 5 keys. If a run ends early, the finished keys then stand.
- **One query per call:** Run each DuckDB check as its own command, in the exact shape your agent file gives. A loop or a chain of commands is denied.

## Fact rules

These rules came from the round 1 and round 2 miss checks. Apply them to every fact you write.

1. **One figure per prompt:** Tie each fact prompt to the exact measure, rank count or subject that the question names. A full answer often gives several totals, extra ranked items or figures for other subjects. The prompt must pick out only the one the key holds.
2. **The pack form in the prompt:** Every pack fact's prompt names the form its key uses.
3. **No range sets:** Do not write a set fact whose members an answer could give as a range, such as consecutive codes. If the need is a run of codes, key it as a count, or as one named member, and note the other reading under `ambiguities`.
4. **Stated windows:** When a question states a date window, key it on that window exactly. When a question about days of supply states no window, key it on the 28 days ending on the last week-ending Friday in the data, as the business spec's note on week-ending Fridays says, and note the reading under `ambiguities`.

## What you must not read

Read only `<SPARSE_WORKTREE>` and `<YOUR_FOLDER>`. Never read the author's folder, `review/`, `run/`, `superseded-cal2/`, B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path.

## Self-check

- **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run and its number. Then log every file you open.
- **Validator:** Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK, and record the result in `summary.yaml`.
- **Summary:** In `summary.yaml`, list this run's ids with one line each on any ambiguity you recorded. Write no question text, keys or SQL there.
- **Read paths:** Check that every path in `reads.log` starts with `<SPARSE_WORKTREE>` or `<YOUR_FOLDER>`.

## Report

Your final answer lists every file you wrote or changed, each self-check result, the validator result, the ids with a recorded ambiguity and any denied calls. It holds no question text, keys or SQL.
