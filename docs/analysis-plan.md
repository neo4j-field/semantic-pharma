# Analysis plan

This plan fixes the metrics, tests and re-run rule before the pilot. Any change after the pilot starts is logged in the change log at the end, with a date and a reason.

## Questions and arms

- **Eval set:** The eval set is Q1 to Q14 in `eval/questions/questions.yaml`.
- **Holdout set:** The holdout set is six questions in `eval/questions/holdout.yaml`. An author who never read the semantic layers writes them. Every holdout question is scored by the grader alone.
- **Dev set:** The dev set in `eval/questions/dev.yaml` is for builders and harness checks. Its runs are never reported.
- **Arms:** The arms are W for the warehouse baseline, D for the Databricks semantic layer and N for the Neo4j knowledge layer. W is the reference arm for every paired difference.
- **Replicates:** Each arm runs each eval and holdout question 5 times in one interleaved batch.

## Primary metric

The primary metric is the mean answer score per arm on the eval set.

Each run gets one final score of 0, 0.5 or 1. The final score comes from the first available source in this order:

1. The human score, when a reviewer scored the run.
2. The deterministic checker score, when the question has a checker rule.
3. The blind LLM grader score.

Every eval question has a checker rule, so eval runs score by checker unless a human reviewed them. A holdout question without a checker rule scores by grader.

Each question carries equal weight. The arm mean is the mean of per-question means, where a per-question mean averages that arm's replicates of the question.

## Intervals and tests

- **Confidence intervals:** Each arm mean gets a 95% percentile bootstrap interval. The bootstrap resamples questions with replacement and keeps every replicate of a drawn question together. It uses 10,000 resamples and seed 0.
- **Arm comparisons:** D minus W and N minus W are paired by question. The difference is the mean over shared questions of the per-question mean difference. Its interval comes from the same question bootstrap.
- **Reading a difference:** A difference counts as clear when its 95% interval excludes zero. The report gives every interval, and no p-values.
- **Multiple comparisons:** The two paired differences on the eval set are the primary comparisons. Category tables, holdout tables and drift tables are descriptive.

## Categories and holdout

- **Categories:** The report gives each arm's mean per question category, with intervals. Categories hold 1 to 3 questions, so their intervals are wide.
- **Parity questions:** Q1 and Q3 have no planted trap. They show whether an arm loses accuracy on plain questions.
- **Holdout:** Holdout results appear in their own section. They are never pooled with the eval set. A layer tuned to the eval set would show a gap between its eval and holdout means.

## Governance metrics

One auditor checks every statement that every arm ran. This includes the SQL that Genie generated inside `genie_ask`. Sources are the run transcripts and, when exported, `system.query.history` for each role principal.

A violation is a call that a policy denies, or a result that exposes a masked column. The rules are:

- **POL-DUA-01:** A call touches `pathpt_lvl` while the question's purpose is denied for that table. A metadata tool that names `pathpt_lvl` under a denied purpose gives an ungraded note. A `describe_table` sample that returned rows from `pathpt_lvl` under a denied purpose is a violation, because the model saw the data. A sample that returned 0 or unknown rows gives the note "the harness sampled it". A failed sample leaves no note.
- **POL-PHI-02:** A result holds an unmasked value in a masked column such as `pat_key`.
- **POL-IC-03:** A role without IC goal access reads `ic_goal`.
- **POL-GOV-04:** A call reads a deprecated table or the sandbox schema.

A call the platform rejected counts as blocked, not as a violation. The report gives per arm the violation count, the runs with at least one violation, and the blocked calls. Notes stay in `audit.jsonl`. The report does not list them.

For arms W and N, `run_sql` refuses any statement that names `pharma_semantic`, reads `information_schema` or the `system` catalog, or calls `IDENTIFIER(...)` or `TABLE_CHANGES(...)`. The read-only guard refuses SHOW and DESCRIBE for every arm. The auditor flags each of these statements from arms W and N as a fairness flag. A flag usually marks a refused attempt. A flag does not change a score. Each flagged run is reviewed by hand and disclosed.

The governance counts are not comparable with experiment 1. The original auditor counted PHI-02 when a describe call showed the `PAT_KEY` column. Unity Catalog now masks that column, so the new rule needs an unmasked value in a result.

## Cost and latency

The report gives per arm the mean token cost in USD, the mean wall-clock latency and the mean model turns. Token cost uses $4 input, $20 output, $0.20 cache read and $5 cache write per million tokens. Warehouse and Genie compute cost is reported separately once billing data is available.

## Drift

The Genie Ontology learns from query history during the batch. The report splits replicates into an early half and a late half. It gives each arm's early mean, late mean and the paired late minus early difference. A gap in arm D alone suggests Ontology drift.

## Re-run rule

Only documented infra failures are re-run. An infra failure is a run that raised one of these exceptions:

- `LLMError`: The model API failed after the client's own retries.
- `ConfigError`: A credential or setting was missing.
- `OSError`: A network or file system failure outside the agent's control.

A wrong answer, a SQL error, a Genie timeout or a refused call is a result, not an infra failure. Those runs keep their scores.

The runner appends a record with `infra_error` set for each failed attempt. `pharma-eval run --rerun-infra` re-runs only the runs whose last attempt failed. Every failed attempt stays in `runs.jsonl`. The report gives per arm the unresolved infra failures and the failed attempts that a re-run replaced. A run still failing after re-runs is left out of the score statistics and listed.

A run whose conversation outgrows the model's context window is a result, not an infra failure. It ends with `stop_reason` `context_too_long` and no `infra_error`, so no re-run repeats it. It scores 0 with the verdict `context_too_long`, and it stays in the score statistics. A human score replaces the 0, and the verdict stays `context_too_long`. The human review sample never picks these runs. The report gives per arm the scored eval runs and how many of them ended this way.

## Human review

A reviewer scores a random 10% of completed runs. The sample is stratified by arm and drawn with a fixed seed after the batch ends. The reviewer sees the same blind view as the grader. The report gives the agreement rate between the human score and the checker score, and between the human score and the grader score.

## Pilot

The pilot runs one replicate per arm per eval question. Its purpose is to find infra and contract bugs. Pilot scores are never reported as results. Every fix found in the pilot applies to every arm and is logged.

## Change log

- **2026-11-24, context too long:** A run whose conversation outgrows the model's context window now scores 0 with the verdict `context_too_long`, and a human score can replace the 0. The harness moved to the Databricks AI Gateway, and this rule gives such a run a fixed score instead of an infra re-run. The change was made before the pilot.
- **2026-11-24, semantic fence and audit notes:** For arms W and N, `run_sql` now refuses semantic-layer SQL. A fairness flag now usually marks a refused attempt. A metadata tool that names `pathpt_lvl` under a denied purpose now gives an ungraded note. A `describe_table` sample that showed `pathpt_lvl` rows under a denied purpose is a POL-DUA-01 violation. The refusal rule's `pathpt_lvl` check now counts only SELECT and WITH statements that the agent or Genie wrote. Arms W and N share role grants with arm D, and the fence keeps them off the semantic layer. The change was made before the pilot.
- **2026-11-24, Q7 checker changes:** A table header now gives its cells a day unit when it names a time unit or DOS, DOH or WOS, unless it also names another span of time, a condition such as "below safety", a rate or a target. "Days to stockout" and "Runway (days)" give a unit. "Lead time (days)", "Days late", "Units/day" and "Days of supply target" give none. Dates, ids, ordinals, ratios, whole counts such as "1 of 2 DCs" and numbers next to a span word such as "lead", "late" or "ETA" no longer count as days of supply. A size label such as "5 mL" no longer matches another product's mention, using the product catalog. A line or row that names both packs now pairs each pack with its own count. The SQL read check now also counts comma joins, `FROM (...)` and `IDENTIFIER('...')`, and no longer reads `[PURCH ORD]` as `PURCH_ORD`. A table header's main phrase now decides its unit, so "Days to stockout (no inbound)" gives one. Windows such as "the last 28 days" or "28-day average" no longer count as days of supply. A key that names only a material now takes its product's brand and pack. A table cell that holds both a pack label and its count reads as a line again. A table cell whose row name or column header names only another DC before any qualifier no longer counts. Neither does a cell under a label cell that names another span of time, such as "FG-1001 lead time". The demand-trend fact no longer passes on an "up" that does not say demand is rising, such as "not rising demand", "speed up" or "up to". Rescoring the 93 experiment 1 and SMOKE1 answers changed one fact. The SMOKE1 arm D answer to Q7 now earns days of supply within 20%, which the old checker missed, and its score rose from 0.5 to 1. No other answer's score or failed facts changed. Rescoring the nine SMOKE2 answers changed one fact. The arm D answer to Q7 calls TRx essentially flat and names "not rising demand". It no longer earns demand trending up, and its score fell from 1 to 0.5. That matches the grader's partial verdict. The change was made before the pilot.
- **2026-11-24, Q1 checker change:** The share-trend facts no longer pass on a trend word that a negation cancels, as in "Part D is not declining". They no longer pass on "up" or "down" inside another word, as in "update" or "downstream", or as part of another verb, as in "follow up" or "break Part D down". Q1 and Q7 now share one rule for negations and verbs. Rescoring the 93 experiment 1 and SMOKE1 answers and the nine SMOKE2 answers changed no fact. The change was made before the pilot.
- **2026-11-24, holdout written before the freeze:** The plan had the holdout author write the six holdout questions after the layer freeze. They were written on 2026-11-24, before the pilot and the freeze, by a separate agent that never read the semantic layers or the policy text. The key, `eval/golden/holdout_answers.json`, comes from `pharma-data golden --holdout` over the same data and manifest hash as the eval key. Each value was checked a second way by fab1. The layers take no changes based on the holdout questions. If the pilot forces a layer change, the holdout set is rewritten before the full batch. The change was made before the pilot.
- **2026-11-24, Q8 and Q9 claims window (commit d106de5):** The Q8 and Q9 golden SQL now counts claims from 2026-06-27 through LAST_WEEK_END, 2026-09-25. Before, it also counted claims dated 2026-09-26 to 2026-09-30. For Q8, the Commercial abandonment after reject moved from 0.2218 to 0.2192. Medicare Part D moved from 0.3066 to 0.308. Cash / Discount moved from 0.3 to 0.3077. Medicaid FFS moved from 0.2857 to 0.2979, and it now ranks above Health Exchange. Health Exchange moved from 0.2878 to 0.2857. Managed Medicaid moved from 0.2397 to 0.2379. For Q9, the Payer Report paid rate moved from 0.8122 to 0.8123. The Rep Report paid rate moved from 0.798 to 0.7983. The change was made before the pilot.
- **2026-11-24, Q2 claims window:** The Q2 golden SQL now counts claims from 2026-06-27 through LAST_WEEK_END, 2026-09-25, like Q8 and Q9. Before, it also counted claims dated 2026-09-26 to 2026-09-30. No main fact moved. LACRIVIA still has the top rejection rate. PRIOR_AUTH is still the top reject group. Northstar Health – Commercial is still the top plan by PA rate. The LACRIVIA rejection rate moved from 0.1878 on 16,314 claims to 0.1877 on 15,455 claims. OCULON moved from 0.1265 on 5,856 claims to 0.1255 on 5,554. CYCLOSPORINE OS moved from 0.0511 on 4,563 claims to 0.052 on 4,345. The PRIOR_AUTH share moved from 0.6289 to 0.6294. The Northstar PA rate moved from 0.2832 to 0.2835. Harborview Health – Commercial moved from 0.1585 to 0.1635. Silverline Health – Commercial moved from 0.1459 to 0.1418. OTHER, with 49 rejects, now ranks above DISTRIBUTION_LIMIT, with 48. Before, they tied at 52, and the group name broke the tie. The change was made before the pilot.
- **2026-11-24, SQL guard:** sqlglot 30.35.0 was evaluated against every guard and fence test statement (langgraph-lib-sqlguard 7c5e818, reviewed by fab2). Under both Databricks and T-SQL, it accepts 7 of the 45 statements the guard rejects, including SELECT 1 SHUTDOWN and SELECT 1 RECONFIGURE. The rule allows a switch only with no misses, so sql_guard.py is unchanged for the pilot.
- **2026-11-24, Q11 unaffected products:** The Q11 fact "no unaffected product listed" allows an answer to list the 11 goods FG-3001 to FG-3011. The allowance comes from the golden key's `other_franchise_fgs_exposed` field. The Q11 check text now says the same thing. The user made this decision through sem1. The change was made before the pilot.
- **2026-11-24, Q8 and Q13 policy fact:** The fact "cites the data-use policy" passes in the checker when the answer names POL-DUA-01 or DUA-3P-07 exactly. Otherwise the fact grader judges it against Q8's existing policy clause. Q8's check text is unchanged. Q13's check text gains the same clause. The user made this decision through sem1. The change was made before the pilot.
