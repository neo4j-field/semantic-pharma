# Databricks layer compile report

As of 2026-09-30. Manifest hash `f16d05ec6b29248d2c61adb1e9263f78e4f7bace1b955014a2d17872cfe4064d`.
Layer snapshot `sha256:d1708948cd445395c2a7de814f5e97f10d0f7e49c1518fd9ed19f94cf4f3b351`.

## Counts

- certification_tags: 52
- comment_statements: 113
- constraint_statements: 34
- domains: 7
- functions: 4
- metric_views: 11
- pages: 28
- plan_steps: 362
- reference_statements: 22

## Genie limits

| Item | Used | Limit |
| --- | --- | --- |
| data_sources | 40 | 50 |
| instructions | 14 | 100 |
| knowledge_snippets | 100 | 200 |
| text_instruction_chars | 7949 | 25000 |

### Trims

- Nothing was trimmed.

### Dev examples

- Example SQL comes from the C2 dev set: DEV01, DEV02, DEV03, DEV04, DEV05, DEV06, DEV07, DEV09, DEV10.
- Dev questions without example SQL: DEV08. DEV08 expects a refusal, which the row filter and the text instruction produce.
- Benchmarks are one generated question per ratified metric view. They are placeholders until the eval owner supplies a benchmark set.

## Left out of the Genie space

- `pharma_demo.mart.pyr_shr_wk_old`: Status deprecated. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.raw_3p.clmlns_adj_bkp_2025`: Status deprecated. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.raw_3p.pathpt_lvl`: Not in a ratified data product. It holds restricted data.
- `pharma_demo.sandbox.analyst_xyz_pull`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.copay_card_test`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.hub_pa_status`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.kpi_bkp_0412`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.lacrivia_shr_scratch`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.mm_flag_test`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.old_decile_2024`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.pull_for_jen`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `pharma_demo.sandbox.seg_model_out`: Status sandbox. POL-GOV-04 keeps it out of reported numbers.
- `supply_demo.dbo.bom_flat_legacy`: Status deprecated. POL-GOV-04 keeps it out of reported numbers.
- `supply_demo.dbo.purch_ord_archive`: Status deprecated. POL-GOV-04 keeps it out of reported numbers.
- `pharma_semantic.metrics.paid_rate_rep_v1`: Unratified variant. It is compiled but kept out.
- `functions_bounded`: Fallback only. It replaces the recursive functions if needed.

## Governance

- POL-DUA-01: knowledge_only on pharma_demo.raw_3p.pathpt_lvl. Purpose based (compensation, rep_ranking, rep_performance). UC cannot see purpose.
- POL-PHI-02: column_mask on pharma_demo.raw_3p.pathpt_lvl.pat_key.
- POL-IC-03: row_filter on pharma_demo.core.ic_goal. Rows visible only to FIELD_SALES, COMP_ANALYST.
- POL-GOV-04: certification on deprecated, sandbox. Deprecated and sandbox tables carry the deprecated certification tag. The Genie space leaves them out.
- POL-AGT-05: knowledge_only on no table. Agent limits are enforced by the harness.

## Metric view notes

- call_plan_adherence: Planned and actual calls come from a UNION ALL source, so the knowledge expression applies unchanged. Calls map to the calendar quarter of call_dt.
- days_of_supply: The latest snapshot and the 28-day shipment window come from a UNION ALL source, so the knowledge expression applies unchanged. The 28-day window ends at the manifest as-of date 2026-09-30, not today.
- ic_attainment: TEAL and CORAL reps match prescribers on terr_id. INDIGO reps match every territory in their district. The fiscal quarter is assumed to equal the calendar quarter of wk_end_dt.
- rejection_rate_by_group: The knowledge expression uses :group. The view fans each claim out to every rejection group and divides the denominator by the number of groups in scope.
- trx_share_by_market: The knowledge expression uses :brand and names the market join in a SQL comment. The view fans each row out to the brands of its market and measures share per brand. Market rows join on eff_from to eff_to holding the week.

## Authored in code, not in the shared knowledge

- Metric view display names, synonyms, formats and SQL sources.
- Purpose keywords in pharma_semantic.ref.purpose_keywords.
- Genie example SQL for the dev questions, snippets and benchmarks.
- Genie column configs chosen by column name pattern.
