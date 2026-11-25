# Fabric supply-chain schema

[Dataset overview and source keys](pharma-schema.md)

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
