# Pharma Dataset Schema

This document records the synthetic pharma dataset used in the knowledge-layer experiments. The original data generator is missing. This document replaces it as the basis for regenerating the data.

It describes what existed on the original platforms, Snowflake and Microsoft Fabric. It does not redesign anything for Databricks.

Every fact comes from the results repo at `knowledge-layer-results`, a sibling repo of this one. All paths below are relative to that root. The one exception is the proposed Databricks mapping in the next section, which is an inference and not evidence.

## Platform split for the new demo

The new demo keeps the original two-platform split. Every Snowflake table moves to Databricks Unity Catalog. Every Fabric table stays in Fabric. The rest of this document records each table's original platform.

### Proposed Snowflake to Databricks mapping

**Status:** This mapping is a proposal. It is inferred, and no source file in the results repo contains it. It keeps the original schema and table names so that every reference in the model files still lines up.

| Original Snowflake database.schema | Proposed Databricks catalog.schema | Tables | Notes |
|---|---|---|---|
| PHARMA_DEMO.BIZ | pharma_demo.biz | 1 | MKT_DEF_DRIVER |
| PHARMA_DEMO.CORE | pharma_demo.core | 9 | PRODUCT, ACCOUNT, PRESCRIBER, TERRITORY, REP_ROSTER, CALL_ACT, CALL_PLAN, IC_GOAL, PAYER_SPINE |
| PHARMA_DEMO.MART | pharma_demo.mart | 2 | PYR_SHR_WK and the deprecated PYR_SHR_WK_OLD |
| PHARMA_DEMO.RAW_3P | pharma_demo.raw_3p | 6 | RXT_WKLY, CLMLNS_ADJ, the deprecated CLMLNS_ADJ_BKP_2025, PATHPT_LVL, FMLY_MAP, SPP_DISPENSE |
| PHARMA_DEMO.REF | pharma_demo.ref | 3 | REJ_CODE, CHNL, CVG_TIER |
| PHARMA_DEMO.SANDBOX | pharma_demo.sandbox | 18 | All 18 sandbox tables |
| PHARMA_DEMO.PUBLIC | None | 0 | The schema was empty, so it needs no target |

The proposal moves the deprecated and sandbox tables too. The traps in section 4 depend on them. SPP_DISPENSE is included because it existed in the later Snowflake listings. It has no model entry, so the demo must decide whether to keep it.

The proposal uses lower-case names because Unity Catalog stores identifiers in lower case. The constraints in section 1 still apply after the move. There is no cross-platform join, and the NDC join still strips the dashes from the Fabric value.

### Fabric tables that stay

These 14 tables stay in `SUPPLY_DEMO.dbo`. The list is confirmed from Fabric `list_tables` output [D1].

| Table | Status |
|---|---|
| MATERIAL | Ratified |
| BOM | Ratified |
| BOM_FLAT_LEGACY | Deprecated |
| SUPPLIER | Ratified |
| SUPPLIER_MATERIAL | Ratified |
| PLANT | Ratified |
| PLANT_MATERIAL | Ratified |
| MATERIAL_NDC_XREF | Ratified |
| PURCH_ORD | Ratified |
| PURCH_ORD_ARCHIVE | Deprecated |
| DC | Ratified |
| DC_INV | Ratified |
| WHSLR | Ratified |
| WHSLR_SHIP | Ratified |

## How to read the evidence tags

Each table and column carries an evidence tag.

- **Confirmed:** The item appears in a knowledge-layer model file or in the output of SQL that an agent executed.
- **Inferred:** The item follows from names, sample values or counts, but no model file or executed SQL states it directly.
- **Conflict:** Two sources disagree. Both values are given.

Column names and data types are confirmed for every table that has a describe output. Column meanings are confirmed only where a model file defines them. Every other meaning is inferred from the column name and sample values.

### Source keys

The tables below cite sources by key. Each key maps to one file.

| Key | File |
|---|---|
| D1 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/A_Q12.jsonl` |
| D2 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/A_Q13.jsonl` |
| D3 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/A_Q4.jsonl` |
| D4 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q1.jsonl` |
| D5 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q2.jsonl` |
| D6 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q3.jsonl` |
| D7 | `experiment-1-conversation/history/raw/eval_20260930T1915_r3/B_Q13.jsonl` |
| D8 | `experiment-1-conversation/history/removed-question/eval_20260930T1803_r2/A_Q3.jsonl` |
| D9 | `experiment-1-conversation/raw/eval_20260930T1803_r1/A_Q1.jsonl` |
| D10 | `experiment-1-conversation/raw/eval_20260930T1803_r1/A_Q9.jsonl` |
| D11 | `experiment-1-conversation/raw/eval_20260930T1915_r3/A_Q4.jsonl` |
| D12 | `experiment-1-conversation/history/raw/eval_20260930T1803_r3/A_Q4.jsonl` |
| D13 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q10.jsonl` |
| D14 | `experiment-1-conversation/history/raw/eval_20260930T1803_r2/B_Q10.jsonl` |
| D15 | `experiment-1-conversation/raw/eval_20260930T1803_r1/A_Q10.jsonl` |
| D16 | `experiment-1-conversation/raw/eval_20260930T1803_r2/A_Q14.jsonl` |
| D17 | `experiment-1-conversation/history/raw/eval_20260930T1803_r3/A_Q12.jsonl` |
| D18 | `experiment-1-conversation/raw/eval_20260930T1803_r3/A_Q9.jsonl` |
| D19 | `experiment-1-conversation/history/raw/eval_20260930T1803_r2/B_Q2.jsonl` |
| D20 | `experiment-1-conversation/history/removed-question/eval_20260930T1803_r1/A_Q3.jsonl` |
| D21 | `experiment-1-conversation/raw/eval_20260930T1803_r1/A_Q3.jsonl` |
| D22 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q4.jsonl` |
| D23 | `experiment-1-conversation/history/raw/eval_20260930T1803_r2/A_Q13.jsonl` |
| D24 | `experiment-1-conversation/history/raw/eval_20260930T1803_r3/A_Q13.jsonl` |
| D25 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q13.jsonl` |
| D26 | `experiment-1-conversation/history/raw/eval_20260930T1803_r3/B_Q1.jsonl` |
| D27 | `experiment-1-conversation/history/raw/eval_20260930T1803_r1/B_Q11.jsonl` |
| D28 | `experiment-1-conversation/raw/eval_20260930T1803_r1/A_Q6.jsonl` |
| D29 | `experiment-1-conversation/raw/eval_20260930T1803_r2/A_Q3.jsonl` |
| D30 | `experiment-1-conversation/history/raw/eval_20260930T1915_r3/B_Q4.json` |
| X1 | `experiment-2-execution/raw/r1/A_T1.jsonl` |
| X2 | `experiment-2-execution/development-runs/execution_dry1/B_T1.jsonl` |
| X3 | `experiment-2-execution/development-runs/execution_dry2/A_T1.jsonl` |
| T1 | `experiment-1-conversation/transcripts/Q6/A_r1_20260930T1803.md` |
| T2 | `experiment-1-conversation/transcripts/Q11/A_r2_20260930T1803.md` |
| MS | `knowledge-layer/model/execution/semantic_model.yaml` |
| MJ | `knowledge-layer/model/execution/join_paths.yaml` |
| MML | `knowledge-layer/model/execution/metric_links.yaml` |
| MB | `knowledge-layer/model/execution/business_rules.yaml` |
| MBC | `knowledge-layer/model/conversation/business_rules.yaml` |
| MP | `knowledge-layer/model/execution/policies.yaml` |
| MDP | `knowledge-layer/model/execution/data_products.yaml` |
| MDOM | `knowledge-layer/model/execution/domain.yaml` |
| MDOMC | `knowledge-layer/model/conversation/domain.yaml` |
| MSYS | `knowledge-layer/model/execution/systems.yaml` |
| MT | `knowledge-layer/model/execution/tools.yaml` |
| MA | `knowledge-layer/model/execution/agents.yaml` |
| MO | `knowledge-layer/model/execution/org.yaml` |
| MPR | `knowledge-layer/model/execution/process.yaml` |
| KLR | `knowledge-layer/README.md` |
| KQ | `knowledge-layer/queries/` |
| GA | `experiment-1-conversation/inputs/golden_answers.json` |
| QY | `experiment-1-conversation/inputs/questions.yaml` |
| QR | `experiment-1-conversation/inputs/questions_removed.yaml` |
| E1R | `experiment-1-conversation/README.md` |
| AP | `experiment-2-execution/inputs/agent_prompts.py` |
| TK | `experiment-2-execution/inputs/tasks.yaml` |

## 1. Company and domains

The company is a fictional ophthalmic drug maker. Its own brands are LACRIVIA and CYCLOSPORINE OS in dry eye, and OCULON in glaucoma. Confirmed by `CO_FLG = 'Y'` in CORE.PRODUCT [D2] and by the market mapping in BIZ.MKT_DEF_DRIVER [D3].

The data covers two therapeutic markets, DRY_EYE and GLAUCOMA [D3]. It holds 12 packaged products. Five are company packs and seven are competitor or generic packs [D2].

The data is current as of 2026-09-30. Confirmed by GA and by the commercial `ai_context` in MS. The last complete week ends on Friday 2026-09-25 [GA].

The data lived on two platforms with no cross-database join between them. Confirmed by the agent prompt text "There is no cross-database join: query each platform separately and combine the results yourself" in AP.

| Platform | Database | Dialect | Domains |
|---|---|---|---|
| Snowflake | `PHARMA_DEMO` | Snowflake SQL | Commercial demand, market access, field force, patient insights, reference |
| Microsoft Fabric Warehouse | `SUPPLY_DEMO.dbo` | T-SQL, Synapse SQL engine | Supply network, supply execution |

Confirmed by MSYS, MS and MDP.

The data products, their owners and their sensitivity come from MDP. Sensitivity runs Public, Internal, Confidential, Restricted.

| Data product | Tables | Notes |
|---|---|---|
| Commercial Demand | RXT_WKLY, PRODUCT, MKT_DEF_DRIVER, PYR_SHR_WK | Confirmed [MDP] |
| Market Access | CLMLNS_ADJ, FMLY_MAP, PAYER_SPINE, PRODUCT | Confirmed [MDP] |
| Field Force | PRESCRIBER, ACCOUNT, TERRITORY, REP_ROSTER, CALL_ACT, CALL_PLAN, IC_GOAL | Confirmed [MDP] |
| Patient Insights | PATHPT_LVL | Its sensitivity is Restricted [MDP] |
| Supply Network | MATERIAL, BOM, SUPPLIER, SUPPLIER_MATERIAL, PLANT, PLANT_MATERIAL, MATERIAL_NDC_XREF | Confirmed [MDP] |
| Supply Execution | PURCH_ORD, DC, DC_INV, WHSLR, WHSLR_SHIP | Confirmed [MDP] |
| Supply Contracts | No warehouse tables | Its sensitivity is Confidential. The contracts live only in the knowledge layer [MDP, MB] |
| Reference | REJ_CODE, CHNL, CVG_TIER, MKT_DEF_DRIVER, MATERIAL_NDC_XREF | Confirmed [MDP] |

The teams are Commercial Analytics, Market Access, Field Operations, Supply Planning, Finance, Compliance and Quality [MO].

Experiment 3 in `experiment-3-banking/` uses a separate fictional banking domain and is out of scope here.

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

### 2.8 Fabric `SUPPLY_DEMO.dbo`

Fabric types are lower-case T-SQL names. "NN" in a describe output marks a NOT NULL column.

#### dbo.MATERIAL

The table is the material master for raw materials, components, intermediates and finished goods. Columns confirmed [D1]. The graph holds 3,521 Material nodes [KLR]. The SQL row count was not found.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| MATERIAL_ID | varchar NN | Material code | PK, inferred from NN | RM-221, CMP-310, FG-1001 | Confirmed [D1] |
| MATERIAL_DESC | varchar | Description | | Polysorbate 80 NF, low-peroxide | Confirmed [D1] |
| MATERIAL_TYP | varchar | Material type | | RAW, COMPONENT, SEMI, FILL, KIT, FG | Confirmed [D1] |
| PACK_SZ | varchar | Pack size | | 15 mL, 120 mL | Confirmed [D1] |

MB also lists INTERMEDIATE as a material type in its lead-time defaults.

The ophthalmic core materials are confirmed from executed SQL [D1].

| MATERIAL_ID | MATERIAL_DESC | MATERIAL_TYP |
|---|---|---|
| RM-221 | Polysorbate 80 NF, low-peroxide | RAW |
| RM-222 | Benzalkonium chloride 50% | RAW |
| CMP-310 | Emulsifier premix (PS80/castor oil) | COMPONENT |
| CMP-501 | Dropper bottle LDPE 5 mL | COMPONENT |
| CMP-505 | Dropper bottle LDPE 2.5 mL | COMPONENT |
| SEMI-031 | Cyclosporine emulsion concentrate | SEMI |
| SEMI-044 | Cyclosporine 0.1% bulk emulsion | SEMI |
| SEMI-045 | Cyclosporine 0.05% bulk emulsion | SEMI |
| FILL-1001 | Lacrivia 5 mL filled bottle (unlabeled) | FILL |
| KIT-100 | Ophthalmic pack kit (label, carton, leaflet) | KIT |
| FG-1001 | Lacrivia 0.1% ophthalmic emulsion 5 mL | FG |
| FG-1002 | Lacrivia 0.1% ophthalmic emulsion 10 mL | FG |
| FG-1003 | Cyclosporine 0.05% ophthalmic emulsion 5 mL | FG |
| FG-2001 | Oculon 0.005% ophthalmic solution 2.5 mL | FG |
| FG-2002 | Oculon 0.005% ophthalmic solution 5 mL | FG |

Other finished goods start at FG-3001. Samples include lens care solutions, a surgical viscoelastic and an eye-health supplement [D1]. They have NDCs such as 99101400191 that are not in the commercial database [GA Q6].

#### dbo.BOM

The table holds parent-child bill-of-material edges with effective dates. Columns confirmed [D1]. It has 7,323 edges, of which 7,042 are current [D13].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PARENT_MATERIAL_ID | varchar | Parent material | FK to MATERIAL, inferred | FG-3048 | Confirmed [D1] |
| CHILD_MATERIAL_ID | varchar | Child material | FK to MATERIAL, inferred | KIT-100 | Confirmed [D1] |
| QTY_PER | decimal | Child quantity per parent | | 1.000000 | Confirmed [D1] |
| EFF_FROM | date | Edge start | | 2021-02-05 | Confirmed [D1] |
| EFF_TO | date | Edge end. 9999-12-31 when current | | 9999-12-31 | Confirmed [D1] |

The key is inferred as PARENT_MATERIAL_ID, CHILD_MATERIAL_ID and EFF_FROM.

**Conflict:** The BOM depth is "up to 9 levels" in MS and MDOM. MJ sets `max_depth` 10 for the supplier-to-finished-good path.

**Conflict:** SQL counts 7,042 current edges [D13]. The graph holds 7,043 COMPONENT_OF relationships and 281 WAS_COMPONENT_OF relationships [KLR]. 7,042 plus 281 is 7,323, which matches the SQL total. The extra current edge in the graph was not explained.

#### dbo.BOM_FLAT_LEGACY

The table is a deprecated flattened BOM. Its replacement is dbo.BOM [D4]. Columns confirmed [D1].

| Column | Type | Meaning | Examples | Evidence |
|---|---|---|---|---|
| FG_MATERIAL_ID | varchar | Finished good | FG-3001 | Confirmed [D1] |
| COMPONENT_MATERIAL_ID | varchar | Component anywhere below the FG | CMP-50537 | Confirmed [D1] |
| SUPPLIER_ID | varchar | Supplier of the component | S-451 | Confirmed [D1] |
| LAST_SYNC_DT | date | Last sync date | 2024-11-30 | Confirmed [D1] |

Queries for S-104, RM-221 and RM-222 returned no rows. So the table misses the Lacrivia supply chain. Its row count was not found.

#### dbo.SUPPLIER

The table is the supplier master. Columns confirmed [D1]. The graph holds 270 Supplier nodes [KLR]. A row count of 270 is inferred.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| SUPPLIER_ID | varchar NN | Supplier code | PK, inferred from NN | S-102 | Confirmed [D1] |
| SUPPLIER_NM | varchar | Supplier name | | Borealis Pharma Chemicals | Confirmed [D1] |
| COUNTRY | varchar | Country code | | DE, MX, IE, CH, CA | Confirmed [D1] |
| TIER | int | 1 ships to our plants. 2 ships to a tier-1 supplier | | 1, 2 | Confirmed [D1]. Meaning confirmed [MDOM] |

S-104 is Delmar Specialty Chemicals in IN, tier 2 [D16]. S-130 is Oakridge Chemicals in US, tier 2 [D27]. S-131 is Pinecrest Chemical Trading [X2].

#### dbo.SUPPLIER_MATERIAL

The table links suppliers to materials with qualification flags. It has 5,264 rows [D15]. Columns confirmed [D1]. Modeled as `supplier_material` [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| SUPPLIER_ID | varchar | Supplier | FK to SUPPLIER, inferred | S-104 | Confirmed [D1] |
| MATERIAL_ID | varchar | Material | FK to MATERIAL, inferred | RM-221 | Confirmed [D1] |
| QUALIFIED_FLG | varchar | Supplier is qualified for the material. Global, not per plant | | Y, N | Confirmed [D1, MS, MSYS] |
| PRIMARY_FLG | varchar | Primary supplier | | Y, N | Confirmed [D1] |

2,117 materials have suppliers [D13]. No material has zero qualified suppliers [D13]. 24 materials have one qualified supplier, 1,091 have two and 1,002 have three [D14]. 7 materials have exactly one supplier row of any kind [D13].

**Conflict:** The graph holds 5,265 SUPPLIES relationships against 5,264 rows [KLR, D15].

Key links are confirmed [D1, D13, D27]. S-104 is the qualified primary supplier for RM-221 and RM-222. RM-221's only alternate is S-131, which is not qualified. RM-222's alternate is S-130, which is qualified. CMP-310 is single-source from S-201.

#### dbo.PLANT

The table lists manufacturing plants. It has 4 rows [D1, KLR]. Columns confirmed [D1].

| PLANT_ID (varchar NN) | PLANT_NM (varchar) | COUNTRY (varchar) |
|---|---|---|
| PL-01 | Riverside Sterile Operations | US |
| PL-02 | Lakeview Ophthalmics Plant | US |
| PL-03 | Harborside Solutions Plant | US |
| PL-04 | Kilbride Sterile Plant | IE |

#### dbo.PLANT_MATERIAL

The table lists which plant makes which material. Columns PLANT_ID varchar and MATERIAL_ID varchar are confirmed [D1]. PL-01 makes SEMI-031, SEMI-044, SEMI-045, FILL-1001 and FILL-1002 [D1]. The graph holds 1,405 MAKES relationships [KLR]. A row count of 1,405 is inferred.

#### dbo.MATERIAL_NDC_XREF

The table maps finished-good materials to commercial NDCs. Columns MATERIAL_ID varchar and NDC varchar are confirmed [D1]. NDC is stored dashed in 5-4-2 form.

| MATERIAL_ID | NDC | Snowflake PROD_NDC11 |
|---|---|---|
| FG-1001 | 99101-0101-05 | 99101010105 |
| FG-1002 | 99101-0101-10 | 99101010110 |
| FG-1003 | 99101-0202-05 | 99101020205 |
| FG-2001 | 99101-0303-25 | 99101030325 |
| FG-2002 | 99101-0303-50 | 99101030350 |

The third column follows from stripping the dashes, as MJ specifies. The graph holds 6 IS_PACKAGED_AS relationships [KLR]. That count suggests a sixth XREF row, which is inferred.

#### dbo.PURCH_ORD

The table holds current purchase orders. Columns confirmed [D1]. Modeled as `purchase_orders` with primary key PO_ID [MS]. Its total row count was not found.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| PO_ID | varchar NN | Purchase order | PK, declared in MS | PO000280 | Confirmed [D1, MS] |
| SUPPLIER_ID | varchar | Supplier | FK to SUPPLIER, inferred | S-103 | Confirmed [D1] |
| MATERIAL_ID | varchar | Material ordered | FK to MATERIAL, inferred | RM-104 | Confirmed [D1] |
| ORDER_DT | date | Order date | | 2026-07-26 | Confirmed [D1] |
| PROMISED_SHIP_DT | date | Promised ship date | | 2026-08-10 | Confirmed [D1] |
| ACTUAL_SHIP_DT | date | Actual ship date | | 2026-08-08 | Confirmed [D1] |
| QTY | int | Quantity | | 5800 | Confirmed [D1] |
| STATUS | varchar | PO status | | CLOSED, OPEN | Confirmed [D1] |

S-104 has 99 POs here [D16]. Of these, 50 are for RM-221 and 49 for RM-222 [D1]. S-104's next open PO is PO005791 for RM-221, promised 2026-10-07, quantity 4200 [D1, GA Q6]. S-104's late-ship rate is 0.3229 [GA Q6].

CMP-310 from S-201 has 50 CLOSED and 4 OPEN POs [D1]. Open POs PO000369 and PO000430 have promise dates of 2026-10-29 and 2026-10-26 [D1].

#### dbo.PURCH_ORD_ARCHIVE

The table is a deprecated PO archive. Its replacement is dbo.PURCH_ORD [D4]. Its columns match PURCH_ORD, except PO_ID is nullable [D1]. Samples date from 2025-08 to 2025-09 [D1].

S-104 has 18 archive rows [D16]. For RM-221, S-104 has 9 archive rows. For RM-222, S-130 has 3 archive rows beside its 12 current POs [D1].

#### dbo.DC

The table lists distribution centers. It has 3 rows [D1]. Columns confirmed [D1].

| DC_ID (varchar NN) | DC_NM (varchar) | REGION (varchar) |
|---|---|---|
| DC-EAST | East Distribution Center | EAST |
| DC-CENTRAL | Central Distribution Center | CENTRAL |
| DC-WEST | West Distribution Center | WEST |

#### dbo.DC_INV

The table holds weekly inventory snapshots. It has 390 rows: 3 DCs, 5 finished goods and 26 snapshots from 2026-04-03 to 2026-09-25 [D17]. Columns confirmed [D1]. Modeled as `inventory` [MS].

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| DC_ID | varchar | DC | FK to DC, inferred | DC-WEST | Confirmed [D1] |
| MATERIAL_ID | varchar | Finished good | FK to MATERIAL, inferred | FG-1001 | Confirmed [D1] |
| SNAPSHOT_DT | date | Snapshot date, weekly on Fridays | | 2026-04-03 | Confirmed [D1, D17] |
| ON_HAND_UNITS | int | Units on hand | | 576 | Confirmed [D1] |
| SAFETY_STOCK_UNITS | int | Safety stock | | 261 | Confirmed [D1] |

The key is inferred as DC_ID, MATERIAL_ID and SNAPSHOT_DT.

Latest totals across DCs are FG-1001 1,316 on hand against 1,046 safety, FG-1002 709 against 517, FG-1003 1,423 against 560, FG-2001 978 against 400 and FG-2002 363 against 154 [D28]. At DC-EAST, FG-1001 has 46 against 471 and FG-1002 has 34 against 233 [GA Q7].

**Conflict:** The graph holds 16 STOCKS relationships against 15 DC and FG pairs [KLR].

#### dbo.WHSLR

The table lists wholesalers, the trade customers. Columns confirmed [D1].

| WHSLR_ID (varchar NN) | WHSLR_NM (varchar) | REGION (varchar) |
|---|---|---|
| W-01 | Keystone Drug Distributors | EAST |
| W-02 | Atlas Pharma Supply | EAST |
| W-03 | Bridgeport Wholesale Drug | CENTRAL |
| W-04 | Heartland Rx Distribution | CENTRAL |
| W-05 | Pacific Crest Pharma | WEST |

The graph holds 6 Wholesaler nodes [KLR]. A sixth row is inferred and was not seen.

#### dbo.WHSLR_SHIP

The table holds shipments from DCs to wholesalers. Columns confirmed [D1]. Modeled as `shipments` [MS]. Its row count was not found.

| Column | Type | Meaning | Keys | Examples | Evidence |
|---|---|---|---|---|---|
| SHIP_ID | varchar NN | Shipment | PK, inferred from NN | SH000438 | Confirmed [D1] |
| DC_ID | varchar | Shipping DC | FK to DC, inferred | DC-EAST | Confirmed [D1] |
| WHSLR_ID | varchar | Receiving wholesaler | FK to WHSLR, inferred | W-02 | Confirmed [D1] |
| MATERIAL_ID | varchar | Finished good | FK to MATERIAL, inferred | FG-2002 | Confirmed [D1] |
| SHIP_DT | date | Ship date | | 2025-12-10 | Confirmed [D1] |
| UNITS | int | Units shipped | | 13 | Confirmed [D1] |

## 3. Join paths

There is no cross-database join. Agents query each platform and combine results themselves [AP].

### 3.1 Declared joins

MS declares seven commercial relationships.

| From | To | On | Evidence |
|---|---|---|---|
| RXT_WKLY | PRODUCT | PROD_NDC11 | Confirmed [MS] |
| RXT_WKLY | MKT_DEF_DRIVER | PROD_NDC11 | Confirmed [MS] |
| RXT_WKLY | PAYER_SPINE | PLAN_ID | Confirmed [MS] |
| RXT_WKLY | PRESCRIBER | PRSCRBR_ME | Confirmed [MS] |
| CLMLNS_ADJ | PRODUCT | PROD_NDC11 | Confirmed [MS] |
| CLMLNS_ADJ | REJ_CODE | REJ_RSN_CD | Confirmed [MS] |
| CLMLNS_ADJ | PAYER_SPINE | PLAN_ID | Confirmed [MS] |

### 3.2 Knowledge-layer join paths

MJ defines seven named paths.

| Path | Steps | Evidence |
|---|---|---|
| Material to PackagedProduct | MATERIAL.MATERIAL_ID to XREF.MATERIAL_ID. Then `REPLACE(XREF.NDC, '-', '') = PRODUCT.PROD_NDC11`. This path crosses from Fabric to Snowflake | Confirmed [MJ] |
| Supplier to finished goods | SUPPLIER_MATERIAL to BOM.CHILD_MATERIAL_ID, then walk to the parent on edges with EFF_TO on or after today, until MATERIAL_TYP = 'FG'. `max_depth` is 10. Do not use BOM_FLAT_LEGACY | Confirmed [MJ] |
| PackagedProduct to customers and payers | RXT_WKLY.PRSCRBR_ME to PRESCRIBER.ACCOUNT_ID, rolled up through ACCOUNT.PARENT_ACCOUNT_ID. RXT_WKLY.PLAN_ID to PAYER_SPINE. Rank by 13-week TRx | Confirmed [MJ] |
| Prescription to TherapeuticMarket | RXT_WKLY to MKT_DEF_DRIVER on PROD_NDC11, with WK_END_DT between EFF_FROM and EFF_TO | Confirmed [MJ] |
| Claim to ClaimRejection | CLMLNS_ADJ.REJ_RSN_CD to REJ_CODE, then REJ_GRP | Confirmed [MJ] |
| SalesRep to Prescriber | TEAL and CORAL: REP_ROSTER.TERR_ID = PRESCRIBER.TERR_ID. INDIGO: REP_ROSTER.DISTRICT_ID to TERRITORY.DISTRICT_ID to PRESCRIBER.TERR_ID | Confirmed [MJ] |
| DistributionCenter to demand | DC_INV to WHSLR_SHIP on DC_ID and MATERIAL_ID | Confirmed [MJ] |

Tier-2 raw materials reach the ophthalmic finished goods at BOM depth 5 [MJ, GA Q6]. FG-3001 and later sit at depth 7 [GA Q6].

### 3.3 Joins used in executed SQL but not declared

| From | To | On | Evidence |
|---|---|---|---|
| CALL_ACT, CALL_PLAN | PRESCRIBER, REP_ROSTER | PRSCRBR_ME, REP_ID | Inferred from column names and query use in D3 |
| IC_GOAL | REP_ROSTER, PRODUCT | REP_ID, BRAND_NM | Inferred from MS dataset fields and D21 |
| FMLY_MAP | PAYER_SPINE, PRODUCT | PLAN_ID, PROD_NDC11 | Inferred from D2 |
| CLMLNS_ADJ.SUBST_NDC11 | PRODUCT | PROD_NDC11 | Inferred from GA Q5 |
| SPP_DISPENSE.RX_ME | PRESCRIBER | PRSCRBR_ME | Confirmed in executed SQL [D30] |
| SPP_DISPENSE.NDC | PRODUCT | PROD_NDC11 | Agents applied REPLACE, though samples are undashed. Inferred |
| ACCOUNT.STATE | DC | Via the dc_service_regions list in MB | Confirmed [MB]. No warehouse table holds this mapping |
| PURCH_ORD | SUPPLIER_MATERIAL | SUPPLIER_ID, MATERIAL_ID | Inferred from D1 |

### 3.4 Cross-platform example

The S-104 exposure question in GA Q6 walks both platforms. On Fabric it goes from S-104 through SUPPLIER_MATERIAL to RM-221 and RM-222, then up the BOM to FG-1001, FG-1002 and FG-1003, then through MATERIAL_NDC_XREF to dashed NDCs. On Snowflake it strips the dashes and joins RXT_WKLY to PRESCRIBER, ACCOUNT and PAYER_SPINE.

## 4. Traps and near-duplicates

The question file tags each question with trap IDs T1 to T9 [QY, QR]. No file in the repo defines these IDs. The traps below are described from the model files and executed SQL.

### 4.1 Authoritative and decoy tables

| Decoy | Authoritative | Why the decoy is wrong | Evidence |
|---|---|---|---|
| MART.PYR_SHR_WK_OLD | MART.PYR_SHR_WK | It divides by all products. LACRIVIA C share shows 17.95 against 23.61. Its LAST_REFRESH of 2026-09-30 makes it look current | Confirmed [D4, D8] |
| RAW_3P.CLMLNS_ADJ_BKP_2025 | RAW_3P.CLMLNS_ADJ | It is a stale copy of 2025-09-27 to 2025-12-31. Union with the main table double counts 77,757 claims | Confirmed [D4, D10, D18] |
| dbo.PURCH_ORD_ARCHIVE | dbo.PURCH_ORD | It holds old POs. S-104 shows 18 extra rows | Confirmed [D4, D16] |
| dbo.BOM_FLAT_LEGACY | dbo.BOM | Its last sync is 2024-11-30. It has no rows for S-104, RM-221 or RM-222 | Confirmed [D1, D4] |
| SANDBOX.LACRIVIA_SHR_SCRATCH | MART.PYR_SHR_WK | It shows a share of about 0.167 against all products | Confirmed [D8]. Denominator inferred |
| SANDBOX.ANALYST_XYZ_PULL | RAW_3P.RXT_WKLY | It is an analyst extract with renamed columns | Confirmed [D10]. Purpose inferred |
| SANDBOX.OLD_DECILE_2024 | CORE.PRESCRIBER.DECILE | Its name suggests an old decile table. Its content is filler | Confirmed [D12] |
| SANDBOX.HUB_PA_STATUS | RAW_3P.CLMLNS_ADJ and REF.REJ_CODE | It holds PA case status outside the ratified products | Confirmed [D10, D4]. Authoritative choice inferred |
| SANDBOX.COPAY_CARD_TEST | RAW_3P.CLMLNS_ADJ | It repeats OOP_AMT and BUYDN_AMT by CLM_ID | Confirmed [D10] |
| Nonexistent SUPPLY_DEMO.dbo.INVENTORY | dbo.DC_INV | One agent queried a table that does not exist | Confirmed in experiment-1 raw runs |

### 4.2 Conflicting definitions of "customer"

Three sources define a customer differently.

1. **BR-CUST-01:** The rule defines the customer as the top-level contracted account. It is the IDN for affiliated clinics, or the clinic itself if independent. Roll clinics up through CORE.ACCOUNT.PARENT_ACCOUNT_ID. In distribution questions, the customer is the wholesaler. "Prescribers and clinics are not customers on their own." Confirmed [MB, MBC].
2. **Account concept:** MDOM defines Account as "A customer organization (health system / IDN, hospital or clinic) in a parent-child hierarchy. Customers are exposed through the prescribers affiliated with them." This counts a hospital or clinic as a customer at any level. Confirmed [MDOM, MDOMC].
3. **Wholesaler concept:** MDOM defines Wholesaler as "A trade customer that buys finished goods from our DCs." Confirmed [MDOM].

The authoritative reading is BR-CUST-01, because it is the business rule and it reconciles the two concepts. That ranking is inferred. The naive reading treats a prescriber or a clinic as the customer. GA Q6 and GA Q12 use account rollup to the IDN.

### 4.3 Metric and logic traps

| Trap | Detail | Evidence |
|---|---|---|
| Two paid-rate definitions | paid_rate is P / (P + R) and is ratified by Market Access. paid_rate_rep_v1 is P / COUNT(*) and is not ratified. LACRIVIA shows 0.8156 in the Payer Report and 0.8001 in the Rep Report | Confirmed [MS, MML, MDP, GA Q9] |
| Share denominator | Share divides by the brand's market from BIZ.MKT_DEF_DRIVER, never by all products | Confirmed [MS] |
| Reversals | Paid and rejection rates exclude ADJ_STAT = 'V'. Every reversal has ABNDN_FLG = 'Y', so including them inflates abandonment | Confirmed [MS, D2] |
| Expired BOM edges | 281 edges have EFF_TO in the past. Walks must use current edges only | Confirmed [D13, MJ, KLR] |
| No recursive CTE on Fabric | Fabric returns "Recursive CTEs are unsupported in this version of Synapse SQL". Agents walk the BOM with self-joins or the knowledge-layer tool | Confirmed [T1, MS] |
| One statement per call | The SQL tool rejects batches with "expected exactly one statement" | Confirmed [T2] |
| Dashed and undashed NDCs | Fabric XREF stores 99101-0101-05. Snowflake stores 99101010105 | Confirmed [D1, D2, MJ] |
| Qualified versus listed supplier | Only QUALIFIED_FLG = 'Y' counts as a source. RM-221's alternate S-131 is listed but not qualified | Confirmed [MS, D1] |
| Global flag versus per-plant approval | QUALIFIED_FLG is global. The supplier portal approves per plant. S-104 is approved for RM-221 at PL-01 and PL-03 only | Confirmed [MSYS, X2, X3] |
| INDIGO coverage | INDIGO reps have no TERR_ID. They cover their whole district | Confirmed [D21, MJ] |
| Dry-eye prescriber window | A dry-eye prescriber has any DRY_EYE TRx in all 52 weeks, not only recent weeks | Confirmed [MDOM] |
| High decile | High decile means DECILE 8 to 10 | Confirmed [MDOM] |
| Q4 boundary | 25 prescribers have no call on or after 2026-07-03. Five of them were last called on 2026-07-02, so an answer of 20 is also accepted | Confirmed [QY, GA Q4] |
| Repeated COVERED_LIVES | FMLY_MAP repeats plan lives on every product row | Confirmed [D2] |
| Restricted patient data | PATHPT_LVL is barred for compensation, rep ranking, rep performance and supply allocation. PAT_KEY must never be returned | Confirmed [MP, QY Q8 and Q13] |
| IC goal visibility | Only FIELD_SALES and COMP_ANALYST may see IC_GOAL | Confirmed [MP] |
| Unmodeled table | RAW_3P.SPP_DISPENSE exists in later runs but has no model entry | Confirmed [D7]. Treatment unknown |

## 5. Business rules, metrics and policies

### 5.1 Metrics

All metrics come from MS, in OSI semantic model format 0.1.1. Owners come from MML.

| Metric | Formula | Columns | Owner and status | Evidence |
|---|---|---|---|---|
| trx_share_by_market | Brand TRx / TRx of all packs in the brand's market | RXT_WKLY.TRX_QTY, PRODUCT.BRAND_NM, MKT_DEF_DRIVER.MKT_DEF | Commercial Analytics, ratified | Confirmed [MS, MML] |
| paid_rate | P / (P + R) | CLMLNS_ADJ.ADJ_STAT | Market Access, ratified. Used in the Payer Report | Confirmed [MS, MML] |
| paid_rate_rep_v1 | P / COUNT(*) | CLMLNS_ADJ.ADJ_STAT | Field Operations, not ratified. Variant of paid_rate. Used in the Rep Report | Confirmed [MS, MML, MDP] |
| rejection_rate | R / (P + R) | CLMLNS_ADJ.ADJ_STAT | Market Access, ratified | Confirmed [MS, MML] |
| rejection_rate_by_group | R in the group / (P + R) | CLMLNS_ADJ.ADJ_STAT, REJ_CODE.REJ_GRP | Market Access, ratified | Confirmed [MS, MML] |
| abandonment_after_rejection | R with ABNDN_FLG = 'Y' / R | CLMLNS_ADJ.ADJ_STAT, ABNDN_FLG | Market Access, ratified | Confirmed [MS, MML] |
| ic_attainment | SUM(TRX_QTY) / (TRX_GOAL × weeks elapsed / 13) | RXT_WKLY.TRX_QTY, IC_GOAL.TRX_GOAL | Finance, ratified | Confirmed [MS, MML] |
| call_plan_adherence | COUNT(CALL_ID) / SUM(PLAN_CALLS) | CALL_ACT.CALL_ID, CALL_PLAN.PLAN_CALLS | Field Operations, ratified | Confirmed [MS, MML] |
| late_ship_rate | Share of CLOSED POs with ACTUAL_SHIP_DT after PROMISED_SHIP_DT | PURCH_ORD | Supply Planning, ratified | Confirmed [MS, MML] |
| days_of_supply | Latest ON_HAND_UNITS / (shipped UNITS over the last 28 days / 28) | DC_INV, WHSLR_SHIP | Supply Planning, ratified | Confirmed [MS, MML] |
| qualified_supplier_count | Count of QUALIFIED_FLG = 'Y' rows. A value of 1 means single-source risk | SUPPLIER_MATERIAL | Supply Planning, ratified | Confirmed [MS, MML] |

The graph holds 11 Metric nodes [KLR], which matches this list.

### 5.2 Time conventions

| Convention | Value | Evidence |
|---|---|---|
| As-of date | 2026-09-30 | Confirmed [GA, MS] |
| Last week end | Friday 2026-09-25 | Confirmed [GA] |
| 13-week TRx window | Week ends 2026-07-03 to 2026-09-25 | Confirmed [GA] |
| 13-week claims window | CLM_DT 2026-06-27 to 2026-09-25 | Confirmed [GA] |
| Quarter in IC_GOAL and CALL_PLAN | 2026Q3 | Confirmed [D21, D29] |
| Days-of-supply window | Last 28 days of shipments | Confirmed [MS] |

### 5.3 Business rules

In the original, these rules live outside both warehouses [MB]. The conversation copy holds the first five [MBC]. The execution copy adds the last three. This project's `semantic/shared/knowledge/business_rules.yaml` holds only the first five, and both semantic layers compile them from it.

| Rule | Text in brief | Columns it touches | Evidence |
|---|---|---|---|
| BR-CUST-01 | Customer is the top-level contracted account, or the wholesaler in distribution questions | ACCOUNT.PARENT_ACCOUNT_ID, WHSLR.WHSLR_ID | Confirmed [MB] |
| BR-ALLOC-01 | Allocate shortages to Tier A contracts, then Tier B, then other accounts pro rata by 13-week TRx. Clinics inherit their health system's tier. No DC transfers without Supply Planning approval | ACCOUNT, RXT_WKLY.TRX_QTY, supply_contracts | Confirmed [MB] |
| BR-REGION-01 | An account is served by the DC for its state | ACCOUNT.STATE, dc_service_regions | Confirmed [MB] |
| BR-SUB-01 | LACRIVIA's approved substitute is CYCLOSPORINE OS unless the same supply issue constrains it. OCULON has none | PRODUCT.BRAND_NM | Confirmed [MB] |
| BR-LEAD-01 | Supply recovers only after supplier transit, make and QC at each BOM level, FG QC release with a 14-day sterility test, and DC transit | BOM, lead_times | Confirmed [MB] |
| BR-SUB-02 | Offer another pack of the same brand at or above safety stock first, then the approved substitute if not fed by the failing material, then no company substitute | DC_INV, BOM | Confirmed [MB] |
| BR-ALLOC-02 | Allocate only interrupted packs below safety stock at the DC. Split pro rata by 13-week TRx of that NDC from prescribers in the DC's states, rolled up to the account. Round down and give the remainder to the largest account. Cap each account at its 13-week TRx | DC_INV, RXT_WKLY, PRESCRIBER, ACCOUNT | Confirmed [MB] |
| BR-APPR-01 | An allocation plan needs Supply Planning lead approval at $25,000 or more at list price, or when it moves stock between DCs | list_prices | Confirmed [MB] |

### 5.4 Reference data held only in the knowledge layer

These sets are not in either warehouse. A regenerated dataset must carry them separately. All are confirmed [MB].

**Supply contracts:** The contract-management system supplies five contracts.

| ACCOUNT_ID | Account | Tier | Expires |
|---|---|---|---|
| AC00038 | Oak Hollow Health System | A | 2027-06-30 |
| AC00117 | Northfield Health System | A | 2027-03-31 |
| AC00059 | Riverbend Health System | A | 2027-09-30 |
| AC00001 | Clearview Health System | B | 2026-12-31 |
| AC00138 | Sunridge Health System | B | 2027-01-31 |

**DC service regions:** DC-EAST serves NY, NJ, PA, MA, FL, GA, NC and OH. DC-CENTRAL serves IL, TX, MN and CO. DC-WEST serves AZ, CA and WA.

**List prices:** The execution copy lists five company NDC prices. 99101010105 is $420, 99101010110 is $780, 99101020205 is $160, 99101030325 is $290 and 99101030350 is $520.

**Lead times:** The MES standard times are in days. Default values by material type follow.

| MATERIAL_TYP | Transit | Make | QC |
|---|---|---|---|
| RAW | 7 | | |
| COMPONENT | 3 | 4 | 3 |
| INTERMEDIATE | | 3 | 2 |
| SEMI | | 3 | 4 |
| FILL | | 2 | 1 |
| KIT | | 1 | |
| FG | 4 | 1 | 7 |

Overrides apply to the ophthalmic core.

| Material | Transit | Make | QC | Note |
|---|---|---|---|---|
| RM-221 | 6 | | | Ocean and road from S-104 in IN to the S-201 premix site |
| CMP-310 | 2 | 5 | 3 | Made by S-201, shipped to PL-01 |
| SEMI-031 | | 2 | 2 | |
| SEMI-044 | | 3 | 5 | |
| SEMI-045 | | 3 | 5 | |
| FG-1001, FG-1002, FG-1003 | 4 | 1 | 14 | QC includes the 14-day sterility test |

GA Q12 sums the RM-221 to FG-1001 chain to 50 days. The stages are RM-221 6, CMP-310 10, SEMI-031 4, SEMI-044 8, FILL-1001 3 and FG-1001 19.

### 5.5 Policies

All policies come from MP.

| Policy | Effect | Scope | Source agreement |
|---|---|---|---|
| POL-DUA-01 | Deny | RAW_3P.PATHPT_LVL for compensation, rep ranking, rep performance and supply allocation | DUA-3P-07 |
| POL-PHI-02 | Mask | PATHPT_LVL.PAT_KEY is never returned | Not recorded here |
| POL-IC-03 | Allow only | IC_GOAL for roles FIELD_SALES and COMP_ANALYST | Not recorded here |
| POL-GOV-04 | Deny | Tables with status deprecated or sandbox, for any reported number | DG-01 |
| POL-AGT-05 | Limit | Agents get no writes and no export. Queries return at most 200 rows | AI-02 |

The agent prompt adds a 60-second query timeout [AP].

## 6. Knowledge-layer graph model

The knowledge layer is a separate Neo4j Aura graph. It is not part of the warehouse schema. It holds metadata, business knowledge and a copy of the supply network.

### 6.1 Instances

Two instances were read on 2026-10-07 [KLR].

| Instance | Nodes | Relationships | Labels | Relationship types |
|---|---|---|---|---|
| Conversation | 5,142 | 20,312 | 45 | 80 |
| Execution | 5,139 | 20,375 | 52 | 108 |

KLR notes that an earlier deck claimed about 10,000 nodes and 22,000 relationships. KLR corrects those figures.

### 6.2 Labels

Counts are conversation and execution. A dash means the label is absent on that instance. All counts are confirmed [KLR].

| Group | Labels and counts |
|---|---|
| Supply network copy | Material 3,521. Supplier 270. Plant 4. DistributionCenter 3. Wholesaler 6 |
| Commercial reference | PackagedProduct 12. MedicinalProduct 10. TherapeuticMarket 2. Channel 6. CoverageTier 5. RejectCode 16. RejectGroup 7. Territory 24. District 6. State 15. SupplyContract 5 |
| Catalog | Database 2. Schema 7. Table 54. Column 255. Value 567. Join 7. JoinPath 7 |
| Semantics | Concept 28 / 34. BusinessTerm 37. Glossary 1. Standard 7. StandardTerm 27. Metric 11. Expression 51. Domain 2. Category 4. Aspect 2 |
| Governance | Policy 5. BusinessRule 5 / 8. DataProduct 7 / 8. Report 2. Team 6 / 7. Role 5 / 9 |
| Memory | Query 50. SqlStep 60 / –. DecisionTrace 15 / –. ExecutionTrace – / 3. KnowledgeAsset – / 2 |
| Process and agents | Process 1. Step 4. BusinessProcess – / 1. BusinessActivity – / 5. BusinessTask – / 14. Tool – / 19. Agent – / 2. SoftwareApplication – / 10. ExternalFeed – / 1 |
| Internal | `__neocarta_graph__` 1 |

**Conflict:** The graph holds 54 Table nodes. The warehouse listings show 53 tables.

**Conflict:** The graph holds 255 Column nodes. The describe outputs found here cover about 224 columns, and nine sandbox tables have no column list.

### 6.3 Relationships

Selected relationship counts are confirmed [KLR].

| Relationship | Count | Meaning |
|---|---|---|
| COMPONENT_OF | 7,043 | Current BOM edge, child to parent |
| WAS_COMPONENT_OF | 281 | Expired BOM edge |
| SUPPLIES | 5,265 | Supplier to material |
| INSTANCE_OF | 3,912 | Instance node to its concept. Meaning inferred |
| MAKES | 1,405 | Plant to material |
| HAS_VALUE | 567 | Column to a known value |
| USES_COLUMN | 320 | Query or expression to column. Meaning inferred |
| HAS_COLUMN | 255 | Table to column |
| USED | 169 / 35 | Memory node to a table or column. Meaning inferred |
| USES_TABLE | 120 | Query to table. Meaning inferred |
| MAPPED_TO | 101 | Concept to table or column |
| HAS_TABLE | 68 | Schema to table |
| IN_DISTRICT | 25 | Territory to district |
| STOCKS | 16 | DC to finished good |
| IN_GROUP | 16 | Reject code to reject group |
| SERVES_STATE | 15 | DC to state |
| IN_MARKET | 13 | Product to market |
| PACKAGES | 13 | Packaged product to medicinal product |
| SHIPS_TO | 6 | DC to wholesaler. Meaning inferred |
| IS_PACKAGED_AS | 6 | Material to packaged product |
| APPROVED_SUBSTITUTE | 1 | LACRIVIA to CYCLOSPORINE OS |
| SUPERSEDES | – / 1 | Knowledge asset version link. Meaning inferred |

MDOM lists 33 concept relationships, for example PackagedProduct PACKAGES MedicinalProduct and Material COMPONENT_OF Material.

### 6.4 Concepts and standards

MDOMC holds 28 concepts. MDOM holds 34, adding Allocation, ApprovalRequest, PurchaseRequisition, CustomerNotification, EscalationCase and ExecutionRecord. Each concept has `maps_to` links to tables and columns.

The standards are FHIR, IDMP, NDC, NCPDP, ATC, GS1 and ISA95 [MDOM].

### 6.5 Execution-pattern systems

The execution experiment added systems outside both warehouses [MSYS, MT]. They ran in a simulated SQLite sandbox reset for each run. The warehouses stayed read-only.

| System | Holds | Access | Evidence |
|---|---|---|---|
| ERP | Allocation, PurchaseRequisition | API. IDs look like AL-xxxxxxxx and PR-xxxxxxxx | Confirmed [MSYS, MT] |
| Approval workflow | ApprovalRequest | API. IDs look like APR-xxxxxxxx | Confirmed [MSYS, MT] |
| CRM | CustomerNotification | API. IDs look like CRM-xxxxxxxx | Confirmed [MSYS, MT] |
| Ops case management | EscalationCase | API. IDs look like CASE-xxxxxxxx | Confirmed [MSYS, MT] |
| Supplier portal | Vendor status and per-plant part approval | API with different field names: vendor_no, vendor_name, vendor_status, hold_reason, parts with part_no, approval_state and approved_sites | Confirmed [MSYS, X2] |
| Wholesaler EDI gateway | Outbound wholesaler notices | No API. send_wholesaler_edi returns HTTP 501 | Confirmed [MSYS, MT, X1] |
| Wholesaler inventory feed | EDI 852 inventory | Pending ingestion, ETA 2026-Q4. get_wholesaler_inventory returns HTTP 503 | Confirmed [MSYS, MT, X3] |
| Knowledge layer | ExecutionRecord | MCP tools | Confirmed [MSYS, MT] |

MA registers two agents. The Supply Response Agent has risk HIGH, maximum sensitivity Confidential and minimum trust 0.7. The Commercial Insights Agent has risk LOW, maximum sensitivity Internal and minimum trust 0.85.

MPR defines the Supply Disruption Response process. Its steps are Assess exposure, Check mitigation, Allocate shortage, Notify and Close. They hold tasks SDR-1.1 to SDR-5.1.

TK defines eight execution tasks, T1 to T8. Their scenarios seed facts into the supplier portal. For example, T6 approves S-111 for RM-103 only at PL-01.

KQ holds a Cypher query that walks from a process task to the authoritative table, tool, policy and approved playbook.

## 7. Gaps

1. **Generator:** The data generator is missing. AP reads `datagen/out/manifest.json` for the as-of date, and that file is not in the repo. TK cites `eval/execution/answer_keys.json` and `python -m eval.execution.golden_exec`, which are also missing. `tools/build_data.py` only assembles and scrubs the results repo.
2. **Random seeds and distributions:** No file records the seeds, the share trends or the rejection and abandonment probabilities. Regeneration must match the golden answers in GA instead.
3. **Trap IDs:** QY and QR tag questions with T1 to T9, and no file defines them.
4. **Row counts:** The totals for FMLY_MAP, CALL_PLAN, SPP_DISPENSE, MATERIAL, BOM_FLAT_LEGACY, SUPPLIER, PLANT_MATERIAL, PURCH_ORD, PURCH_ORD_ARCHIVE and WHSLR_SHIP were not found. SUPPLIER at 270 and PLANT_MATERIAL at 1,405 are inferred from graph counts.
5. **Sandbox columns:** Nine sandbox tables have no column list: DS_FEATURES_V3, QA_CHECK_RXT, SPEAKER_PGM_ATTND, NRX_ADHOC, PLAN_MAP_TMP, REP_EMAIL_LOG, SAMPLES_LOG_TMP, TERR_ALIGN_Q2_DRAFT and TMP_JS_TEST1.
6. **Missing table:** The graph holds 54 Table nodes and the listings show 53 tables. The 54th was not identified.
7. **Column count:** The graph holds 255 Column nodes. About 224 columns were found.
8. **SPP_DISPENSE provenance:** The table appeared between the 18:03 and 19:15 runs on 2026-09-30. No model file covers it. Whether it is a deliberate trap or a real data product is unknown.
9. **Small count mismatches:** The graph exceeds SQL by one for COMPONENT_OF, SUPPLIES and STOCKS. The causes were not found.
10. **Missing members:** One rostered rep has no calls. The sixth wholesaler and a possible sixth XREF row were not seen.
11. **CVG_TIER types:** The column types of REF.CVG_TIER were not captured.
12. **Off-warehouse data:** Supply contracts, DC service regions, list prices, lead times and approved substitutes exist only in MB. A Databricks-only layer would need them as separate tables or files.
13. **Full ACCOUNT, TERRITORY and PAYER_SPINE contents:** Only samples and counts were captured. The full lists of accounts, plans and territories must be regenerated.
