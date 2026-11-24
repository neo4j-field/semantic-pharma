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

## Schema and knowledge reference

- [Commercial warehouse tables](pharma-schema-commercial.md)
- [Fabric supply-chain tables](pharma-schema-supply.md)
- [Joins, business rules and knowledge-layer schema](pharma-schema-knowledge.md)
