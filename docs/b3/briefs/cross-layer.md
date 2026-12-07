# Brief: cross-layer

Branch `op/b3-cross-layer`. Track: lane E, second branch, of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06, when lane E was split. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. This branch starts after lanes B and C merge into `b3`.

## Goal

Every mirrored pair has one schema, and one test that runs both sides and checks the contract's "equal when" rule. This branch carries rules 1, 7 and 8 of `docs/b3/briefs/arms.md`. Read that brief's rules as written.

## Acceptance rules

1. **Rule 1, schemas:** As `arms.md` rule 1. The descriptions are the ones lanes B and C gave in their reports, which the driver passes on.
2. **Rule 7, cross-layer tests:** As `arms.md` rule 7. Start from lane E's commit `9d9c5ff8` on `op/b3-arms`'s first build, with `git cherry-pick 9d9c5ff8` onto your new branch. Wire `tests/pharma_semantic_shared/cross_layer/sides.py` to lanes B and C's entry points, and remove every `xfail` mark. Each test then passes.
3. **Rule 8, description and prompt tests:** As `arms.md` rule 8.
4. **Readings already made:** P4 steps are returned as stored, not reversed. P7 has its own test through the seam, and P8 keeps `test_purpose_agreement.py`. The `uc_` row of the term map is a plain text replace. The lane reviewer checks each one against the contract.

## Rulings on the first report, at `65cca629` [contract 3.8]

5. **Stop line:** The cherry-pick was about 346 lines of reviewed code, so the 655-line diff is accepted. The stop line is now 900.
6. **Descriptions:** Write the P2, P3 and P4 D texts from contract revision 3.8 into `tool_contract.py`. P2's text names "a Unity Catalog function", so after the map N reads "a certified query". Keep the schema key `uc_describe`; `arms-wire` renames it. Then finish rule 8's pair test for all eight pairs.
7. **P2:** Add the ResourceNames mapping for `object` and the `tables.json` column order to the test now. Keep P2 strict xfail, with the reason "dbx-layer-11 rebuilds D's P2". After `dbx-layer-11` merges, merge b3 in and remove the mark.
8. **P7 warehouse sets:** Keep the five cases strict xfail, with the reason "neo-layer-9 returns warehouse rows on N". After `neo-layer-9` merges, merge b3 in and remove the mark.
9. **"Served by" suffix:** `arms-wire` removes it. Not on this branch.
10. **ci_wait exit 5:** It is expected under the waived budget. Report the CI run's test shards instead.

11. **P7 envelope [seq check 3]:** The P7 pair cases compare the whole result envelope after the term map, not only the rows.

12. **B2 pins [contract 3.9]:** In `tests/pharma_semantic_databricks/test_tools.py`, drop D and N from `B2_ARM_PINS` and keep W's pin. Keep B2's D and N hashes as a comment naming contract 3.9. Change nothing else in that file.
13. **Imported sets:** Keep the six imported P7 sets strict xfail, naming `neo-layer-9` rule 17, until it merges. Seeding the warehouse tables in DuckDB for the five warehouse sets is a follow-up branch after `neo-layer-9` merges, not this one.
15. **row_json as text [seq 3.9 M1]:** The P7 pair case compares `row_json` as text, never decoded. Fold this into the rule 12 commit.
14. **Size:** The diff stands at 992 lines, mostly tests. That is accepted at a stop line of 1050. Add nothing beyond rule 12.

## Paths

```paths
tests/pharma_semantic_databricks/test_tools.py
src/pharma_semantic/shared/tool_contract.py
tests/pharma_semantic_shared/cross_layer/
```

## Stop line

Stop and report if the diff passes 600 changed lines.
