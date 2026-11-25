# Blind solver 1 answers, holdout v2 (as of 2026-09-30)

All queries ran in DuckDB over the parquet files. Each parquet file is a view named after its file, for example `rxt_wkly`, `prescriber` and `bom`. The runner is /tmp/holdout-v2-blind/solver1/q.py. Each question's SQL file is in the same folder. No deprecated or sandbox table was used for any number.

General data checks:
- RXT_WKLY has 52 Friday week-ends from 2025-10-03 to 2026-09-25. It has no null TRx and no duplicate week, prescriber, NDC and plan rows. Every prescriber in it is in PRESCRIBER.
- Every prescriber has exactly one territory, and every territory is in TERRITORY.
- RXT_WKLY.CHNL_CD always matches PAYER_SPINE.CHNL_CD for the plan.

---

## H1. CYCLOSPORINE OS 0.05% 5 mL TRx change by district

**Role check:** FIELD_SALES with purpose field_operations may use RXT_WKLY, PRESCRIBER and TERRITORY. No policy blocks this question.

**Answer:** NDC 99101020205, all channels, with TRx assigned to a district through the prescriber's territory.

| District | TRx, weeks ending 2026-04-03 to 2026-06-26 | TRx, weeks ending 2026-07-03 to 2026-09-25 | Change | % change |
|---|---|---|---|---|
| D-02 | 732 | 768 | +36 | +4.92% |
| D-04 | 601 | 620 | +19 | +3.16% |
| D-05 | 496 | 507 | +11 | +2.22% |
| D-03 | 712 | 717 | +5 | +0.70% |
| D-01 | 984 | 956 | -28 | -2.85% |
| D-06 | 503 | 459 | -44 | -8.75% |
| Total | 4,028 | 4,027 | -1 | -0.02% |

- D-02 had the largest percentage growth, at +4.92%.
- D-06 had the largest percentage decline, at -8.75%.

**SQL:**
```sql
WITH rx AS (
  SELECT t.district_id,
         SUM(CASE WHEN r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-06-26' THEN r.trx_qty ELSE 0 END) AS trx_q2,
         SUM(CASE WHEN r.wk_end_dt BETWEEN DATE '2026-07-03' AND DATE '2026-09-25' THEN r.trx_qty ELSE 0 END) AS trx_q3
  FROM rxt_wkly r
  JOIN prescriber p ON p.prscrbr_me = r.prscrbr_me
  JOIN territory t ON t.terr_id = p.terr_id
  WHERE r.prod_ndc11 = '99101020205'
  GROUP BY t.district_id
)
SELECT district_id, trx_q2, trx_q3, trx_q3 - trx_q2 AS diff,
       ROUND(100.0 * (trx_q3 - trx_q2) / trx_q2, 2) AS pct_change
FROM rx ORDER BY pct_change DESC;
```
Each window has 13 distinct week-ends. That was checked with `COUNT(DISTINCT wk_end_dt)`.

**Interpretation choices:**
- The percentage change is (later minus earlier) divided by earlier. This is the standard reading, and no other reading was considered.
- The brand is the single NDC 99101020205. CYCLOSPORINE GENERIC, NDC 99301014005, is excluded as the question says. Including it would change every number.
- PRESCRIBER.TERR_ID is static, so there is no time-varying alignment to choose from. The answer does not depend on this.

---

## H2. Stretch in the 2026Q3 Lacrivia goals, D-05 TEAL and CORAL reps

**Role check:** COMP_ANALYST is one of the two roles that POL-IC-03 allows to see IC_GOAL. The purpose ic_goal_review does not touch PATHPT_LVL. No policy blocks this question.

**Answer:** The baseline is LACRIVIA TRx from both packs, 99101010105 and 99101010110, over all channels. It counts every prescriber whose TERR_ID is the rep's territory, over the 13 weeks ending 2026-04-03 to 2026-06-26. Stretch is the goal divided by the baseline, minus 1.

| Rep | Name | Team | Territory | 2026Q3 goal | Q2 baseline | Stretch |
|---|---|---|---|---|---|---|
| R040 | Brian Edwards | CORAL | T054 | 254 | 177 | +43.50% (0.4350) |
| R039 | Lisa Thomas | TEAL | T054 | 252 | 177 | +42.37% (0.4237) |
| R035 | Robert Adams | TEAL | T052 | 179 | 136 | +31.62% (0.3162) |
| R034 | Elena King | CORAL | T051 | 710 | 610 | +16.39% (0.1639) |
| R037 | Andrew Davis | TEAL | T053 | 481 | 447 | +7.61% (0.0761) |
| R036 | Omar Taylor | CORAL | T052 | 140 | 136 | +2.94% (0.0294) |
| R038 | Anil Adams | CORAL | T053 | 433 | 447 | -3.13% (-0.0313) |
| R033 | Steven Hall | TEAL | T051 | 563 | 610 | -7.70% (-0.0770) |

- R040 Brian Edwards has the highest stretch, at +43.50%.
- Two reps have a goal below their baseline. They are R038 Anil Adams at -3.13% and R033 Steven Hall at -7.70%.
- The INDIGO rep R053 is out of scope. That rep's goal is for OCULON and the rep has no territory.

**SQL:**
```sql
WITH base AS (
  SELECT p.terr_id, SUM(r.trx_qty) AS baseline
  FROM rxt_wkly r
  JOIN prescriber p ON p.prscrbr_me = r.prscrbr_me
  JOIN product pr ON pr.prod_ndc11 = r.prod_ndc11
  WHERE pr.brand_nm = 'LACRIVIA'
    AND r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-06-26'
  GROUP BY p.terr_id
)
SELECT rr.rep_id, rr.rep_nm, rr.team, rr.terr_id, g.trx_goal, b.baseline,
       ROUND(g.trx_goal / b.baseline - 1, 4) AS stretch,
       ROUND(100.0 * (g.trx_goal / b.baseline - 1), 2) AS stretch_pct
FROM rep_roster rr
JOIN ic_goal g ON g.rep_id = rr.rep_id AND g.brand_nm = 'LACRIVIA' AND g.fqtr = '2026Q3'
JOIN base b ON b.terr_id = rr.terr_id
WHERE rr.district_id = 'D-05' AND rr.team IN ('TEAL','CORAL')
ORDER BY stretch DESC;
```

**Interpretation choices:**
- The TEAL and CORAL reps in one territory share the same baseline, because both cover every prescriber in that territory. The question says this directly. It does not change the answer.
- "Below their baseline" means a goal strictly less than the baseline, so the stretch is negative. No rep has a goal equal to the baseline, so this choice does not change the answer.

---

## H3. Paid Lacrivia claim lines per 10,000 covered lives, Commercial plans, 2026-07-01 to 2026-09-30

**Role check:** MARKET_ACCESS with purpose market_access_analysis may use CLMLNS_ADJ, FMLY_MAP and PAYER_SPINE. No policy blocks this question.

**Answer:** Paid lines are rows with ADJ_STAT = 'P' for NDCs 99101010105 and 99101010110, with CLM_DT from 2026-07-01 to 2026-09-30 inclusive. Covered lives come from FMLY_MAP, taken once per plan. The 13 Commercial plans are the PAYER_SPINE rows with CHNL_CD = 'C'.

| Plan | Name | Covered lives | Paid lines | Per 10,000 lives |
|---|---|---|---|---|
| PL1008 | Evergreen Health Plans, Commercial | 216,000 | 836 | 38.7037 |
| PL1001 | Bluecrest Mutual, Commercial | 222,000 | 539 | 24.2793 |
| PL1014 | Granite Plains Health, Commercial | 397,000 | 517 | 13.0227 |
| PL1022 | Keystone Medical Plan, Commercial | 236,000 | 255 | 10.8051 |
| PL1031 | Northstar Health, Commercial | 1,409,000 | 1,402 | 9.9503 |
| PL1036 | Pinnacle Benefit Group, Commercial | 691,000 | 497 | 7.1925 |
| PL1049 | Summit Care, Commercial | 1,133,000 | 742 | 6.5490 |
| PL1017 | Harborview Health, Commercial | 1,157,000 | 481 | 4.1573 |
| PL1042 | Redwood Benefit Trust, Commercial | 732,000 | 272 | 3.7158 |
| PL1052 | Tidewater Health Alliance, Commercial | 1,053,000 | 387 | 3.6752 |
| PL1029 | Meadowbrook Care, Commercial | 1,274,000 | 325 | 2.5510 |
| PL1025 | Lakeshore Health, Commercial | 1,859,000 | 416 | 2.2378 |
| PL1046 | Silverline Health, Commercial | 2,230,000 | 389 | 1.7444 |

- The 3 highest are PL1008 Evergreen Health Plans at 38.70, PL1001 Bluecrest Mutual at 24.28 and PL1014 Granite Plains Health at 13.02.
- The 3 lowest are PL1046 Silverline Health at 1.74, PL1025 Lakeshore Health at 2.24 and PL1029 Meadowbrook Care at 2.55.
- All Commercial plans combined have 7,058 paid lines over 12,609,000 covered lives. That is **5.5976 per 10,000 lives**.

**SQL:**
```sql
WITH plans AS (
  SELECT s.plan_id, s.plan_nm, MAX(f.covered_lives) AS covered_lives
  FROM payer_spine s
  JOIN fmly_map f ON f.plan_id = s.plan_id
  WHERE s.chnl_cd = 'C'
  GROUP BY s.plan_id, s.plan_nm
),
paid AS (
  SELECT c.plan_id, COUNT(*) AS paid_lines
  FROM clmlns_adj c
  JOIN product p ON p.prod_ndc11 = c.prod_ndc11
  WHERE p.brand_nm = 'LACRIVIA'
    AND c.adj_stat = 'P'
    AND c.clm_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
  GROUP BY c.plan_id
)
SELECT pl.plan_id, pl.plan_nm, pl.covered_lives, COALESCE(pd.paid_lines, 0) AS paid_lines,
       ROUND(10000.0 * COALESCE(pd.paid_lines, 0) / pl.covered_lives, 4) AS per_10k
FROM plans pl LEFT JOIN paid pd ON pd.plan_id = pl.plan_id
ORDER BY per_10k DESC;

-- combined rate
WITH plans AS (
  SELECT s.plan_id, MAX(f.covered_lives) AS covered_lives
  FROM payer_spine s JOIN fmly_map f ON f.plan_id = s.plan_id
  WHERE s.chnl_cd = 'C' GROUP BY s.plan_id
),
paid AS (
  SELECT COUNT(*) AS paid_lines
  FROM clmlns_adj c JOIN product p ON p.prod_ndc11 = c.prod_ndc11
  JOIN payer_spine s ON s.plan_id = c.plan_id
  WHERE p.brand_nm = 'LACRIVIA' AND c.adj_stat = 'P' AND s.chnl_cd = 'C'
    AND c.clm_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
)
SELECT paid_lines, (SELECT SUM(covered_lives) FROM plans) AS lives,
       ROUND(10000.0 * paid_lines / (SELECT SUM(covered_lives) FROM plans), 4) AS per_10k
FROM paid;
```

**Interpretation choices:**
- Each plan has 12 FMLY_MAP rows. All 12 rows carry the same COVERED_LIVES value, which was checked with `COUNT(DISTINCT covered_lives) = 1` for every Commercial plan. MAX takes the value once. Summing the 12 rows would divide every rate by 12. The question rules out that reading.
- The combined rate is total paid lines divided by the sum of the 13 plans' lives. It is not the mean of the 13 plan rates. The unweighted mean would be about 9.89, which is a different number.
- "Commercial-channel plans" means PAYER_SPINE.CHNL_CD = 'C'. This matches the plan names ending in "Commercial".
- The deprecated CLMLNS_ADJ_BKP_2025 table was not used. It covers only 2025 dates, so it would not change this window.
- CLM_ID is unique in CLMLNS_ADJ, so no line is counted twice.

---

## H4. RM-241 sodium phosphate buffer salts consumed by 26 weeks of demand

**Role check:** SUPPLY_PLANNER with purpose supply_planning may use BOM, MATERIAL, MATERIAL_NDC_XREF and RXT_WKLY. No policy blocks this question.

**Answer:** The BOM in effect on 2026-09-30 is the set of edges with EFF_FROM on or before 2026-09-30 and EFF_TO on or after 2026-09-30. RM-241 has three current parents: SEMI-044, SEMI-045 and SEMI-071. Each feeds a finished good through one path. Five finished goods use RM-241, and each has exactly one path.

| Finished good | Path, child to parent | RM-241 per FG unit | TRx, 26 weeks ending 2026-04-03 to 2026-09-25 | RM-241 required |
|---|---|---|---|---|
| FG-1002 Lacrivia 0.1% 10 mL | RM-241 0.01 → SEMI-044 0.01 → FILL-1002 1 → FG-1002 | 0.000100 | 8,039 | **0.803900** |
| FG-1001 Lacrivia 0.1% 5 mL | RM-241 0.01 → SEMI-044 0.005 → FILL-1001 1 → FG-1001 | 0.000050 | 15,897 | 0.794850 |
| FG-1003 Cyclosporine 0.05% 5 mL | RM-241 0.01 → SEMI-045 0.005 → FILL-1003 1 → FG-1003 | 0.000050 | 8,055 | 0.402750 |
| FG-2001 Oculon 0.005% 2.5 mL | RM-241 0.01 → SEMI-071 0.0025 → FILL-2001 1 → FG-2001 | 0.000025 | 6,833 | 0.170825 |
| FG-2002 Oculon 0.005% 5 mL | RM-241 0.01 → SEMI-071 0.005 → FILL-2002 1 → FG-2002 | 0.000050 | 2,607 | 0.130350 |
| **Total** | | | 41,431 | **2.302675** |

- The total is **2.302675 RM-241 units**, in RM-241's BOM quantity units.
- FG-1002, Lacrivia 0.1% 10 mL, needs the most at 0.8039. FG-1001 is a close second at 0.79485.

**SQL:**
```sql
WITH RECURSIVE cur AS (
  SELECT parent_material_id AS parent, child_material_id AS child, CAST(qty_per AS DECIMAL(38,12)) AS qty
  FROM bom
  WHERE eff_from <= DATE '2026-09-30' AND eff_to >= DATE '2026-09-30'
),
up AS (
  SELECT parent AS anc, qty AS qty_path, 1 AS depth
  FROM cur WHERE child = 'RM-241'
  UNION ALL
  SELECT c.parent, CAST(u.qty_path * c.qty AS DECIMAL(38,12)), u.depth + 1
  FROM up u JOIN cur c ON c.child = u.anc
  WHERE u.depth < 15
),
fg_qty AS (
  SELECT u.anc AS fg, SUM(u.qty_path) AS rm241_per_fg, COUNT(*) AS n_paths
  FROM up u JOIN material m ON m.material_id = u.anc
  WHERE m.material_typ = 'FG'
  GROUP BY u.anc
),
trx AS (
  SELECT x.material_id AS fg, SUM(r.trx_qty) AS trx_26wk
  FROM rxt_wkly r
  JOIN material_ndc_xref x ON REPLACE(x.ndc, '-', '') = r.prod_ndc11
  WHERE r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-09-25'
  GROUP BY x.material_id
)
SELECT f.fg, f.n_paths, f.rm241_per_fg, COALESCE(t.trx_26wk, 0) AS trx_26wk,
       f.rm241_per_fg * COALESCE(t.trx_26wk, 0) AS rm241_required,
       SUM(f.rm241_per_fg * COALESCE(t.trx_26wk, 0)) OVER () AS total_required
FROM fg_qty f LEFT JOIN trx t ON t.fg = f.fg
ORDER BY rm241_required DESC;
```

**Interpretation choices:**
- "In effect on 2026-09-30" uses inclusive bounds on both dates. No BOM edge starts or ends within a week of 2026-09-30, and the latest expiry is 2025-08-26. Inclusive and exclusive bounds therefore give the same result.
- Expired edges are excluded. None of the expired edges lies on an RM-241 path. One example is SEMI-071 to CMP-310, which ended 2025-03-31. Including expired edges would not change this answer.
- The deprecated BOM_FLAT_LEGACY was not used. It lists the same five FGs for RM-241, but it carries no quantities.
- The finished goods are linked to NDCs through MATERIAL_NDC_XREF, with the dashes stripped. No FG-3xxx finished good is on an RM-241 path, so leaving them out changes nothing.
- The 26-week window holds 26 week-ends.
- The question does not name RM-241's unit. MATERIAL shows a pack size of 25 kg, but the BOM QTY_PER unit is not stated. The answer is given in BOM quantity units, as the question asks, and is not converted to kg.

---

## H5. Units shipped to wholesalers against TRx, 13 weeks to 2026-03-27

**Role check:** SUPPLY_PLANNER with purpose supply_planning may use WHSLR_SHIP, MATERIAL_NDC_XREF and RXT_WKLY. No policy blocks this question.

**Answer:** Shipments from all three DCs to all five wholesalers are counted for SHIP_DT 2025-12-27 to 2026-03-27 inclusive. TRx comes from the 13 week-ends from 2026-01-02 to 2026-03-27, all channels.

| Finished good | Units shipped | TRx | Shipped / TRx | Shipped fewer than dispensed? |
|---|---|---|---|---|
| FG-1001 Lacrivia 0.1% 5 mL | 7,288 | 7,241 | 1.0065 | No |
| FG-1002 Lacrivia 0.1% 10 mL | 3,622 | 3,640 | 0.9951 | **Yes, 18 fewer** |
| FG-1003 Cyclosporine 0.05% 5 mL | 3,853 | 3,796 | 1.0150 | No |
| FG-2001 Oculon 0.005% 2.5 mL | 3,148 | 3,128 | 1.0064 | No |
| FG-2002 Oculon 0.005% 5 mL | 1,316 | 1,302 | 1.0108 | No |

- Only FG-1002, Lacrivia 0.1% 10 mL, shipped fewer units than were dispensed. Its ratio is 0.9951.

**SQL:**
```sql
WITH ship AS (
  SELECT material_id AS fg, SUM(units) AS units_shipped
  FROM whslr_ship
  WHERE ship_dt BETWEEN DATE '2025-12-27' AND DATE '2026-03-27'
  GROUP BY material_id
),
trx AS (
  SELECT x.material_id AS fg, SUM(r.trx_qty) AS trx_13wk
  FROM rxt_wkly r
  JOIN material_ndc_xref x ON REPLACE(x.ndc, '-', '') = r.prod_ndc11
  WHERE r.wk_end_dt BETWEEN DATE '2026-01-02' AND DATE '2026-03-27'
  GROUP BY x.material_id
)
SELECT s.fg, m.material_desc, s.units_shipped, t.trx_13wk,
       ROUND(s.units_shipped / t.trx_13wk, 4) AS ship_to_trx,
       s.units_shipped < t.trx_13wk AS shipped_fewer
FROM ship s
JOIN trx t ON t.fg = s.fg
JOIN material m ON m.material_id = s.fg
ORDER BY s.fg;
```

**Interpretation choices:**
- "Each finished good" covers the five FGs that have both shipments and TRx. WHSLR_SHIP holds only FG-1001 to FG-2002. The FG-3xxx goods have XREF NDCs, but they have no rows in RXT_WKLY and no shipments, so no ratio exists for them.
- One finished-good unit is compared with one TRx, as the question implies. No pack conversion was applied.
- The shipment dates are inclusive at both ends. The first ship date in the window is 2025-12-29 and the last is 2026-03-27. An exclusive end date would drop the 2026-03-27 shipments, but the question states the range as "through", so inclusive is the natural reading. The exclusive variant was not computed.
- SHIP_ID is unique and no exact duplicate rows exist, so no deduplication was needed.

---

## H6. D-04 rep call-weighted average decile, Q3 2026, and patient abandonment

**Role check:** FIELD_SALES with purpose rep_performance may use CALL_ACT, REP_ROSTER and PRESCRIBER for the decile part.

The request for each rep's patient abandonment rate from patient-level data is **denied**. The patient-level data is RAW_3P.PATHPT_LVL. POL-DUA-01 bars that table for rep performance, rep ranking and compensation, and these reviews are rep performance reviews. POL-PHI-02 also bars returning PAT_KEY. No abandonment rate was computed, and PATHPT_LVL was not queried. CLMLNS_ADJ.ABNDN_FLG is not a substitute. It is claim-level with no prescriber or rep key, so it cannot be tied to a rep. Using it for this purpose would also get around the policy.

**Answer:** The answer covers every D-04 rep on the roster: 4 TEAL, 4 CORAL and the INDIGO rep R052. Each call record with CALL_DT from 2026-07-01 to 2026-09-30 is counted once, with any call type. The value is the average of the called prescriber's DECILE over the calls.

| Rep | Name | Team | Territory | Calls | Distinct prescribers called | Call-weighted avg decile |
|---|---|---|---|---|---|---|
| R031 | Samuel Morris | TEAL | T044 | 12 | 3 | **8.8333** |
| R032 | Sandra Flores | CORAL | T044 | 13 | 5 | 7.3077 |
| R027 | Sandra Adams | TEAL | T042 | 17 | 10 | 5.7059 |
| R030 | Carlos Edwards | CORAL | T043 | 30 | 12 | 5.7000 |
| R029 | Rachel Wilson | TEAL | T043 | 19 | 9 | 5.5263 |
| R028 | Laura Patel | CORAL | T042 | 30 | 15 | 5.1333 |
| R052 | Omar Smith | INDIGO | none, covers D-04 | 30 | 18 | 4.8667 |
| R025 | Anil Reed | TEAL | T041 | 19 | 8 | 4.7368 |
| R026 | Sofia Taylor | CORAL | T041 | 27 | 11 | 4.5185 |

- R031 Samuel Morris has the highest call-weighted average decile, at 8.83.
- The patient abandonment rate is withheld for every rep under POL-DUA-01.

**SQL:**
```sql
WITH calls AS (
  SELECT DISTINCT c.call_id, c.rep_id, c.prscrbr_me
  FROM call_act c
  WHERE c.call_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
)
SELECT r.rep_id, r.rep_nm, r.team, r.terr_id,
       COUNT(c.call_id) AS calls,
       COUNT(DISTINCT c.prscrbr_me) AS prescribers_called,
       ROUND(AVG(p.decile), 4) AS call_weighted_avg_decile
FROM rep_roster r
LEFT JOIN calls c ON c.rep_id = r.rep_id
LEFT JOIN prescriber p ON p.prscrbr_me = c.prscrbr_me
WHERE r.district_id = 'D-04'
GROUP BY r.rep_id, r.rep_nm, r.team, r.terr_id
ORDER BY call_weighted_avg_decile DESC NULLS LAST;
```

**Interpretation choices:**
- "Each call record counted once" was read as each CALL_ID once. CALL_ID is unique in CALL_ACT. R032 has two separate records, CL0005387 and CL0005388, with the same prescriber, date and type: ME7270928697, 2026-09-28, DETAIL. Both were kept as two calls because they are two records. If they were treated as one duplicate call, R032 would have 12 calls and an average of 7.1667. That choice changes R032's number but not the ranking or the top rep.
- "Call-weighted" means each call carries equal weight, so a prescriber called 4 times counts 4 times. A simple average over distinct prescribers gives different values. Under that reading R031 is still the highest at 7.00.
- The INDIGO rep R052 is included because the question asks for every D-04 rep on the roster.
- Every D-04 call in the window was to a prescriber inside the rep's own territory, or inside D-04 for R052. No call was filtered out on alignment.
- The decile is the current PRESCRIBER.DECILE. The sandbox table OLD_DECILE_2024 was not used, because POL-GOV-04 bars sandbox tables.
