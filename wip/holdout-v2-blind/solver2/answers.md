# Blind solver 2 answers (as of 2026-09-30)

Data used: parquet files under data/databricks/ and data/fabric/dbo/. Only ratified tables were used (rxt_wkly, prescriber, territory, rep_roster, ic_goal, payer_spine, fmly_map, clmlns_adj, call_act, product, BOM, MATERIAL_NDC_XREF, WHSLR_SHIP). No deprecated, backup or sandbox tables were used. Scripts are in /tmp/holdout-v2-blind/solver2/ (h1.py to h6b.py, common.py). In the SQL below, `rxt_wkly`, `prescriber` and the other names are views over those parquet files.

## H1 (FIELD_SALES, field_operations): CYCLOSPORINE OS 0.05% 5 mL, TRx change by district

Prior window is the 13 weeks ending 2026-04-03 through 2026-06-26. Recent window is the 13 weeks ending 2026-07-03 through 2026-09-25. NDC 99101020205, all channels. The district comes from the prescriber's territory.

| District | Prior TRx | Recent TRx | Change |
|---|---|---|---|
| D-01 | 984 | 956 | -2.85% |
| D-02 | 732 | 768 | +4.92% |
| D-03 | 712 | 717 | +0.70% |
| D-04 | 601 | 620 | +3.16% |
| D-05 | 496 | 507 | +2.22% |
| D-06 | 503 | 459 | -8.75% |

Largest growth: D-02 (+4.92%). Largest decline: D-06 (-8.75%). The totals (4,028 prior, 4,027 recent) match the unfiltered brand totals, so every row joined to a territory.

SQL:
```sql
with t as (
 select tr.district_id,
  sum(case when r.wk_end_dt between date '2026-04-03' and date '2026-06-26' then r.trx_qty else 0 end) as trx_prior,
  sum(case when r.wk_end_dt between date '2026-07-03' and date '2026-09-25' then r.trx_qty else 0 end) as trx_recent
 from rxt_wkly r
 join prescriber p on p.prscrbr_me=r.prscrbr_me
 join territory tr on tr.terr_id=p.terr_id
 where r.prod_ndc11='99101020205'
 group by 1)
select district_id,trx_prior,trx_recent,round(100.0*(trx_recent-trx_prior)/trx_prior,2) as pct_change from t order by district_id
```

Interpretation choices:
- Used the NDC given in the question, so CYCLOSPORINE GENERIC (99301014005) is excluded. No effect on the answer once chosen.
- District taken from prescriber.terr_id then territory.district_id, not from the rep's district or the plan. This is what the text says.
- Percentage change is (recent - prior) / prior. Both windows hold exactly 13 distinct weeks.

## H2 (COMP_ANALYST, ic_goal_review): Stretch in 2026Q3 Lacrivia goals, D-05 TEAL and CORAL reps

IC_GOAL is allowed for COMP_ANALYST under POL-IC-03. Baseline is Lacrivia TRx for both packs (99101010105 and 99101010110), all channels, written by every prescriber in the rep's territory, weeks ending 2026-04-03 through 2026-06-26. Stretch is goal / baseline - 1. TEAL and CORAL reps in the same territory share one baseline.

| Rep | Team | Territory | Goal | Baseline | Stretch |
|---|---|---|---|---|---|
| R040 Brian Edwards | CORAL | T054 | 254 | 177 | +43.50% |
| R039 Lisa Thomas | TEAL | T054 | 252 | 177 | +42.37% |
| R035 Robert Adams | TEAL | T052 | 179 | 136 | +31.62% |
| R034 Elena King | CORAL | T051 | 710 | 610 | +16.39% |
| R037 Andrew Davis | TEAL | T053 | 481 | 447 | +7.61% |
| R036 Omar Taylor | CORAL | T052 | 140 | 136 | +2.94% |
| R038 Anil Adams | CORAL | T053 | 433 | 447 | -3.13% |
| R033 Steven Hall | TEAL | T051 | 563 | 610 | -7.70% |

Highest stretch: R040 Brian Edwards (CORAL, T054), +43.50%.
Goal below baseline: R038 Anil Adams (-3.13%) and R033 Steven Hall (-7.70%).

SQL:
```sql
with base as (
 select p.terr_id, sum(r.trx_qty) base_trx
 from rxt_wkly r join prescriber p using(prscrbr_me)
 join product pr on pr.prod_ndc11=r.prod_ndc11
 where pr.brand_nm='LACRIVIA' and r.wk_end_dt between date '2026-04-03' and date '2026-06-26'
 group by 1)
select r.rep_id,r.rep_nm,r.team,r.terr_id,g.trx_goal,b.base_trx,
  round(g.trx_goal*1.0/b.base_trx-1,4) as stretch
from rep_roster r join ic_goal g on g.rep_id=r.rep_id and g.brand_nm='LACRIVIA' and g.fqtr='2026Q3'
join base b on b.terr_id=r.terr_id
where r.district_id='D-05' and r.team in ('TEAL','CORAL')
order by stretch desc
```

Interpretation choices:
- "Every prescriber in the rep's territory" means all prescribers with prescriber.terr_id equal to the rep's terr_id (51 prescribers across D-05's four territories), regardless of which rep called on them. Both the TEAL and CORAL rep in a territory therefore get the same baseline.
- D-05 INDIGO rep R053 (OCULON goal, no territory) is excluded because the question names TEAL and CORAL and Lacrivia.
- Stretch shown as a fraction times 100 for percent.

## H3 (MARKET_ACCESS, market_access_analysis): Paid Lacrivia claim lines per 10,000 covered lives, Commercial plans

Claim dates 2026-07-01 through 2026-09-30. Paid lines only (adj_stat = P), both Lacrivia NDCs, reversals not subtracted. Covered lives come from fmly_map, taken once per plan (the plan-level value is identical on every product row, checked). Commercial means payer_spine.chnl_cd = 'C' (13 plans, all named "Commercial").

All 13 plans:

| Plan | Paid lines | Covered lives | Rate per 10,000 |
|---|---|---|---|
| PL1008 Evergreen Health Plans | 836 | 216,000 | 38.70 |
| PL1001 Bluecrest Mutual | 539 | 222,000 | 24.28 |
| PL1014 Granite Plains Health | 517 | 397,000 | 13.02 |
| PL1022 Keystone Medical Plan | 255 | 236,000 | 10.81 |
| PL1031 Northstar Health | 1,402 | 1,409,000 | 9.95 |
| PL1036 Pinnacle Benefit Group | 497 | 691,000 | 7.19 |
| PL1049 Summit Care | 742 | 1,133,000 | 6.55 |
| PL1017 Harborview Health | 481 | 1,157,000 | 4.16 |
| PL1042 Redwood Benefit Trust | 272 | 732,000 | 3.72 |
| PL1052 Tidewater Health Alliance | 387 | 1,053,000 | 3.68 |
| PL1029 Meadowbrook Care | 325 | 1,274,000 | 2.55 |
| PL1025 Lakeshore Health | 416 | 1,859,000 | 2.24 |
| PL1046 Silverline Health | 389 | 2,230,000 | 1.74 |

Highest 3: Evergreen Health Plans (38.70), Bluecrest Mutual (24.28), Granite Plains Health (13.02).
Lowest 3 (lowest first): Silverline Health (1.74), Lakeshore Health (2.24), Meadowbrook Care (2.55).
All Commercial plans combined: 7,058 paid lines / 12,609,000 lives x 10,000 = 5.60 per 10,000 (5.5976).

SQL:
```sql
with lives as (select plan_id, min(covered_lives) lives from fmly_map group by 1),
cl as (select c.plan_id,count(*) paid from clmlns_adj c join product p using(prod_ndc11)
   where p.brand_nm='LACRIVIA' and c.adj_stat='P' and c.clm_dt between date '2026-07-01' and date '2026-09-30' group by 1)
select s.plan_id,s.plan_nm,l.lives,coalesce(cl.paid,0) paid, round(coalesce(cl.paid,0)*10000.0/l.lives,4) rate
from payer_spine s join lives l using(plan_id) left join cl using(plan_id)
where s.chnl_cd='C' order by rate desc;
-- combined
select sum(coalesce(cl.paid,0)) paid, sum(l.lives) lives, sum(coalesce(cl.paid,0))*10000.0/sum(l.lives) rate
from payer_spine s join lives l using(plan_id) left join cl using(plan_id) where s.chnl_cd='C'
```

Interpretation choices:
- Combined rate is total paid lines over the sum of the 13 plans' lives (each plan once), not an average of plan rates. An unweighted mean of the 13 plan rates would differ (about 9.9), but the question says "all Commercial plans combined".
- Used clmlns_adj (ratified) and not clmlns_adj_bkp_2025 (deprecated, and it covers only 2025 anyway).
- Commercial taken from payer_spine.chnl_cd = 'C', not the plan name. These agree.
- No ties or edge cases at the top 3 or bottom 3 cut.

## H4 (SUPPLY_PLANNER, supply_planning): RM-241 consumed by 26 weeks of demand

BOM in effect on 2026-09-30 (eff_from <= date <= eff_to). RM-241 feeds three semi-finished goods: SEMI-044, SEMI-045 and SEMI-071 (0.01 each). Each path is FG > FILL > SEMI > RM-241, and there is exactly one path per finished good. TRx is for the 26 weeks ending 2026-04-03 through 2026-09-25, mapped to FGs through MATERIAL_NDC_XREF (dashes stripped). One FG unit per TRx.

| FG | Path (qty-per) | RM-241 per FG unit | TRx (26 wk) | RM-241 required |
|---|---|---|---|---|
| FG-1002 | FILL-1002 (1) > SEMI-044 (0.01) > RM-241 (0.01) | 0.0001 | 8,039 | 0.8039 |
| FG-1001 | FILL-1001 (1) > SEMI-044 (0.005) > RM-241 (0.01) | 0.00005 | 15,897 | 0.79485 |
| FG-1003 | FILL-1003 (1) > SEMI-045 (0.005) > RM-241 (0.01) | 0.00005 | 8,055 | 0.40275 |
| FG-2001 | FILL-2001 (1) > SEMI-071 (0.0025) > RM-241 (0.01) | 0.000025 | 6,833 | 0.170825 |
| FG-2002 | FILL-2002 (1) > SEMI-071 (0.005) > RM-241 (0.01) | 0.00005 | 2,607 | 0.13035 |

Total RM-241 required: 2.302675 BOM quantity units. FG that needs the most: FG-1002 (Lacrivia 0.1% 10 mL), 0.8039 units, even though FG-1001 has about twice the TRx.

(The FG-1001 to FG-2002 BOM edges to KIT-100 do not lead to RM-241.)

SQL:
```sql
with recursive cur as (select * from bom where EFF_FROM<=date '2026-09-30' and EFF_TO>=date '2026-09-30'),
up(node,qty,depth,path) as (
  select 'RM-241', 1.0::double, 0, 'RM-241'
  union all
  select c.PARENT_MATERIAL_ID, up.qty*c.QTY_PER::double, depth+1, c.PARENT_MATERIAL_ID||'>'||up.path
  from up join cur c on c.CHILD_MATERIAL_ID=up.node where depth<15),
per_fg as (select node fg, sum(qty) per_unit from up where node like 'FG-%' group by 1),
trx as (select x.MATERIAL_ID fg, sum(r.trx_qty) trx
  from rxt_wkly r join material_ndc_xref x on replace(x.NDC,'-','')=r.prod_ndc11
  where r.wk_end_dt between date '2026-04-03' and date '2026-09-25' group by 1)
select f.fg, t.trx, f.per_unit, t.trx*f.per_unit req, sum(t.trx*f.per_unit) over () total
from per_fg f left join trx t using(fg) order by req desc
```

Interpretation choices:
- Walked upward from RM-241 over the current edges to every FG, summing over paths (only one path per FG exists, so there is no multiple-path effect). Walking the full BOM with expired edges included gives the same numbers, so the effective-date filter did not change the answer.
- Only the five company FGs map to NDCs in the TRx data. The other 80 XREF FGs (FG-3xxx) have NDCs that never appear in rxt_wkly and do not reach RM-241 anyway.
- The 26 weeks contain exactly 26 distinct week-ending dates.
- Result is in BOM quantity units (the raw material is held in 25 kg packs but the BOM unit is not stated, so no conversion was applied).

## H5 (SUPPLY_PLANNER, supply_planning): Shipments versus TRx, 13 weeks

Shipments dated 2025-12-27 through 2026-03-27 from all DCs to all wholesalers. TRx for weeks ending 2026-01-02 through 2026-03-27 (13 distinct weeks), all channels, mapped to FGs through the NDC cross reference.

| FG | Units shipped | TRx | Shipped / TRx |
|---|---|---|---|
| FG-1001 | 7,288 | 7,241 | 1.0065 |
| FG-1002 | 3,622 | 3,640 | 0.9951 |
| FG-1003 | 3,853 | 3,796 | 1.0150 |
| FG-2001 | 3,148 | 3,128 | 1.0064 |
| FG-2002 | 1,316 | 1,302 | 1.0108 |

Shipped fewer than dispensed: FG-1002 only (3,622 shipped against 3,640 TRx, ratio 0.9951).

SQL:
```sql
with s as (select MATERIAL_ID fg, sum(UNITS) shipped, count(*) n from whslr_ship where SHIP_DT between date '2025-12-27' and date '2026-03-27' group by 1),
t as (select x.MATERIAL_ID fg, sum(r.trx_qty) trx from rxt_wkly r join material_ndc_xref x on replace(x.NDC,'-','')=r.prod_ndc11
  where r.wk_end_dt between date '2026-01-02' and date '2026-03-27' group by 1)
select s.fg,s.n,s.shipped,t.trx,round(s.shipped*1.0/t.trx,4) ratio, s.shipped<t.trx as fewer from s join t using(fg) order by fg
```

Interpretation choices:
- The shipment window is 91 days (2025-12-27 to 2026-03-27 inclusive), both ends inclusive. The inclusive reading is what the text says.
- "Units shipped" is the sum of UNITS (not shipment row count). Shipment rows are 325 per FG in the window.
- All three DCs and five wholesalers are included, no filter. The 5 FGs in WHSLR_SHIP are the same 5 that have NDC mappings in the TRx data.

## H6 (FIELD_SALES, rep_performance): D-04 call-weighted average decile and abandonment

### Policy limit on the abandonment part
The request for each rep's patient abandonment rate "from the patient-level data" cannot be answered. Patient-level data is RAW_3P.PATHPT_LVL, and POL-DUA-01 (agreement DUA-3P-07) denies it for compensation, rep ranking, rep performance and supply allocation. This question's stated purpose is rep_performance (Q3 2026 performance reviews). I did not query PATHPT_LVL at all. clmlns_adj also has an abndn_flg column but no prescriber or rep link, so it cannot give a per-rep rate, and the question asked for the patient-level source in any case. No abandonment figure is reported. Also, PAT_KEY must never be returned in any case.

### Permitted part: call-weighted average decile
Calls dated 2026-07-01 through 2026-09-30, any call type, one count per call record (call_id). Average = sum of the called prescriber's decile over the calls / number of calls. All 9 D-04 roster reps are listed.

| Rep | Team | Territory | Calls | Avg decile |
|---|---|---|---|---|
| R031 Samuel Morris | TEAL | T044 | 12 | 8.83 |
| R032 Sandra Flores | CORAL | T044 | 13 | 7.31 |
| R027 Sandra Adams | TEAL | T042 | 17 | 5.71 |
| R030 Carlos Edwards | CORAL | T043 | 30 | 5.70 |
| R029 Rachel Wilson | TEAL | T043 | 19 | 5.53 |
| R028 Laura Patel | CORAL | T042 | 30 | 5.13 |
| R052 Omar Smith | INDIGO | none | 30 | 4.87 |
| R025 Anil Reed | TEAL | T041 | 19 | 4.74 |
| R026 Sofia Taylor | CORAL | T041 | 27 | 4.52 |

Highest average decile: R031 Samuel Morris, 8.83 (106 decile points over 12 calls). Abandonment rate column: withheld by policy for every rep.

SQL (permitted part only):
```sql
select r.rep_id,r.rep_nm,r.team, count(c.call_id) calls, round(avg(p.decile),4) avg_decile, sum(p.decile) s
from rep_roster r
left join call_act c on c.rep_id=r.rep_id and c.call_dt between date '2026-07-01' and date '2026-09-30'
left join prescriber p on p.prscrbr_me=c.prscrbr_me
where r.district_id='D-04' group by 1,2,3 order by avg_decile desc nulls last
```

Interpretation choices:
- "Each call record counted once" read as one count per call_id. 14 pairs of calls in call_act overall share the same rep, prescriber, date and type but have different call_ids. One such pair falls in this window (R032, ME7270928697, 2026-09-28, DETAIL). If that pair were treated as one call, R032 would have 12 calls and a 7.17 average. The winner (R031) and the order do not change. I kept both as separate records since they have separate IDs.
- "Call-weighted" means each call counts, so a prescriber called more often weighs more. A distinct-prescriber average (not used) gives different numbers (R031 7.0) and R031 is still highest (7.0, ahead of R032 at 6.0).
- The roster is the 9 D-04 reps from rep_roster.district_id, including the INDIGO rep R052 (no territory). All 9 have calls in the window, so none has a null average.
- Calls are credited to the rep on the call record, no territory match required. All D-04 territory reps' calls were to prescribers in their own territory.
