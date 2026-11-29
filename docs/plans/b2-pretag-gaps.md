# B2 pre-tag gap list, 2026-11-29

**Status:** Frozen. This is Phase 2a of `docs/plans/b2-pretag-review.md`, revision 2. The commit that adds this file freezes the list. It was written before any seq list reached daz or the lead.

**Author:** toq, with one read-only subagent for the C-4 pilot failures.

**Sources:** Only non-sealed sources were read:
- `tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml` `open_gaps`, and `semantic/shared/parity/not_expressible.yaml`, which is empty;
- the b2 audit log, including the 2026-11-28 22:16:23Z deferral and the 19:52Z "no one-sided gap is left" line;
- `docs/b2/business-spec.md` and `semantic/shared/knowledge/`;
- `eval/config/arms.yaml`, the arm N loader `src/pharma_semantic/neo4j/semantic.py` and the arm D compile under `semantic/databricks/`;
- the C-4 pilot results in `eval/results/b2-pilot/`, for the 8 dev questions only.

**Bar:** It follows the plan, revision 2.
- **Critical:** A gap that one layer arm has and the other does not, between D and N.
- **High:** A named business-spec area that one layer arm cannot answer at all.
- **Medium or low:** Everything weaker.

## Result

No item is critical or high, so no gap fix is needed before the tag. Every item below goes to the post-run backlog.

Every open gap is open on both D and N. None of them makes a business-spec area unanswerable. None of the C-4 pilot failures on D or N traces to a knowledge gap. Every D and N difference in the pilot came from scoring or extraction, which is a setup item. daz received it separately as a setup finding.

## Ranked items

| # | Item | Severity | Arms | Reason | Files |
|---|---|---|---|---|---|
| 1 | `roles:*` | Medium | D and N | The role names reach both arms through the policy texts. In arm D they are in the Genie space, and in arm N they come through `check_policy` and `get_context`. Each role's team and description reach neither arm. Arm N loads Role nodes with both fields but no N tool returns them. The arm D pages carry them, but B2 deploys no pages (BLK-23). | `semantic/shared/knowledge/org.yaml`, `src/pharma_semantic/neo4j/semantic.py:93-97`, `semantic/databricks/knowledge/pages.json` |
| 2 | `teams:*` | Medium | D and N | Team names reach arm D as data product and metric owners, in the Genie space, `domains.json` and `uc_metadata.json`. The team descriptions reach neither arm. Arm N loads Team nodes but no N tool returns them. The spec's "Teams" list is the only place the descriptions appear. | `semantic/shared/knowledge/org.yaml`, `src/pharma_semantic/neo4j/semantic.py:91-92` |
| 3 | "Our packs" scope for finished goods with an NDC but no `core.product` row | Medium | D and N, shared knowledge | This is new, from dev question CQ21. Arm N counted only packs in `core.product`, while arms D and W also counted the FG-30xx packs. No knowledge item says which reading is right. It touches one dev question. | `semantic/shared/knowledge/domain.yaml` (PackagedProduct, Material); business-spec "Glossary" |
| 4 | `platforms:*` | Low | D and N | The platform descriptions, case rules and federated namespace reach neither layer's outputs. Every arm gets `list_tables` and `describe_table` on both platforms, and those return the real names. In the pilot, D and N each ran federated queries on 4 dev questions, and no SQL error came from naming. | `semantic/shared/knowledge/platforms.yaml`, `eval/config/arms.yaml:1-2` |
| 5 | `warehouse_metadata` for `core.account`, `core.call_act`, `core.call_plan` and `core.territory` | Low | D and N | The four table comments reach neither layer's outputs. The base tool `describe_table`, which every arm has, serves them from this file, through `src/pharma_semantic/shared/contracts.py:1-8`. So every arm can reach them, equally. | `semantic/shared/knowledge/warehouse_metadata.yaml:11-37` |
| 6 | `standards:*` | Low | D and N | The standard names and URIs reach neither arm. Arm N loads Standard nodes but returns none of them, and only the undeployed arm D pages carry them. The business spec never names a standard, so no spec area depends on them. | `semantic/shared/knowledge/domain.yaml:9-16`, `src/pharma_semantic/neo4j/semantic.py:101` |

## Not a knowledge gap

- **The "recently" window for daily shipments against Friday Rx weeks:** It comes from dev questions GQ08 and GQ12, and it reads as a question wording item, not a layer gap. It goes to daz as a dev question item.
- **The C-4 pilot D and N differences on GQ08, GQ12, GQ16 and GQ23:** Extraction and scoring caused all four. These are setup items and were sent to daz.
