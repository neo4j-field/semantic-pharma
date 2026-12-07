# Brief: neo-layer-5

Branch `op/b3-neo-layer-5`, built by lane C's builder from b3 once `op/b3-neo-layer-4` and `op/b3-p1-decisions` have merged. Every rule and hard limit in `neo-layer.md` and `redesign-common.md` binds this branch.

## Acceptance rules

1. **P2 names work on N [seq condition, "P2 names usable" in `docs/b3/steps.md`]:** A test walks every FK in the plan. Every `object` and `references` name that N's P2 gives must be accepted by N's describe_object and join_path. Where N's run_sql reads that table, run_sql must accept the name too. If a name fails, fix N so that it is accepted, citing this rule.
2. **Whole-plan name check [lane C round 4 review NIT 1]:** An offline test checks that every Table node name and every Metric node name in the plan is accepted by `tags_and_constraints`.
3. **Non-finite numbers [lane B round 2 review N1]:** P3's filter value model rejects inf and NaN with `allow_inf_nan=False`. A test shows that each one runs no SQL.
4. **Empty filter column [lane B round 2 review N2]:** P3's filter column has `min_length=1`, so the empty-column error text matches D's.
5. **status_listed stays internal [neo-layer-4 recheck NIT 4]:** A test shows that no served table carries `status_listed`.
6. **Docker case for the status column [neo-layer-4 recheck NIT 5]:** A Docker test in `test_integration_docker.py` loads the graph and checks that `table_status` keys come back for listed tables. The driver runs it locally before the merge, because CI leaves Docker tests out.

## Paths

```paths
src/pharma_semantic/neo4j/
semantic/neo4j/
tests/pharma_semantic_neo4j/
tests/pharma_semantic_databricks/conftest.py
tests/pharma_eval/test_supply_demo_fence.py
```

## Stop line

Stop and report if the diff passes 200 changed lines.
