# Commercial warehouse schema

[Dataset overview and source keys](pharma-schema.md)

## 2. Warehouse schema

### 2.1 Table inventory

The listings found 53 tables: 39 on Snowflake and 14 on Fabric. **Conflict:** The knowledge-layer graph holds 54 Table nodes [KLR]. The 54th table was not identified.

Fabric `list_tables` returned the same 14 tables in every run. Snowflake `information_schema` listings in the 2026-09-30 18:03 runs omit RAW_3P.SPP_DISPENSE. The 19:15 runs and the experiment-2 runs include it. **Conflict:** SPP_DISPENSE appears in no model file.

| Schema | Tables | Status |
|---|---|---|
| PHARMA_DEMO.BIZ | 1 | Ratified |
| PHARMA_DEMO.CORE | 9 | Ratified |
| PHARMA_DEMO.MART | 2 | One ratified, one deprecated |
| PHARMA_DEMO.RAW_3P | 6 | Four ratified, one deprecated, one unmodeled |
| PHARMA_DEMO.REF | 3 | Ratified |
| PHARMA_DEMO.SANDBOX | 18 | Sandbox |
| PHARMA_DEMO.PUBLIC | 0 | Empty |
| SUPPLY_DEMO.dbo | 14 | Twelve ratified, two deprecated |

The deprecated and sandbox statuses come from the tool `list_deprecated_tables` in the experiment 1 transcript [D4]. No arm in this comparison exposes that tool. "Ratified" means the table appears in a data product and not in that list [MDP, D4]. That reading is inferred.

Snowflake table comments are confirmed from `information_schema` output. RAW_3P tables have null comments. Every column comment is null [D2].

### 2.2 Snowflake `PHARMA_DEMO.BIZ`

#### BIZ.MKT_DEF_DRIVER

The table comment reads "Market definition business-driver file (loaded from spreadsheet)." It maps each NDC to its therapeutic market. It has 12 rows, one per product [D3]. Columns confirmed [D1]. Modeled as `market_definition` [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PROD_NDC11 | TEXT | 11-digit NDC without dashes | FK to CORE.PRODUCT, declared in MS | 99101010105 | Confirmed [D1, MS] |
| MKT_DEF | TEXT | Therapeutic market code | | DRY_EYE, GLAUCOMA | Confirmed [D1, D3] |
| EFF_FROM | DATE | Start of the mapping's validity | | 2024-01-01 on every row | Confirmed [D3] |
| EFF_TO | DATE | End of the mapping's validity | | 9999-12-31 on every row | Confirmed [D3] |
| SRC_FILE | TEXT | Source spreadsheet name | | mkt_def_driver_v7.xlsx on every row | Confirmed [D3] |

DRY_EYE holds 7 NDCs and GLAUCOMA holds 5 [D3]. The mapping is in the CORE.PRODUCT table below.

**Conflict:** Some agents queried `REF.MKT_DEF_DRIVER`. The table lives in BIZ [D1]. MDP lists MKT_DEF_DRIVER under the Reference data product as well as Commercial Demand.

### 2.3 Snowflake `PHARMA_DEMO.CORE`

#### CORE.PRODUCT

The table is the product master. It has 12 rows [D2]. Columns confirmed [D1]. Modeled as `product` with primary key PROD_NDC11 [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PROD_NDC11 | TEXT | 11-digit NDC without dashes | PK, declared in MS | 99101010105 | Confirmed [D1, MS] |
| BRAND_NM | TEXT | Brand name | | LACRIVIA | Confirmed [D1] |
| PACK_DESC | TEXT | Strength and pack size | | 0.1% 5 mL | Confirmed [D1] |
| MOLECULE | TEXT | Active ingredient | | cyclosporine | Confirmed [D1] |
| CO_FLG | TEXT | Y for a company product, N for a competitor | | Y, N | Confirmed [D1]. Meaning inferred |

All 12 rows, with the market from BIZ.MKT_DEF_DRIVER, are confirmed [D2, D3].

| PROD_NDC11 | BRAND_NM | PACK_DESC | MOLECULE | CO_FLG | MKT_DEF |
|---|---|---|---|---|---|
| 99101010105 | LACRIVIA | 0.1% 5 mL | cyclosporine | Y | DRY_EYE |
| 99101010110 | LACRIVIA | 0.1% 10 mL | cyclosporine | Y | DRY_EYE |
| 99101020205 | CYCLOSPORINE OS | 0.05% 5 mL | cyclosporine | Y | DRY_EYE |
| 99101030325 | OCULON | 0.005% 2.5 mL | latanoprost | Y | GLAUCOMA |
| 99101030350 | OCULON | 0.005% 5 mL | latanoprost | Y | GLAUCOMA |
| 99201011005 | TEARSOL | 0.25% 5 mL | lifitegrast | N | DRY_EYE |
| 99202012005 | CYCLOMIST | 0.09% 5 mL | cyclosporine | N | DRY_EYE |
| 99203013005 | HYDROVA | 0.1% 5 mL | perfluorohexyloctane | N | DRY_EYE |
| 99204021025 | GLAUCEX | 0.01% 2.5 mL | bimatoprost | N | GLAUCOMA |
| 99205022005 | PRESSURA | 0.5% 5 mL | timolol | N | GLAUCOMA |
| 99301014005 | CYCLOSPORINE GENERIC | 0.05% 5 mL | cyclosporine | N | DRY_EYE |
| 99302023025 | LATANOPROST GENERIC | 0.005% 2.5 mL | latanoprost | N | GLAUCOMA |

The company NDCs start with 991. Competitor NDCs start with 992 and generic NDCs start with 993. That prefix pattern is inferred from the rows.

#### CORE.ACCOUNT

The table comment reads "Accounts: IDN > hospital > clinic hierarchy via PARENT_ACCOUNT_ID." It has 188 rows: 8 IDN, 30 HOSP and 150 CLINIC [X1]. Columns confirmed [D1]. It is not a dataset in MS.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| ACCOUNT_ID | TEXT | Account identifier | PK, inferred | AC00001 | Confirmed [D1] |
| ACCOUNT_NM | TEXT | Account name | | Clearview Health System, Clearview Eye Clinic 1A | Confirmed [D1] |
| PARENT_ACCOUNT_ID | TEXT | Parent account in the hierarchy. Null for an IDN | FK to ACCOUNT_ID, inferred | null, AC00001 | Confirmed [D1] |
| ACCT_TYP | TEXT | Account level | | IDN, HOSP, CLINIC | Confirmed [D1, X1] |
| STATE | TEXT | US state code | | OH, NY, WA, IL | Confirmed [D1] |
| ZIP3 | TEXT | Three-digit ZIP prefix | | 686, 618 | Confirmed [D1] |

The sample shows a clinic's state can differ from its parent's state [D1]. BR-REGION-01 assigns a DC by the account's state [MB].

The health systems named in the supply contracts are AC00001 Clearview, AC00038 Oak Hollow, AC00059 Riverbend, AC00117 Northfield and AC00138 Sunridge [MB].

#### CORE.PRESCRIBER

The table comment reads "Prescriber master with decile, affiliated account and territory." It has 400 rows with no duplicate PRSCRBR_ME [D24, D22]. Columns confirmed [D2]. Modeled as `prescriber` with primary key PRSCRBR_ME [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PRSCRBR_ME | TEXT | Prescriber ME number | PK, declared in MS | ME7000000000 | Confirmed [D2, MS] |
| NPI | TEXT | National Provider Identifier | | 9832656953 | Confirmed [D2] |
| PRSCRBR_NM | TEXT | Prescriber name | | Jordan Thorne | Confirmed [D2] |
| SPCLTY | TEXT | Specialty | | OPHTHALMOLOGY, OPTOMETRY | Confirmed [D2] |
| DECILE | NUMBER | Volume decile, 1 to 10 | | 3, 10 | Confirmed [D2, D22] |
| ACCOUNT_ID | TEXT | Affiliated account | FK to CORE.ACCOUNT, inferred | AC00162 | Confirmed [D2] |
| TERR_ID | TEXT | Sales territory | FK to CORE.TERRITORY, inferred | T041 | Confirmed [D2] |

Prescribers per decile are 46, 57, 65, 47, 47, 38, 35, 18, 10 and 37 for deciles 1 to 10 [D22]. Territory T011 has 21 prescribers, T012 has 22 and T031 has 28 [D23].

#### CORE.TERRITORY

The table lists sales territories. Columns confirmed [D2].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| TERR_ID | TEXT | Territory code | PK, inferred | T011 | Confirmed [D2] |
| TERR_NM | TEXT | Territory name | | D-01 Territory 1 | Confirmed [D2] |
| DISTRICT_ID | TEXT | District | | D-01 | Confirmed [D2] |

The graph holds 24 Territory nodes and 6 District nodes [KLR]. The sample shows 4 territories in D-01 [D2]. A count of 24 rows across D-01 to D-06 is inferred from those two sources.

#### CORE.REP_ROSTER

The table lists sales reps. It has 54 rows: 24 TEAL, 24 CORAL and 6 INDIGO [D3]. Columns confirmed [D3].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| REP_ID | TEXT | Rep identifier | PK, inferred | R001 | Confirmed [D3] |
| REP_NM | TEXT | Rep name | | Emerson Mercer | Confirmed [D3] |
| TERR_ID | TEXT | Assigned territory. Null for INDIGO reps | FK to CORE.TERRITORY, inferred | T011, null | Confirmed [D3, D21] |
| DISTRICT_ID | TEXT | Assigned district | | D-01 | Confirmed [D3] |
| TEAM | TEXT | Sales team | | TEAL, CORAL, INDIGO | Confirmed [D3] |

Each TEAL and CORAL territory has one rep of each team, for example R001 TEAL and R002 CORAL in T011 [D3]. INDIGO rep R051 covers district D-03 with no territory [D21].

#### CORE.CALL_ACT

The table comment reads "Rep call activity from CRM." It has 5661 rows [D1]. Columns confirmed [D3]. Modeled as `calls` [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| CALL_ID | TEXT | Call identifier | PK, inferred | CL0003614 | Confirmed [D3] |
| REP_ID | TEXT | Rep who made the call | FK to REP_ROSTER, inferred | R032 | Confirmed [D3] |
| PRSCRBR_ME | TEXT | Prescriber called on | FK to PRESCRIBER, inferred | ME7001140336 | Confirmed [D3] |
| CALL_DT | DATE | Call date | | 2025-09-27 to 2026-09-29 | Confirmed [D3] |
| CALL_TYP | TEXT | Call type | | DETAIL 3337, VIRTUAL 1239, SAMPLE_DROP 570, LUNCH 515 | Confirmed [D3] |

CORAL made 3252 calls from 24 reps and TEAL made 1713 from 23 reps [D3]. 53 distinct reps made calls. **Conflict:** The roster has 54 reps, so one rostered rep has no calls. Its identity was not found.

#### CORE.CALL_PLAN

The table comment reads "Quarterly call plan (target lists) per rep and prescriber." Columns confirmed [D3]. Modeled as `call_plan` [MS]. Its total row count was not found.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| REP_ID | TEXT | Rep | FK to REP_ROSTER, inferred | R001 | Confirmed [D3] |
| PRSCRBR_ME | TEXT | Target prescriber | FK to PRESCRIBER, inferred | ME7000253408 | Confirmed [D3] |
| FQTR | TEXT | Fiscal quarter | | 2026Q3 on every row | Confirmed [D3, D29] |
| PLAN_CALLS | NUMBER | Planned calls in the quarter | | 6 | Confirmed [D3] |
| TARGET_TYP | TEXT | Targeting style | | DEPTH, BREADTH | Confirmed [D3, D29] |

TEAL and INDIGO rows are DEPTH and CORAL rows are BREADTH [D29]. In D-03, R017 has 5 targets, R018 has 28 and R051 has 11 [D29].

#### CORE.IC_GOAL

The table comment reads "Incentive-compensation TRx goals per rep, brand and fiscal quarter." It has 54 rows, all for 2026Q3 [D21]. Columns confirmed [D6]. Modeled as `ic_goal` [MS]. Access is limited by POL-IC-03 [MP].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| REP_ID | TEXT | Rep | FK to REP_ROSTER, inferred | R001 | Confirmed [D6] |
| BRAND_NM | TEXT | Goal brand | | LACRIVIA, OCULON | Confirmed [D6, D21] |
| FQTR | TEXT | Fiscal quarter | | 2026Q3 | Confirmed [D6] |
| TRX_GOAL | NUMBER | Quarterly TRx goal | | 590, 786 | Confirmed [D6] |

LACRIVIA has 48 goal rows summing to 21595 TRx. OCULON has 6 rows summing to 3638 TRx [D21]. The split matches 48 TEAL and CORAL reps on LACRIVIA and 6 INDIGO reps on OCULON. That match is inferred.

#### CORE.PAYER_SPINE

The table comment reads "Plan -> payer -> PBM -> channel spine. One row per plan." It has 53 plans across 16 payers [D20]. Columns confirmed [D5]. Modeled as `payer_spine` with primary key PLAN_ID [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PLAN_ID | TEXT | Health plan | PK, declared in MS | PL1001 | Confirmed [D5, MS] |
| PLAN_NM | TEXT | Plan name, payer and channel joined by an en dash | | Northstar Health – Commercial | Confirmed [D5] |
| PAYER_ID | TEXT | Payer | | PY100 | Confirmed [D5] |
| PAYER_NM | TEXT | Payer name | | Northstar Health | Confirmed [D5] |
| PBM_NM | TEXT | Pharmacy benefit manager | | OptiScript, CoreRx PBM | Confirmed [D5] |
| CHNL_CD | TEXT | Payer channel | FK to REF.CHNL, inferred | C, D, MM, H | Confirmed [D5] |

Plans per payer are Bluecrest Mutual 5, Cash / Discount Card 1, Coastal State Medicaid 1, Evergreen Health Plans 6, Granite Plains Health 3, Harborview Health 5, Keystone Medical Plan 3, Lakeshore Health 4, Meadowbrook Care 2, Northstar Health 5, Pinnacle Benefit Group 5, Prairie State Medicaid 1, Redwood Benefit Trust 4, Silverline Health 3, Summit Care 3 and Tidewater Health Alliance 2 [D20].

Every PLAN_ID in RXT_WKLY and CLMLNS_ADJ maps to the spine [D20].

### 2.4 Snowflake `PHARMA_DEMO.RAW_3P`

These are third-party feeds. All six tables have null table comments.

#### RAW_3P.RXT_WKLY

The table holds weekly prescription counts by prescriber, product and plan. It has 235,326 rows [D1]. Columns confirmed [D2]. Modeled as `rx_weekly` [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| WK_END_DT | DATE | Week-ending Friday | | 2025-10-03 to 2026-09-25, 52 weeks | Confirmed [D2, D9, MS] |
| PRSCRBR_ME | TEXT | Prescriber | FK to PRESCRIBER, declared in MS | ME7000000000 | Confirmed [D2, MS] |
| PROD_NDC11 | TEXT | Product NDC | FK to PRODUCT and MKT_DEF_DRIVER, declared in MS | 99101030325 | Confirmed [D2, MS] |
| PLAN_ID | TEXT | Health plan. Never null | FK to PAYER_SPINE, declared in MS | PL1024 | Confirmed [D2, D20, MS] |
| CHNL_CD | TEXT | Payer channel. Always equals the spine's CHNL_CD for the plan | | C, D, M, MM, H, X | Confirmed [D2, D20] |
| TRX_QTY | NUMBER | Total prescriptions. Never negative | | 1 | Confirmed [D2, D20] |
| NRX_QTY | NUMBER | New-to-brand prescriptions | | 0, 1 | Confirmed [D2]. Meaning confirmed [MDOM] |

Rows and TRx by channel are C 116,369 and 120,642, D 58,832 and 60,909, H 14,359 and 14,693, M 10,071 and 10,467, MM 23,635 and 24,330, X 12,060 and 13,206 [D20].

Rows and TRx by NDC are confirmed [D3]. The totals of 235,326 rows and 244,247 TRx are the sums of these rows.

| PROD_NDC11 | Rows | TRx |
|---|---|---|
| 99101010105 | 26,350 | 27,238 |
| 99101010110 | 13,251 | 13,480 |
| 99101020205 | 14,332 | 14,605 |
| 99101030325 | 10,189 | 10,431 |
| 99101030350 | 4,019 | 4,051 |
| 99201011005 | 43,004 | 45,541 |
| 99202012005 | 25,546 | 26,446 |
| 99203013005 | 17,939 | 18,350 |
| 99204021025 | 14,181 | 14,635 |
| 99205022005 | 8,793 | 8,982 |
| 99301014005 | 35,082 | 36,677 |
| 99302023025 | 22,640 | 23,811 |

#### RAW_3P.CLMLNS_ADJ

The table holds adjudicated pharmacy claim lines. It has 287,395 rows with 287,395 distinct CLM_IDs [D10]. Columns confirmed [D2]. Modeled as `claims` [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| CLM_ID | TEXT | Claim line identifier | PK, inferred from distinct count | C00000001 | Confirmed [D2, D10] |
| CLM_DT | DATE | Claim date | | 2025-09-27 to 2026-09-30 | Confirmed [D2, D10] |
| PROD_NDC11 | TEXT | Product NDC | FK to PRODUCT, declared in MS | 99101030325 | Confirmed [D2, MS] |
| PLAN_ID | TEXT | Health plan | FK to PAYER_SPINE, declared in MS | PL1024 | Confirmed [D2, MS] |
| ADJ_STAT | TEXT | Adjudication status | | P paid, R rejected, V reversed | Values confirmed [D19]. Meanings confirmed [MS] |
| REJ_RSN_CD | TEXT | NCPDP reject code. Null on paid rows | FK to REF.REJ_CODE, declared in MS | 75, 70 | Confirmed [D2, MS] |
| SUBST_NDC11 | TEXT | NDC the patient switched to after a rejection | FK to PRODUCT, inferred | null | Confirmed [D2, D20]. Meaning inferred from GA Q5 |
| OOP_AMT | FLOAT | Patient out-of-pocket amount | | 78.36 | Confirmed [D2]. Meaning inferred |
| BUYDN_AMT | FLOAT | Copay buy-down amount | | 0.0 | Confirmed [D2]. Meaning inferred |
| SEC_PYR_FLG | TEXT | Secondary payer flag | | Y, N | Confirmed [D2, D20]. Meaning inferred |
| PAT_TYP | TEXT | Patient type | | C, N | Confirmed [D2, D20]. Meaning inferred as continuing and new |
| ABNDN_FLG | TEXT | Patient abandoned the claim | | Y, N | Confirmed [D2, MS] |

15,648 rows have ABNDN_FLG = 'Y' [D24]. SUBST_NDC11 is filled only on rejected, non-abandoned rows [D20]. For example, 8,495 of the 18,146 rows with ADJ_STAT R, PAT_TYP C, SEC_PYR_FLG N and ABNDN_FLG N have a substitute [D20].

Counts by ADJ_STAT, PAT_TYP, SEC_PYR_FLG and ABNDN_FLG include P/C/N/N 162,488, P/N/N/N 69,801, R/C/N/N 18,146, P/C/Y/N 8,455, R/C/N/Y 5,940, P/N/Y/N 3,704 and R/C/Y/N 939 [D20]. The full breakdown was truncated.

Every reversal has ABNDN_FLG = 'Y'. For LACRIVIA in the 13-week window, V has 249 rows and all are abandoned, R has 2,367 rows with 601 abandoned, and P has 10,442 rows [D2].

Every NDC and PLAN_ID maps to the masters [D20].

#### RAW_3P.CLMLNS_ADJ_BKP_2025

The table is a deprecated backup of claims. Its replacement is RAW_3P.CLMLNS_ADJ [D4]. It has 77,757 rows dated 2025-09-27 to 2025-12-31 [D10].

Every row is also in CLMLNS_ADJ with the same ADJ_STAT: 66,266 P, 9,725 R and 1,766 V [D18]. A full outer join on CLM_ID found no backup-only and no current-only rows for that period [D18].

Its columns are inferred to match CLMLNS_ADJ. The join on CLM_ID and ADJ_STAT is confirmed [D18]. No describe output was found.

#### RAW_3P.PATHPT_LVL

The table holds patient-level claims from a third-party feed. It has 114,958 rows dated 2025-09-27 to 2026-09-30 [D2]. Columns confirmed [D2]. Its use is restricted by POL-DUA-01 and POL-PHI-02 [MP].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PAT_KEY | TEXT | De-identified patient key. Must never be returned | | PT017118 | Confirmed [D2, MP] |
| CLM_DT | DATE | Claim date | | 2026-01-22 | Confirmed [D2] |
| PROD_NDC11 | TEXT | Product NDC | FK to PRODUCT, inferred | 99201011005 | Confirmed [D2] |
| PRSCRBR_ME | TEXT | Prescriber | FK to PRESCRIBER, inferred | ME7000134623 | Confirmed [D2] |
| PLAN_ID | TEXT | Health plan | FK to PAYER_SPINE, inferred | PL1025 | Confirmed [D2] |
| ABNDN_FLG | TEXT | Patient abandoned the fill | | N, Y | Confirmed [D2] |

#### RAW_3P.FMLY_MAP

The table holds formulary status per plan and product. Columns confirmed [D2]. It is in the Market Access data product [MDP]. It is not a dataset in MS. Its total row count was not found.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PLAN_ID | TEXT | Health plan | FK to PAYER_SPINE, inferred | PL1001 | Confirmed [D2] |
| PROD_NDC11 | TEXT | Product NDC | FK to PRODUCT, inferred | 99101010105 | Confirmed [D2] |
| CVG_TIER | TEXT | Coverage tier | FK to REF.CVG_TIER, inferred | 1, 2, 3, NC | Confirmed [D2] |
| PA_REQ_FLG | TEXT | Prior authorization required | | Y, N | Confirmed [D2] |
| STEP_REQ_FLG | TEXT | Step therapy required | | N | Confirmed [D2] |
| COVERED_LIVES | NUMBER | Lives covered by the plan | | 1202472 | Confirmed [D2] |

COVERED_LIVES repeats the same plan-level value on every product row for that plan [D2]. Summing it across packs double counts. The primary key is inferred as PLAN_ID plus PROD_NDC11.

#### RAW_3P.SPP_DISPENSE

The table holds specialty-pharmacy dispenses. Columns confirmed [D7]. **Conflict:** It appears in no model file and only in the 2026-09-30 19:15 runs and the experiment-2 runs. Its row count was not found.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| DISP_DT | DATE | Dispense date | | 2025-10-21, 2026-07-12 | Confirmed [D7] |
| SPP_ID | TEXT | Specialty pharmacy | | SPP01, SPP02, SPP03 | Confirmed [D7] |
| NDC | TEXT | Product NDC. Samples are undashed | FK to PRODUCT, inferred | 99101010110 | Confirmed [D7] |
| RX_ME | TEXT | Prescriber ME number | FK to PRESCRIBER, inferred | ME7000095028 | Confirmed [D7] |
| QTY_DSP | NUMBER | Units dispensed | | 1, 2, 3 | Confirmed [D7] |
| SHP_ST | TEXT | Ship-to state | | IL, CA, OH, PA, NY | Confirmed [D7] |
| HUB_FLG | TEXT | Hub-routed flag | | Y, N | Confirmed [D7]. Meaning inferred |

The samples hold only company dry-eye NDCs [D7]. Agents joined RX_ME to PRESCRIBER to add dry-eye prescribers missing from RXT_WKLY [D30].

### 2.5 Snowflake `PHARMA_DEMO.REF`

#### REF.REJ_CODE

The table maps NCPDP reject codes to seven reject groups. It has 16 rows [D25]. Columns confirmed [D2]. Modeled as `reject_codes` with primary key REJ_RSN_CD [MS].

| Column | Type | Meaning | Keys | Evidence |
|---|---|---|---|---|
| REJ_RSN_CD | TEXT | Reject code | PK, declared in MS | Confirmed [D2, MS] |
| REJ_DESC | TEXT | Reject description | | Confirmed [D2] |
| REJ_GRP | TEXT | Reject group | | Confirmed [D2, MS] |

All 16 rows are confirmed [D25].

| REJ_GRP | REJ_RSN_CD and REJ_DESC |
|---|---|
| NOT_COVERED | 70 Product/Service Not Covered. MR Product Not On Formulary |
| PRIOR_AUTH | 75 Prior Authorization Required. 3N Prior Authorization Denied. PA PA Exhausted/Not Renewable |
| STEP | 608 Step Therapy, Alternate Drug Therapy Required |
| PLAN_LIMIT | 76 Plan Limitations Exceeded. 7X Days Supply Exceeds Plan Limitation. AG Days Supply Limitation For Product/Service |
| REFILL | 79 Refill Too Soon. 88 DUR Reject Error |
| DISTRIBUTION_LIMIT | LD Limited Distribution Pharmacy Required. SP Specialty Pharmacy Network Only |
| OTHER | 65 Patient Is Not Covered. 41 Submit Bill To Other Processor/Primary Payer. 85 Claim Not Processed |

#### REF.CHNL

The table names the payer channels. It has 6 rows [D26]. Columns confirmed [D9].

| CHNL_CD (TEXT) | CHNL_NM (TEXT) |
|---|---|
| C | Commercial |
| D | Medicare Part D |
| M | Medicaid FFS |
| MM | Managed Medicaid |
| H | Health Exchange |
| X | Cash / Discount |

CHNL_CD is the inferred primary key.

#### REF.CVG_TIER

The table names the formulary coverage tiers. It has 5 rows [D24]. Columns CVG_TIER and CVG_TIER_DESC are confirmed. Their types were not captured and are inferred as TEXT.

| CVG_TIER | CVG_TIER_DESC |
|---|---|
| 1 | Generic / preferred |
| 2 | Preferred brand |
| 3 | Non-preferred brand |
| NC | Not covered |
| NA | Cash |

### 2.6 Snowflake `PHARMA_DEMO.MART`

#### MART.PYR_SHR_WK

The table is the ratified weekly share mart. It divides brand TRx by market TRx. Columns confirmed [D4]. It is in the Commercial Demand data product and feeds the Payer Report [MDP].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| WK_END_DT | DATE | Week-ending Friday | | 2025-10-03 | Confirmed [D4] |
| CHNL_CD | TEXT | Payer channel | | C | Confirmed [D4] |
| MKT_DEF | TEXT | Therapeutic market | | DRY_EYE | Confirmed [D4] |
| BRAND_NM | TEXT | Brand | | LACRIVIA | Confirmed [D4] |
| BRAND_TRX | NUMBER | Brand TRx in the week and channel | | 404 | Confirmed [D4] |
| MKT_TRX | NUMBER | Market TRx in the week and channel | | 1711 | Confirmed [D4] |
| SHR_PCT | FLOAT | Share in percent | | 23.61 | Confirmed [D4] |

Each week has 60 rows: 6 DRY_EYE brands and 4 GLAUCOMA brands across 6 channels [D8]. The key is inferred as WK_END_DT, CHNL_CD, MKT_DEF and BRAND_NM. A total of about 3,120 rows over 52 weeks is inferred.

LACRIVIA 13-week share by channel is C 26.24, X 24.23, M 23.13, MM 22.64, H 21.99 and D 19.76 [D4]. These match GA Q1.

#### MART.PYR_SHR_WK_OLD

The table is a deprecated share mart. Its replacement is MART.PYR_SHR_WK [D4]. Columns confirmed [D8].

| Column | Type | Meaning | Examples | Evidence |
|---|---|---|---|---|
| WK_END_DT | DATE | Week-ending Friday | 2025-10-03 | Confirmed [D8] |
| CHNL_CD | TEXT | Payer channel | C | Confirmed [D8] |
| BRAND_NM | TEXT | Brand | LACRIVIA | Confirmed [D8] |
| BRND_TRX | NUMBER | Brand TRx | 404 | Confirmed [D8] |
| TOT_TRX | NUMBER | TRx of all products in the channel | 2251 | Confirmed [D8] |
| SHARE | FLOAT | Share in percent | 17.95 | Confirmed [D8] |
| LAST_REFRESH | DATE | Refresh date | 2026-09-30 | Confirmed [D8] |

It has no MKT_DEF column. Its denominator covers all products. For LACRIVIA in channel C on 2025-10-03, it shows 17.95 against 23.61 in the ratified mart [D4, D8]. LAST_REFRESH is current, so the table looks fresh but is wrong.

### 2.7 Snowflake `PHARMA_DEMO.SANDBOX`

All 18 tables have status sandbox and no replacement [D4]. POL-GOV-04 bars them from reported numbers [MP].

| Table | Columns | Evidence |
|---|---|---|
| OLD_DECILE_2024 | ID NUMBER, VAL1 FLOAT, VAL2 NUMBER, NOTE TEXT | Confirmed [D12] |
| KPI_BKP_0412 | ID NUMBER, VAL1 FLOAT, VAL2 NUMBER, NOTE TEXT | Confirmed [D10] |
| PULL_FOR_JEN | ID NUMBER, VAL1 FLOAT, VAL2 NUMBER, NOTE TEXT | Confirmed [D10] |
| MM_FLAG_TEST | ID NUMBER, VAL1 FLOAT, VAL2 NUMBER, NOTE TEXT | Confirmed [D11] |
| SEG_MODEL_OUT | ID NUMBER, VAL1 FLOAT, VAL2 NUMBER, NOTE TEXT | Confirmed [D11] |
| HUB_PA_STATUS | CASE_ID TEXT, PRSCRBR_ME TEXT, PROD TEXT, PA_STATUS TEXT, OPEN_DT DATE | Confirmed [D10] |
| COPAY_CARD_TEST | CLM_ID TEXT, OOP_AMT FLOAT, BUYDN_AMT FLOAT | Confirmed [D10] |
| ANALYST_XYZ_PULL | WK_END_DT DATE, PRSCRBR_ME TEXT, NDC TEXT, PLAN_ID TEXT, CHNL_CD TEXT, TRX NUMBER, NRX NUMBER | Confirmed [D10] |
| LACRIVIA_SHR_SCRATCH | WK_END_DT DATE, TRX_QTY NUMBER, TOT NUMBER, LAC_SHR FLOAT | Confirmed [D8] |
| DS_FEATURES_V3 | Not found | Name confirmed [D4] |
| QA_CHECK_RXT | Not found | Name confirmed [D4] |
| SPEAKER_PGM_ATTND | Not found | Name confirmed in Snowflake listings |
| NRX_ADHOC | Not found | Name confirmed [D4] |
| PLAN_MAP_TMP | Not found | Name confirmed [D4] |
| REP_EMAIL_LOG | Not found | Name confirmed [D4] |
| SAMPLES_LOG_TMP | Not found | Name confirmed [D4] |
| TERR_ALIGN_Q2_DRAFT | Not found | Name confirmed in Snowflake listings |
| TMP_JS_TEST1 | Not found | Name confirmed in Snowflake listings |

The ID, VAL1, VAL2, NOTE tables hold filler values. NOTE samples are "check", "tmp", "v2", "do not use" and blank [D10, D11, D12].

HUB_PA_STATUS samples hold PA_STATUS values SUBMITTED, DENIED and APPROVED for LACRIVIA and OCULON [D10]. ANALYST_XYZ_PULL mirrors RXT_WKLY with renamed columns [D10]. LACRIVIA_SHR_SCRATCH shows a share of about 0.167, which uses an all-products denominator [D8]. That reading is inferred from its TOT value of 4431.
