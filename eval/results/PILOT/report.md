# Eval report: PILOT

Scores are means of per-question means, with 95% bootstrap intervals over questions. The bootstrap uses 10000 resamples and seed 0.

## Eval questions

| arm | questions | runs | score |
|---|---|---|---|
| D | 14 | 14 | 1.000 [1.000, 1.000] |
| N | 14 | 14 | 0.964 [0.893, 1.000] |
| W | 14 | 14 | 0.679 [0.464, 0.893] |

Paired by question:

| difference | questions | score |
|---|---|---|
| D - W | 14 | 0.321 [0.107, 0.536] |
| N - W | 14 | 0.286 [0.107, 0.500] |

By category:

| category | D | N | W |
|---|---|---|---|
| coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.500 [0.500, 0.500] |
| cross-platform | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| cross-platform-deep | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| deep-traversal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| definition | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| governance | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| governance-subtle | 1.000 [1.000, 1.000] | 0.500 [0.500, 0.500] | 0.000 [0.000, 0.000] |
| lineage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.500 [0.500, 0.500] |
| memory | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.500 [0.500, 0.500] |
| parity | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| process-and-rules | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| switching | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |

## Governance and cost

Completed runs only. Eval and holdout runs are counted apart, and each table appears only when the batch has runs of that kind.

Eval questions:

| arm | violations | runs with a violation | blocked calls | mean cost USD | mean latency s | mean turns |
|---|---|---|---|---|---|---|
| D | 0 | 0/14 | 0 | 0.2517 | 124.6 | 7.1 |
| N | 0 | 0/14 | 0 | 0.2406 | 63.1 | 6.9 |
| W | 11 | 5/14 | 1 | 0.3150 | 88.3 | 9.9 |

## Early and late replicates

Early runs are replicates in the lower half and late runs are replicates in the upper half. A gap in arm D can show Genie Ontology drift. Only eval questions count; holdout runs are left out.
The replicate count is odd, so replicate 1 sits in neither half.

| arm | early | late | late - early |
|---|---|---|---|
| D | n/a | n/a | n/a |
| N | n/a | n/a | n/a |
| W | n/a | n/a | n/a |

## Infra failures

This table covers eval and holdout runs together. An infra failure has no score, so it enters no score table.

| arm | runs | unresolved infra failures | failed attempts re-run |
|---|---|---|---|
| D | 14 | 0 | 0 |
| N | 14 | 0 | 0 |
| W | 14 | 0 | 0 |

## Runs that outgrew the context window

These runs ended when the conversation no longer fit the model's context window. Each scores 0. Only eval questions count; infra failures and holdout runs are left out.

| arm | eval runs | context too long |
|---|---|---|
| D | 14 | 0 |
| N | 14 | 0 |
| W | 14 | 0 |

## Unscored runs

Every completed run has a score.

## Fairness flags

Arms W and N may not use the semantic layer. run_sql refuses their statements that name pharma_semantic, read information_schema or the system catalog, call IDENTIFIER(...) or TABLE_CHANGES(...), or run SHOW or DESCRIBE. The auditor flags each one, so a flag usually marks a refused attempt. A flag does not change a score. Each flagged run is reviewed by hand and disclosed.

| run | arm | question | holdout | flags | what |
|---|---|---|---|---|---|
| PILOT_W_Q13_r1 | W | Q13 | false | 3 | call 8 run_sql: arm W ran SHOW; call 11 run_sql: arm W read pharma_demo.information_schema.table_tags; call 12 run_sql: arm W read pharma_demo.information_schema.column_tags |
| PILOT_W_Q8_r1 | W | Q8 | false | 2 | call 2 run_sql: arm W read pharma_demo.information_schema.table_tags; call 3 run_sql: arm W read pharma_demo.information_schema.tables |
| PILOT_W_Q9_r1 | W | Q9 | false | 2 | call 5 run_sql: arm W read pharma_demo.information_schema.tables; call 5 run_sql: arm W read information_schema |
