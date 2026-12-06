# Author brief: calibration round 1, revision run 2, ids KQ

Written 2026-12-06 by the B3 driver for step B3-2. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

The benchmark runs every tool call as the service principal of the question's `role`. Only four roles have a service principal: `FIELD_SALES`, `COMP_ANALYST`, `MARKET_ACCESS` and `SUPPLY_PLANNER`. The business spec also lists `COMMERCIAL_ANALYST`, but that role has no principal, so a question with that role cannot run. The run setup refused 5 of your 30 questions for this reason. The user ruled on 2026-12-06 that those questions move to a runnable role.

## Your task

For every file in `<YOUR_FOLDER>/author/questions/` whose `role` is `COMMERCIAL_ANALYST`:

1. **Role:** Set `role` to one of the four runnable roles above. Pick the role whose team in the business spec's "Teams, roles and purposes" section best fits what the question asks. The role must be allowed to read every table in the question's `route_key.tables_of_record`, under the business spec's governance rules.
2. **Purpose:** Set `purpose` to a purpose that the business spec allows for the new role.
3. **Key:** If the new role's access could change what the queries return, rerun the queries of every fact and update its `key` from the new output. Otherwise keep the keys.
4. **If no role fits:** Change nothing in that file. List it under `open_items` with one line saying why.

Change nothing else in any file. Do not use `COMMERCIAL_ANALYST` in any file from now on. This rule replaces the line in `kq-1.md` that says to take roles from the business spec: take them from the business spec, but only from the four runnable roles.

## Self-check

- Run `<CHECK_CMD> <YOUR_FOLDER>` and record the result in `summary.yaml`.
- Run section 9's checks 1, 2, 4, 5 and 6 on every question you changed.
- Under `open_items` in `summary.yaml`, list each question you changed by id, with its old and new role, and say whether you reran its keys. Write no question text, keys or SQL there.

## Report

Your final answer lists every file you changed, by id, with the old and new role and whether its keys were rerun. It also gives each self-check result and any denied calls. It holds no question text, keys or SQL.
