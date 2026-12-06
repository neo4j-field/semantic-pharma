# Brief: neo-layer

Branch `op/b3-neo-layer`. Track: lane C of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

**Split, 2026-12-06:** Lane C is split in two, because one branch passed the stop line. `op/b3-neo-layer` ships rules 4, 5 and 8, and rule 2 without lane A's allowed values, units and status. It merges as soon as it is reviewed. `op/b3-neo-layer-2` ships rules 1 and 3, rule 2's lane A fields and rule 6, after lane A merges. It uses this brief, its paths block and a 600-line stop line of its own. Rules 7 and 9 bind both branches.

## Goal

Arm N gets the N side of contract pairs P1 to P6, so it has every tool D has. The graph stays a metadata graph. It holds no warehouse rows, and no precomputed tables are added. Lane B builds the D side of the same pairs at the same time.

## Acceptance rules

1. **P1, `get_context`:** It keeps its inputs, `question`, `role` and optional `focus`, but picks concepts with lane A's shared matcher in place of its own matching. It serves the same item kinds as D: concepts, metrics, tables, join paths, business rules, policies, prior decisions and certified query names. Its output gives each item's knowledge key, so lane E can check that D and N return equal key sets.
2. **P2, `describe_object`:** It is new and takes `object`, a table, metric or certified query name. It returns the same facts as D's `uc_describe_object`: comment, columns with type, comment, allowed values, unit and status, tags and constraints. A metric adds its definition, and a certified query adds its inputs and text. The facts come from the graph, which loads them from the shared knowledge.
3. **P3, `query_metric`:** It is new, with D's inputs. It builds plain warehouse SQL from lane A's shared metric spec, read from the graph's Metric nodes, runs it with the same warehouse runner that `run_sql` uses, and returns the SQL and up to 200 rows. A dimension or filter column the metric does not declare gives an error envelope and runs no SQL.
4. **P4, `join_path`:** It is new. It applies the contract's P4 rule exactly, by walking the JoinPath nodes. It uses no other join source.
5. **P5 and P6:** `trace_supply_exposure` and `shortest_bom_path` are new. Each reads its certified query text from the graph node and runs it on the warehouse with the same runner. The node text must equal the shared SQL in `semantic/shared/certified/` once whitespace is normalized. A test checks it. The tool does no graph walk over supply rows, because the graph holds none.
6. **The 8 Neo4j gap items:** N serves every `neo4j` entry in `open_gaps`: every `platforms`, `roles`, `standards` and `teams` item, and the four table comments. Prefer the nodes `semantic.py` already makes. Then delete the `neo4j` block from `item_parity.yaml`, after rebasing on lane A.
7. **Descriptions:** Each pair's descriptions must be equal after the contract's platform-term map. Lane E puts them in `tool_contract.py`. Send yours in your report, one per tool, and lane E copies them. Name neither `MEASURE()` nor Cypher in a description.
8. **The warehouse runner:** The N package does not run warehouse SQL today. P3, P5 and P6 take the statement runner as an argument, and lane E passes the harness's `run_sql` runner in through `neo_tool`. Import nothing from `pharma_eval`.
9. **Tests:** Unit tests use the existing fakes in `tests/pharma_semantic_neo4j/tools/`. Docker tests run only in CI. Update the committed graph snapshot if your tests require it.

## Paths

```paths
src/pharma_semantic/neo4j/
semantic/neo4j/
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_eval/test_supply_demo_fence.py
src/pharma_eval/agent/sql_backends.py
src/pharma_eval/agent/fakes.py
src/pharma_eval/agent/arm_adapters.py
tests/pharma_eval/test_governance_check.py
```

- **Not yours:** `tool_contract.py`, `arms.yaml`, and everything under `src/pharma_eval/`, including `arm_adapters.py`. Lane E wires your new tools into `neo_tool`. Give the entry points in your report.

## Stop line

Stop and report if the diff passes 600 changed lines.
