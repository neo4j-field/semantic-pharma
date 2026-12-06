# Key-checker brief: calibration round 1, rekey run 2, ids KQ

Written 2026-12-06 by the B3 driver for step B3-1, the fold-in of seq's O7 key rulings. It is the task for one `key-checker` run. The driver sends it as the run's prompt. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

You keyed KQ01 to KQ30 in run 1. The author has since reworded two questions, KQ08 and KQ22, under an independent reviewer's ruling. The driver copied their new inbox entries into `<YOUR_FOLDER>/keycheck/inbox/` and wrote `keycheck/inbox/run-2.yaml`, which lists KQ08 and KQ22.

## Your task

- Key KQ08 and KQ22 again, as in Task B and the rekey rule in section 7 of your agent file. Read each question fresh from its new inbox entry.
- Write each key file with run number 2.
- Change no other key file.

## Self-check

- Run `<CHECK_CMD> <YOUR_FOLDER>` and record the result in `summary.yaml`.
- Check that `reads.log` lists every file you opened, and that each path starts with `<SPARSE_WORKTREE>` or `<YOUR_FOLDER>`.

## Report

Your final answer lists every file you changed, each self-check result and any denied calls. It holds no question text, keys or SQL.
