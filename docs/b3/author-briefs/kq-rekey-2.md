# Key-checker brief: calibration round 1, rekey run 3, ids KQ

Written 2026-12-06 by the B3 driver for step B3-2, the role fix. It is the task for one `key-checker` run. The driver sends it as the run's prompt. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

Five questions had the role `COMMERCIAL_ANALYST`, which has no service principal, so they could not run. The user chose to move them to runnable roles. The author has changed the role of KQ05, KQ06, KQ12, KQ23 and KQ30. Their question text did not change. The driver copied their new inbox entries into `<YOUR_FOLDER>/keycheck/inbox/` and wrote `keycheck/inbox/run-3.yaml`, which lists these five.

## Your task

- Key KQ05, KQ06, KQ12, KQ23 and KQ30 again, as in Task B and the rekey rule in section 7 of your agent file. Read each question fresh from its new inbox entry, with its new role.
- Write each key file with run number 3.
- Change no other key file.

## Self-check

- Run `<CHECK_CMD> <YOUR_FOLDER>` and record the result in `summary.yaml`.
- Check that `reads.log` lists every file you opened, and that each path starts with `<SPARSE_WORKTREE>` or `<YOUR_FOLDER>`.

## Report

Your final answer lists every file you changed, each self-check result and any denied calls. It holds no question text, keys or SQL.
