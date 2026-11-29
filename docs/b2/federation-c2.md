# C-2 federation check results

The lead ran `scripts/live/federation_check.py` once on b2 85eacce, from 2026-11-28T08:12:45Z to 08:16:10Z. It exited 0. The benchmark warehouse was `581c0f2b3ff0030c`, and the Genie space was `01f1eaf7c4f914bfb371ea48dd80df98`. The raw output is `federation_check_20261128T081245Z.json` in the scratch `federation/` folder.

These results fill design slots O-3, O-4 and O-29.

## Timings

Each query ran 3 times through the foreign catalog, except Genie, which ran once. Times are wall seconds, with warehouse milliseconds in brackets.

| Check | Status | Rows | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|---|
| certified `shortest_bom_path` | ok | 6 | 26.3 (25090) | 9.7 (9202) | 9.3 (8803) |
| certified `trace_supply_exposure` | ok | 18 | 18.3 (17872) | 13.2 (12733) | 11.8 (11192) |
| plain recursive walk | ok | 8 | 6.1 (5788) | 4.9 (4546) | 6.5 (6081) |
| metric view `days_of_supply` | ok | 1 | 6.7 (6284) | 2.5 (2124) | 1.8 (1545) |
| metric view `late_ship_rate` | ok | 1 | 2.8 (2486) | 2.8 (2388) | 2.7 (2331) |
| metric view `qualified_supplier_count` | ok | 1 | 2.3 (2040) | 32.6 (32134) | 3.0 (2666) |
| Genie supply question | ok | 0 | 38.2 | - | - |

## Genie spend

The Genie response carried no spend, and the billing usage query returned 0 rows. So Genie's own spend is not visible.

## What the lead set

- **O-3:** The budget is 30 seconds of wall time per reference query, half the 60-second `run_sql` limit.
- **O-4:** All three features work through federation, so no arm D feature is marked missing.
- **O-29:** Genie spend is not visible, so arm D's cost leaves it out and the cost table says so.
