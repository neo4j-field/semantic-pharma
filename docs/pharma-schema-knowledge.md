# Joins, business rules and knowledge-layer schema

[Dataset overview and source keys](pharma-schema.md)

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
