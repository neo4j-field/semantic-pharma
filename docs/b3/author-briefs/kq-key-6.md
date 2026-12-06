# Key-checker brief: calibration round 2 replacements, run 6

Written 2026-12-06 by the B3 driver for step B3-2, after seq's task 2.4 key compare. It is the task for one `key-checker` run, run 6. The driver sends it as the run's prompt. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

The author replaced 13 round 2 questions under their old ids. The driver moved the old inbox entries, key files and SQL files for those ids out of your folder. It then wrote the four blind fields of each new question into `<YOUR_FOLDER>/keycheck/inbox/`, and wrote `keycheck/inbox/run-6.yaml`, which lists the ids. You key them blind, as in Task B in section 6 of your agent file. The lead then compares your keys with the author's.

## Your task

- **Which ids:** Key every id in `run-6.yaml`, and only those. Read each question fresh from its inbox entry.
- **What to write:** For each id, write everything section 6 lists:
  - your main and hop queries, with their outputs as the key
  - your answer schema
  - your route key
  - your `w_answerable` tag, with its reason
  - one `reading:` line
  Record other readings under `ambiguities`.
- **Run number:** Write each key file with run number 6.
- **Other files:** Change no key or SQL file for any id that `run-6.yaml` does not list. Do not change any inbox file.
- **Order:** Key the ids in the order the list gives. Write each key file as soon as it is done, and run the validator after every 5 keys. If the run ends early, the finished keys then stand.

## Fact rules

These rules came from round 1's miss check. Apply them to every fact you write.

1. **One figure per prompt:** Tie each fact prompt to the exact measure, rank count or subject that the question names. A full answer often gives several totals, extra ranked items or figures for other subjects. The prompt must pick out only the one the key holds.
2. **The pack form in the prompt:** Every pack fact's prompt names the form its key uses.
3. **No range sets:** Do not write a set fact whose members an answer could give as a range, such as consecutive codes. If the need is a run of codes, key it as a count, or as one named member, and note the other reading under `ambiguities`.

## What you must not read

Read only `<SPARSE_WORKTREE>` and `<YOUR_FOLDER>`. Never read any of these:
- the author's folder
- `review/`
- `run/`
- `superseded-cal2/`
- B2's sealed folder
- B2's question files or answer keys
- `semantic-pharma-b3-scratch/`
- anything under a `b2-records/` path

## Self-check

- **Read log first:** Before you open any other file, add one line to `<YOUR_FOLDER>/reads.log` that marks the start of this run and its number. Then log every file you open.
- **Validator:** Run `<CHECK_CMD> <YOUR_FOLDER>` until it prints OK, and record the result in `summary.yaml`.
- **Summary:** In `summary.yaml`, list this run's ids with one line each on any ambiguity you recorded. Write no question text, keys or SQL there.
- **Read paths:** Check that every path in `reads.log` starts with `<SPARSE_WORKTREE>` or `<YOUR_FOLDER>`.

## Report

Your final answer must hold no question text, keys or SQL. It lists:
- every file you wrote or changed
- each self-check result
- the validator result
- the ids with a recorded ambiguity
- any denied calls
