# Key-checker brief: calibration round 2, ids KQ31 to KQ60

Written 2026-12-06 by the B3 driver for step B3-2, task 2.2. It is the task for two `key-checker` runs, run 4 and run 5. The driver sends it as each run's prompt. This copy is the record. It holds no question text, keys or SQL.

## What these runs are for

The author wrote 30 new dev questions, `KQ31` to `KQ60`. You key them blind, as in Task B in section 6 of your agent file. The lead then compares your keys with the author's.

The driver wrote the four blind fields of all 30 questions into `<YOUR_FOLDER>/keycheck/inbox/`. The work is split into two runs, so that neither hits its time limit:

- **Run 4:** `keycheck/inbox/run-4.yaml` lists `KQ31` to `KQ45`.
- **Run 5:** The driver writes `keycheck/inbox/run-5.yaml` after run 4 ends. It lists `KQ46` to `KQ60`.

## Your task

- **Which ids:** Key every id in the highest-numbered run list, and only those. Read each question fresh from its inbox entry.
- **What to write:** For each id, write everything section 6 lists: your main and hop queries with their outputs as the key, your answer schema, your route key, your `w_answerable` tag with its reason, and one `reading:` line. Record other readings under `ambiguities`.
- **Run number:** Write each key file with the run number of its list, 4 or 5.
- **Other files:** Change no key or SQL file for `KQ01` to `KQ30`. Do not change any inbox file.
- **Order:** Key the ids in the order the list gives. Write each key file as soon as it is done, and run the validator after every 5 keys. If a run ends early, the finished keys then stand.

## Fact rules

These rules came from round 1's miss check. Apply them to every fact you write.

1. **One figure per prompt:** Tie each fact prompt to the exact measure, rank count or subject that the question names. A full answer often gives several totals, extra ranked items or figures for other subjects. The prompt must pick out only the one the key holds.
2. **The pack form in the prompt:** Every pack fact's prompt names the form its key uses.
3. **No range sets:** Do not write a set fact whose members an answer could give as a range, such as consecutive codes. If the need is a run of codes, key it as a count, or as one named member, and note the other reading under `ambiguities`.

## What you must not read

Read only `<SPARSE_WORKTREE>` and `<YOUR_FOLDER>`. Never read the author's folder, `review/`, `run/`, B2's sealed folder, B2's question files or answer keys, `semantic-pharma-b3-scratch/` or anything under a `b2-records/` path.

## Self-check

- **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run and its number. Then log every file you open.
- **Validator:** Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK, and record the result in `summary.yaml`.
- **Summary:** In `summary.yaml`, list this run's ids with one line each on any ambiguity you recorded. Write no question text, keys or SQL there.
- **Read paths:** Check that every path in `reads.log` starts with `<SPARSE_WORKTREE>` or `<YOUR_FOLDER>`.

## Report

Your final answer lists every file you wrote or changed, each self-check result, the validator result, the ids with a recorded ambiguity and any denied calls. It holds no question text, keys or SQL.
