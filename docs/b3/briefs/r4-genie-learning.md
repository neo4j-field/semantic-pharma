# Brief: r4-genie-learning

Branch `op/b3-r4-genie-learning`. Track: phase R4 of `docs/b3/b3-improved.md`, the item "A fresh Genie space deploys" [seq M1, S2, S3]. It is branch 2 of `r4-fresh-genie`, split by the driver's size ruling of 2026-12-07. Cut it from `b3` only after both `op/b3-r4-fresh-genie` and `op/b3-r4-dbx-only` merge. The driver says when. Read `docs/b3/briefs/redesign-common.md` and `docs/b3/briefs/r4-fresh-genie.md` first. Their rules bind this brief.

## Goal

`scripts/live/fresh_genie.py` gets three more checks after the create. No role can edit the space or is a workspace admin. A stable read-back hash of the live space is printed as the baseline that R5 and the batch close compare against. The data tie is tested with the real `guard.require_data`, not a stand-in.

## Acceptance rules

1. **The learning check [r4-fresh-genie rule 7, seq S3]:** After the grant, the script reads the space's permissions with the SDK permissions API, read only. It exits 1 if any role principal holds `CAN_EDIT` or `CAN_MANAGE`, directly or through a group, nested groups included. Role principals are the role groups in `principals.yaml` and their service principals. It prints principal names and levels only. If a role group or role service principal is not found exactly once, it fails closed.
2. **No workspace admin [r4-fresh-genie rule 12, seq S2]:** The same check fails when any role principal is a workspace admin, directly or through a group.
3. **Failure after the create:** A failure in rules 1, 2 or 4 prints that the space exists and that the env file holds its id, and exits nonzero, as in r4-fresh-genie rule 8. No id is printed.
4. **A stable read-back baseline [seq S3 and S1, 2026-12-07]:**
   - Right after the create, the script reads the space twice with `get_space(include_serialized_space=True)`.
   - It hashes a canonical form of each read. The canonical form parses the JSON, sorts the keys, and drops only the fields that change without an edit. List those fields by name in one constant, with the SDK type they come from. Drop nothing else.
   - [seq S1, 2026-12-07] `serialized_space` is a JSON string inside the response. The canonical form parses it too, sorts its keys, and applies the drop list at both levels by path.
   - It prints `live space sha256 <hex>` only if both canonical hashes are equal. Otherwise it exits nonzero under rule 3.
   - The canonical function lives in one module that R5 and the batch close can import. Only hashes are printed.
5. **The real data tie [seq M1]:** Remove `raising=False` from the `require_data` stub in `tests/scripts/test_live_fresh_genie.py`. Add one test that runs `fresh_genie.main` with the real `guard.require_data` on a changed data file, and expects a refusal before any workspace call.
6. **Allowed calls:** The script now also calls `genie.get_space` twice, `permissions.get` and SCIM reads, all read only. A test shows the full call list. It never updates, trashes or deletes.
7. **Tests first, with fakes.** Show each of these mutants fails a test, then revert it:
   - the workspace admin check removed [mutant 6 of r4-fresh-genie];
   - `CAN_MANAGE` granted in place of `CAN_RUN`, caught by the learning check;
   - nested groups not followed;
   - the canonical form keeps a timestamp field, so two reads differ;
   - the double-read equality check removed;
   - the `raising=False` stub put back.
   The canonical test shows that reordered keys, keys reordered inside `serialized_space`, and a changed volatile field all give the same hash. It also shows that a changed instruction or table gives a different one. Build the read-back fixture from the SDK's `GenieSpace` type. No live call is made to record it.

## Out of scope

- R5's and the batch close's own compare: they recompute the canonical hash from a fresh read-back. A mismatch stops G's block, with no fallback to the permission check, and only hashes go in the run record. That belongs to the R5 runner.
- The sent-body sha256 stays as it is, as the provenance check. The driver records both hashes in pre-registration 3.

## Recovery if no baseline prints [seq S2]

After a rule 3 failure, the space exists, the env file holds its id, and no baseline was printed. A rerun of `fresh_genie.py` is refused by title, so G cannot run in R5. The G step then stops and goes to the user. The fix is a follow-up branch that corrects the field list and adds a read-only baseline step. That step reads the space whose id is in the env file and prints the baseline. It has its own guard line and its own go. It is never a second create, and nothing is trashed or deleted to retry.

## Paths

```paths
scripts/live/fresh_genie.py
scripts/live/genie_baseline.py
tests/scripts/test_live_fresh_genie.py
tests/scripts/test_genie_baseline.py
```

## Stop line

Stop and report if the diff passes 400 changed lines.
