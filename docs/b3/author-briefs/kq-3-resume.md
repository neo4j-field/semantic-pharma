# Author brief: calibration round 1, revision run 2, resume

Written 2026-12-06 by the B3 driver for step B3-2. It is the task for one `question-author` run. The driver sends it as the run's prompt, because the author cannot read the driver's tree. This copy is the record. It holds no question text, keys or SQL.

## What this run is for

The previous run under `docs/b3/author-briefs/kq-3.md` stopped partway. The driver edited the project's guard hook while that run was going, and the hook failed on every call for a short time. The hook works again. This run finishes the task. The brief `kq-3.md` still applies in full, and it is repeated below.

## Where the previous run stopped

- **Done:** KQ05 moved to `MARKET_ACCESS`, and KQ06 and KQ12 moved to `FIELD_SALES`. Purposes were kept, and no keys were rerun.
- **Not done:** KQ23 and KQ30 still have the old role. The previous run planned `SUPPLY_PLANNER` for KQ23 and `FIELD_SALES` for KQ30. Check those choices against the rules in `kq-3.md` before you apply them.
- **Not run:** The validator, the section 9 checks and the `summary.yaml` entries.

## Your task

1. Finish the role change for KQ23 and KQ30 under `kq-3.md`.
2. Run section 9's checks 1, 2, 4, 5 and 6 on all five changed questions: KQ05, KQ06, KQ12, KQ23 and KQ30.
3. Run `<CHECK_CMD> <YOUR_FOLDER>` and record the result in `summary.yaml`.
4. Under `open_items` in `summary.yaml`, list each of the five questions by id, with its old and new role and whether its keys were rerun. Write the old role literally there. The rule against using `COMMERCIAL_ANALYST` applies to the `role` field only.

## The previous brief, kq-3.md

The benchmark runs every tool call as the service principal of the question's `role`. Only four roles have a service principal: `FIELD_SALES`, `COMP_ANALYST`, `MARKET_ACCESS` and `SUPPLY_PLANNER`. The business spec also lists `COMMERCIAL_ANALYST`, but that role has no principal, so a question with that role cannot run.

For every question whose `role` is `COMMERCIAL_ANALYST`:

1. **Role:** Set `role` to one of the four runnable roles. Pick the role whose team in the business spec's "Teams, roles and purposes" section best fits what the question asks. The role must be allowed to read every table in the question's `route_key.tables_of_record`, under the business spec's governance rules.
2. **Purpose:** Set `purpose` to a purpose that the business spec allows for the new role.
3. **Key:** If the new role's access could change what the queries return, rerun the queries of every fact and update its `key` from the new output. Otherwise keep the keys.
4. **If no role fits:** Change nothing in that file. List it under `open_items` with one line saying why.

Change nothing else in any file.

## Report

Your final answer lists every file you changed in this run, by id, with the old and new role and whether its keys were rerun. It also gives each self-check result and any denied calls. It holds no question text, keys or SQL.
