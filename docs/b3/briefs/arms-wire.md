# Brief: arms-wire

Branch `op/b3-arms-wire`. Track: lane E, third branch, of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06, when lane E was split. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. This branch starts after lanes A to D and `op/b3-cross-layer` merge into `b3`, and it merges last.

## Goal

The arms file defines W, K, D, N and G as the contract's "Arms after R3" table says, arm T is gone everywhere, and the R5 call generator exists. This branch carries rules 2 and 10 of `docs/b3/briefs/arms.md`. Read that brief's rules as written.

## Acceptance rules

1. **Rule 2, arms:** As `arms.md` rule 2. Arm G becomes a real arm: add `G` to `Arm` in `src/pharma_eval/records.py` and to the results schema. Then switch the G tests in `tests/pharma_eval/test_b3_arms.py` from the stand-in `K` key with `prompt: genie` to `G`.
2. **Arm T removed:** Remove T from `Arm`, from `DATABRICKS_LAYER_ARMS`, from the results schema, from `eval/config/arms.yaml`, and from every test and plan that names it. Fix `genie.py`'s docstring, which still says "arm D's genie_ask". Change nothing else in a plan.
3. **Rule 10, the R5 call generator:** As `arms.md` rule 10.
4. **Review follow-ups from `op/b3-arms`:** Point the G tests in `test_b3_arms.py` at the real `arms.yaml` entry, and leave G out of `test_every_other_arm_keeps_the_base_tools` [review N4]. Make `load_arms_config` refuse an unknown key, so a typo such as `base_tool:` fails [review N6]. Make the arms file refuse an arm whose `prompt: genie` and `base_tools` disagree [review N2].
5. **Logical names in N's tool inputs:** `neo_tool` maps only `check_policy` inputs to logical names today. It must also map `join_path`'s `from` and `to` and `describe_object`'s `object` when the catalog names are not the defaults [lane C review, handoff note].
6. **Wire `uc_join_path`:** Add it to D's `TOOL_NAMES` and `handlers()` in `databricks/tools.py`, and read its inputs from the schema lane E adds, not from the list in code. Until then `tool_handler` raises `KeyError` for it [lane B review S4].
7. **P5 and P6 descriptions:** In `tool_contract.py`, the P5 and P6 descriptions call `sql` "the certified query text", per contract revision 3.1 [lane C recheck].
8. **P1 schema ["D's P1 stop" line in `docs/b3/steps.md`]:** `uc_get_context` takes `question`, `role` and an optional `focus`, the same schema as N's `get_context`. Its description is lane B's text: "Get the business context for a question: the entities, metrics, tables, business rules and policies that apply, any related prior decisions, and the Unity Catalog functions that read those tables." It comes from N's description by the platform-term map, and the description test passes on the pair. The test applies contract revision 3.7's plural row before the singular. Give the P1 pair test's node id and result in your report. In `arms.yaml`, D's `uc_get_context` gets `mirrors: get_context`. Remove `MAX_CONTEXT_OBJECTS` and the tuned-tool list if nothing else uses them.
9. **Plan files:** `eval/plans/b3.yaml` lists the pool ids and the sealed folder's path. Read only the keys you need to remove T. Print no plan file. Never open `b3-cal1.yaml` or `b3-cal2.yaml`.

10. **"Served by" suffix [contract 3.8]:** `tool_shape` in `arm_tools.py` stops adding " Served by a Unity Catalog function." to mirrored D tools. Lane E's description pair test then covers the shaped text, not only the schema text.
11. **P2 name and text [contract 3.8]:** In one change, give D's P2 the revised P2 description text of contract 3.8, and lane E's description pair test must pass on it [seq on `dbx-layer-11`]. Rename `uc_describe` to `uc_describe_object` in `tool_contract.py`, D's `tools.py`, `eval/config/arms.yaml`, and the scoring references in `src/pharma_eval/scoring/context.py`, `route.py` and `auditor.py`, with `base_tools.py`'s docstring. Scoring of B2 records is out of scope: a scorer that reads old records accepts both names, with a test.
12. **N's warehouse sets [neo-layer-9 decision 4]:** After `neo-layer-9` merges, N's `get_reference` for a warehouse set runs as the run's principal. Without a run context it returns an error. Wire N's `warehouse_registry` into the harness, so arm N's warehouse-set calls reach the warehouse. Add a test that builds the registries through the real `cli._registries`, as the 9b refusal test does. It must show that N's `get_reference` on a warehouse set reaches the runner without an error. This is seq's M1 on `neo-layer-9` and must be done before R5. Give the test's node id in your report, so it can go to seq.

## Paths

```paths
eval/config/arms.yaml
eval/plans/
contracts/results.schema.json
src/pharma_eval/records.py
src/pharma_eval/agent/arm_adapters.py
src/pharma_eval/agent/arm_tools.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/config.py
src/pharma_eval/agent/genie.py
src/pharma_eval/agent/registry.py
tests/pharma_eval/test_new_arms.py
tests/pharma_eval/test_b3_arms.py
tests/pharma_semantic_databricks/test_tools.py
scripts/b2/r5_calls.py
src/pharma_semantic/databricks/tools.py
src/pharma_semantic/shared/tool_contract.py
src/pharma_eval/agent/base_tools.py
src/pharma_eval/scoring/context.py
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/auditor.py
tests/pharma_eval/
src/pharma_eval/agent/loop.py
eval/grader/scrub.yaml
tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py
tests/pharma_semantic_shared/cross_layer/
```

## Stop line

Stop and report if the diff passes 650 changed lines. Driver ruling, 2026-12-06: waived to 700. Rules 3 and 5 move to `arms-wire-2`.
13. **The model sees `model_view()` [neo-layer-9 rule 22 R3, seq C1 to C3]:** In the same commit as rule 12, `loop._call` sends `ToolResult.model_view()` to the model and logs `to_dict()` in `ToolCallLog.envelope`.
    - One test asserts that for N's P7 call on a warehouse set, the logged envelope holds both `sql` and `shown`, and the model content holds only the `shown` text.
    - A second test runs over every tool of every arm's real registry, built through `cli._registries`, not a hand-picked list. It asserts that `model_view()` equals `to_dict()` less the `shown` key for each tool, except N's `get_reference` on a warehouse set. `model_view()` always drops `shown` [neo-layer-9 rule 31]. It also asserts that `to_dict()["shown"]` is None for every tool except that one, which catches a stray `shown` equal to `sql` [seq C2].
    - Any future resume or replay that rebuilds model messages from a logged envelope must use `model_view()`. Today no path does.

