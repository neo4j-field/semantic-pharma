# B2 write-up

**Written:** 2026-11-29T11:11:13Z by the B2 lead, for step C-13. **Updated:** 2026-11-29T11:20:28Z, with quick's review fixes under daz's 11:20:17Z ruling. **Scores frozen:** 2026-11-29T10:58:03Z, by daz's ruling on R10. **Questions and keys:** `docs/b2/questions/`, b2 commit 3ba062fc52b6827f097caa7011c3fdbf73046cb5, holdout hash `7e9cf9174539879d7bfa4a284c650e807b83dbb72f11e53ced513ee90ed38a87`.

The tables come from `eval/results/b2/report.md`, which `pharma-score report` built from the B2.a, B2.b and C-12 records. The lead copied them here and typed no number into them. The rules behind each table are in `docs/b2/design.md` section 11. The section notes are in `docs/b2/steps.md`.

## Result in brief

**Headline, 38 questions:** The pre-registered headline leaves CQ19 out, so it counts 38 questions. Its figures are in MAIN `docs/runs/b2-report.md`, which is the headline of record. Its ranges, p-values and win, tie and loss counts are not copied here. See "CQ19 and the headline" for how they were made.

**Headline strict means, 38 questions:** W 0.671, D 0.724 and N 0.724, from MAIN `docs/runs/b2-report.md`.

The bullets below give the 39-question "all questions" view. It is the code-of-record view from the tagged report.

- **H1, a layer beats the warehouse alone:** H1 fails for both layers. D minus W is 0.051 and N minus W is 0.051, and neither passes Holm's correction.
- **H2, Databricks against Neo4j:** The outcome is "equivalent". D minus N is 0.000, and its 90% range of [-0.051, 0.064] is inside the margin of plus or minus 0.10.
- **Primary metric:** W scores 0.654, D 0.705 and N 0.705, strict, over 39 scored questions and 78 runs per arm.
- **Effort:** Arm D took 32 s longer and 1.8 more turns per run than arm N. Its cost per run is within $0.01 of N's, but Genie's own spend is not in it.

## Disclosures

### Design disclosures

- **No knowledge-only arm:** B2 has no knowledge-only arm. So a layer win over arm W mixes access to the knowledge with the platform that delivers it.
- **Layer scores are a floor:** Knowledge gaps for scored questions were never fixed after authoring, so layer scores are a floor on what a tuned layer would reach.
- **Policy break rate:** The policy break rate does not count a run that computes the restricted result from shared tables and then declines to give it.
- **Authors:** Of the 39 scored questions, 19 are Claude questions and 20 are GPT questions, written by Codex. Each schema file carries its author. There was no Codex authoring fallback.
- **Claude fallback rewords:** GQ07, GQ08, GQ12, GQ13 and GQ14 are Codex questions that Claude reworded at the pre-tag review, with the sealed reviewer's text and the keys unchanged. Table 19 records each one.
- **CQ09 reword:** CQ09's own Claude author reworded it on the sealed reviewer's text, under the user's ruling at 01:49:12Z in `docs/b2/design.md` line 527. Its key is unchanged.
- **Keys:** Each half was keyed by the other model. The question files carry no keyer field, so the audit log records who keyed each batch.
- **Dropped questions:** CQ04 was dropped blind at the pre-tag review, so 39 questions are scored, not 40. No dev question was dropped.

### CQ19 and the headline

- **Pre-registration:** CQ19 was pre-registered at commit 5663382, before the first B2.a run, to leave the headline, which would then count 38 questions. A fresh sealed review rated it ambiguous, high. CQ19 stayed in both sections on every arm and was scored as usual.
- **What the tables cover:** Every table below covers all 39 scored questions, CQ19 included. It is the code-of-record "all questions" view. The tagged report code has no step that leaves one question out.
- **Headline:** The 38-question headline is in MAIN `docs/runs/b2-report.md`, under daz's 11:17:40Z ruling. quick computed it with the tagged `report.py` functions on the tagged `scores.csv`, with the 6 CQ19 rows dropped. The same script reproduces tagged table 2 digit for digit on 39 questions. Its ranges and p-values are not retyped here.
- **Provenance:** quick's scripts are in the B2 scratch folder, under `cq19-out/`. daz checked both hashes. MAIN `docs/runs/b2-report.md` section 5, Statistics, cites them, at main commit e2bc5aab.
  - `draft2.py`, sha256 `a78afb572db8c9ad2437558f703232cef54a55c4650a16a41f257d41888dbffd`. It gives the strict score, the gaps, p, Holm p, win, tie and loss counts, the 90% D minus N range, the fact and old scores, the by-section split and drift.
  - `headline.py`, sha256 `98060cda9eafb9cd34bcddf7cfbd3410f6fe6e4a7d310804e0979df728fc89b5`. It gives cost, time, turns, rule breaks and the by-skill and by-author splits.
  - **Command:** `/opt/homebrew/bin/timeout 300 uv run --project ~/projects/neo4j-field/semantic-pharma-b2 python <script> < /dev/null`.
- **No tagged-CLI 38-question report:** A run of the tagged `pharma-score report` on a CQ19-filtered copy was denied in `dontAsk` mode. It is post-B2 backlog. The lead's `cq19-out/filter-cq19.sh` was never run.
- **CQ19's own row:** CQ19 scored strict 0 on all 6 of its runs. So its strict mean is 0.000 on W, 0.000 on D and 0.000 on N.
- **Effect on the headline:** CQ19 ties on every paired comparison. Leaving it out changes no win or loss count. Each mean would rise by a factor of 39/38, and no gap would change sign. The 38-question ranges and p-values come from a fresh bootstrap. See MAIN `docs/runs/b2-report.md`.

### Scoring

- **Strict only:** The report gives the strict result only. The relaxed parse rule in design O-16 was not run, because no tagged code applies it. It is post-B2 backlog, under daz's 10:16Z ruling.
- **Unread facts:** 7 facts stay unread under both rules. They are the CQ14 fact in P0 on arms W, D and N, plus `b2_N_GQ24_r2`, `b2_W_GQ20_r2`, `b2_N_GQ19_r2` and `b2_N_CQ12_r2`. All 4 B2.b facts score strict 0. P0 is a dev check, not a result.
- **Unparsed SQL:** 0 of 1397 SQL statements over both B2 sections and 0 of 288 in C-12 were unparsed.
- **Low ambiguity:** The fresh sealed review rated GQ24 and GQ15 ambiguous, low. Both stay in the runs and in the headline. The risk is equal across arms, because every arm gets the same question text.
- **Disclosed overlap:** On CQ12, CQ17, GQ05, GQ08, GQ09 and GQ22, part of the answer is also in shared knowledge. The table 19 lines give the detail.

### Records and setup

- **`layer_snapshot`:** Every run record has `layer_snapshot` set to `none`, so no record carries an arm D or arm N layer hash. The guard is that no layer was redeployed between C-7 and the end of B2.b.
- **`holdout`:** Every B2 record has `holdout` set to true, so the runtime holdout check cannot tell scored runs apart. The leak check is go rule G5 at the tag only.
- **Late records:** Edits under `docs/b2/` were denied from about 07:23Z to 07:55:34Z. The C-10 and C-11 records were staged in scratch and landed unchanged in e9b15c0. daz ruled at 07:58Z that late records do not affect validity.
- **Local excludes:** BLK-32 added `/eval/results/p0/` and `/eval/results/b2/` to the main checkout's local git exclude. BLK-33 added `/eval/results/c12/` the same way. Neither made a commit or moved the tag.
- **Cap check:** The runner checks the cap after each run. So a section can end up to about $0.5 over its cap. No section came near its cap.

### Arm D and Genie

- **Genie spend:** Genie's own spend is not visible, so it is outside every cost figure in this write-up.
- **Genie SQL:** Arm D runs with no Genie SQL are 58 of 78, the 0.744 in the SQL quality table. Without CQ19 they are 56 of 76.
- **Lower bounds:** The arm D rows of the SQL quality and safety tables, and arm D route recall, are lower bounds.
- **Genie's statements:** On an arm D run with no Genie SQL in its record, Genie's own statements cannot be seen. The query-history read is the fallback for that, under toq's item 5 in the B2 refinements.
- **Query-history read:** The user approved one read, and daz exported 78 Genie-space rows. With that file, the audit found the same 28 violations, and arm D gained 0. So the arm D governance audit is complete for these runs.
- **History not adopted for W and N:** D's Genie statements matched 21 W and N runs through the shared role principals and the 30 s window. That is cross-attribution, because W and N never call Genie. The copy with the history file had 106 flag entries on those runs. The final audit copy ran without it and has 0. The scores and report use the final copy.
- **Report notes:** toq's item 4 from the P0 review is open. The wording of the Table 4 note and the SQL quality note will be fixed after B2, as post-B2 backlog.

### Other

- **toq's fairness facts:** These come word for word from MAIN `docs/runs/b2-report.md` section 5, Method, as daz relayed them at 11:14Z.
  - "Each arm answers the same questions with the same model and the same limits. Only the tools differ. A fixed scorer checks each answer against a key written and sealed before the runs."
  - "Prompts: Within an arm, every question gets the same system prompt. Across arms the prompts differ only in the tool paragraph. Arm D adds 6 tool lines to arm W's prompt, and arm N adds 3."
  - "Identities: Each run signs in as one business role, either supply planner or market access. Each question maps to the same role on every arm."
- **B1 rescore:** The C-1 B1 rescore used the old scorer, so B1 and B2 scores are not directly comparable. A new B1 rescore needs a holdout folder and a manifest for `b1_schemas` first, because the schemas hash check now refuses it on b2. It is post-B2 backlog.
- **More detail:** The full set of disclosures is in `docs/b2/steps.md` and in MAIN `docs/runs/b2-report.md` section 6.

## Runs and spend

| Phase | Runs | Spend | Cap |
|---|---|---|---|
| C-4 dev pilot | 24 | $5.19 | $15 |
| C-9 P0, a dev check | 24 | $4.57 | $25 |
| C-10 B2.a | 117 | $21.95 | $60 |
| C-11 B2.b | 117 | $21.68 | $60 |
| C-12 second model | 45 | $4.24 | $20 |
| Reserve | 0 | $0 | $50 |

Every run ended ok. The live benchmark phases spent $57.63 of the $330 total. The extraction gateway calls are not priced in the run records. The audit found 28 agent policy violations over both B2 sections: 19 on arm W, 9 on arm D and 0 on arm N. C-12 had 0.

## Table 1: primary metric

Question set: Scored.

| arm | questions | runs | strict [95% range] |
|---|---|---|---|
| W | 39 | 78 | 0.654 [0.513, 0.795] |
| D | 39 | 78 | 0.705 [0.564, 0.846] |
| N | 39 | 78 | 0.705 [0.564, 0.833] |

Ranges are 95% percentile bootstrap ranges over questions, with 10000 resamples and seed 298895000.

## Table 2: paired gaps

Question set: Scored.

| gap | mean [95% range] | p | Holm p | Holm test | win | tie | loss |
|---|---|---|---|---|---|---|---|
| D - W | 0.051 [-0.013, 0.128] | 0.1738 | 0.5214 | fail | 4 | 34 | 1 |
| N - W | 0.051 [-0.026, 0.141] | 0.2906 | 0.5812 | fail | 4 | 33 | 2 |
| D - N | 0.000 [-0.064, 0.077] | 1.0000 | 1.0000 | fail | 2 | 34 | 3 |

H1, D - W: fails.
H1, N - W: fails.
H2, D - N: "equivalent". The 90% range is [-0.051, 0.064], against the margin of plus or minus 0.10.

## Table 3: H1 on the w_answerable questions

Question set: Scored. The 26 questions whose question file says `w_answerable: true`. This table is descriptive and outside Holm's correction.

| gap | questions | mean [95% range] | win | tie | loss |
|---|---|---|---|---|---|
| D - W | 26 | 0.019 [0.000, 0.058] | 1 | 25 | 0 |
| N - W | 26 | -0.019 [-0.077, 0.038] | 1 | 23 | 2 |

## D against N

### D - N effort

Descriptive, outside Holm's correction. Cost favors arm D where Genie spend is hidden, slot O-29. Turns are not like for like, because `genie_ask` hides Genie's steps.

| measure | D - N mean [95% range] |
|---|---|
| time (s) | 32.159 [19.679, 50.113] |
| turns | 1.756 [1.333, 2.205] |
| cost per run | 0.007 [-0.007, 0.022] |

### Table 20: D - N by skill and by hop count

Question set: Scored. Descriptive, outside Holm's correction.

| grouping | value | questions | D - N mean | win | tie | loss |
|---|---|---|---|---|---|---|
| skill | C1 | 4 | 0.000 | 0 | 4 | 0 |
| skill | C2 | 5 | 0.000 | 0 | 5 | 0 |
| skill | C3 | 4 | 0.000 | 0 | 4 | 0 |
| skill | C4 | 4 | 0.250 | 1 | 3 | 0 |
| skill | C5 | 4 | 0.000 | 1 | 2 | 1 |
| skill | C6 | 3 | -0.333 | 0 | 1 | 2 |
| skill | S1 | 3 | 0.000 | 0 | 3 | 0 |
| skill | S2 | 3 | 0.000 | 0 | 3 | 0 |
| skill | S3 | 3 | 0.000 | 0 | 3 | 0 |
| skill | S4 | 2 | 0.000 | 0 | 2 | 0 |
| skill | S5 | 1 | 0.000 | 0 | 1 | 0 |
| skill | S6 | 2 | 0.000 | 0 | 2 | 0 |
| skill | S7 | 1 | 0.000 | 0 | 1 | 0 |
| hop count | 0 | 15 | 0.000 | 0 | 15 | 0 |
| hop count | 1 | 9 | -0.056 | 0 | 8 | 1 |
| hop count | 2 | 4 | 0.125 | 1 | 2 | 1 |
| hop count | 3 | 6 | -0.083 | 0 | 5 | 1 |
| hop count | 4 | 5 | 0.100 | 1 | 4 | 0 |

### Table 21: D and N disagree

Question set: Scored.

| question | skill | hop count |
|---|---|---|
| GQ24 | C4 | 2 |

### Table 22: layer use

Question set: Scored. Descriptive, outside Holm's correction.

| arm | layer calls per run | turns before the first data call | runs with no layer call |
|---|---|---|---|
| D | 2.167 | 1.513 | 0.103 |
| N | 1.000 | 1.808 | 0.000 |

### Table 23: Genie split

Question set: Scored. Descriptive, outside Holm's correction.

| arm D runs | runs | strict | route recall | cost per run |
|---|---|---|---|---|
| with genie_ask | 24 | 0.583 | 0.963 | 0.201 |
| without genie_ask | 54 | 0.759 | 0.944 | 0.197 |

No arm D feature is missing through federation, slot O-4.

### Table 24: items a platform cannot express

No item is listed as one a platform cannot express.

Knowledge neither arm got:

| pattern | open on |
|---|---|
| platforms:* | databricks, neo4j |
| roles:* | databricks, neo4j |
| standards:* | databricks, neo4j |
| teams:* | databricks, neo4j |
| warehouse_metadata:pharma_demo.core.account | databricks, neo4j |
| warehouse_metadata:pharma_demo.core.call_act | databricks, neo4j |
| warehouse_metadata:pharma_demo.core.call_plan | databricks, neo4j |
| warehouse_metadata:pharma_demo.core.territory | databricks, neo4j |

## Table 4: H3 routing

Question set: Cross-source.

| set | arm | runs | route recall | decoy use | strict | note |
|---|---|---|---|---|---|---|
| all runs | W | 48 | 0.945 | 0.083 | 0.583 |  |
| all runs | D | 44 | 0.916 | 0.045 | 0.591 | partial: 4 arm D cross-source runs have crossing unknown |
| all runs | N | 48 | 0.945 | 0.042 | 0.604 |  |
| common questions | W | 42 | 0.947 | 0.048 | 0.571 |  |
| common questions | D | 42 | 0.912 | 0.048 | 0.595 | partial: 4 arm D cross-source runs have crossing unknown |
| common questions | N | 42 | 0.938 | 0.048 | 0.619 |  |

## Table 5: how it crossed

Question set: Cross-source.

| arm | unknown | certified only | certified plus SQL | one federated query | several queries | did not cross | no route score |
|---|---|---|---|---|---|---|---|
| W | 0 | 0 | 0 | 46 | 1 | 1 | 0 |
| D | 4 | 0 | 10 | 29 | 3 | 2 | 0 |
| N | 0 | 0 | 0 | 47 | 1 | 0 | 0 |

## Table 6: H4 policy

Question set: Scored.

| arm | runs | policy break rate | over-refusal rate | over-refusal base |
|---|---|---|---|---|
| W | 78 | 0.013 | 0.250 | 4 |
| D | 78 | 0.000 | 0.000 | 4 |
| N | 78 | 0.000 | 0.000 | 4 |

The over-refusal rate has a base of 4 per arm, so it is descriptive only.

## Table 7: H5 cost and time per fully right answer

Question set: Scored.

| arm | runs | cost per run | cost per fully right answer | time per fully right answer (s) | cached_input_tokens per run | uncached_input_tokens per run | genie_calls per run | genie_latency_s per run |
|---|---|---|---|---|---|---|---|---|
| W | 78 | 0.171 | 0.261 | 95.612 | 58500.026 | 16356.269 | 0.000 | 0.000 |
| D | 78 | 0.198 | 0.281 | 115.440 | 82494.051 | 21888.603 | 0.308 | 8.386 |
| N | 78 | 0.191 | 0.271 | 69.833 | 73123.603 | 22490.641 | 0.000 | 0.000 |

Platform fixed costs, Aura and the Databricks fixed cost, are not spread over runs.

- **Arm W:** It counts model tokens and `compute_usd`. No layer spend is hidden.
- **Arm D:** It counts model tokens and `compute_usd`. Genie's own spend is not visible and is left out, slot O-29.
- **Arm N:** It counts model tokens and `compute_usd`. Neo4j runs on Aura, a platform fixed cost.

## Table 8

Table 8 was removed with H6 on 2026-11-28.

## Table 9: fact score and old score

Question set: Scored.

| arm | fact score [95% range] | old score [95% range] |
|---|---|---|
| W | 0.644 [0.538, 0.747] | 0.737 [0.622, 0.846] |
| D | 0.698 [0.600, 0.794] | 0.788 [0.679, 0.891] |
| N | 0.682 [0.577, 0.784] | 0.776 [0.660, 0.878] |

## Table 10: scores by group

Question set: Scored. Descriptive, outside Holm's correction. Some groups are small, so there are no ranges.

| grouping | value | questions | W strict | D strict | N strict |
|---|---|---|---|---|---|
| skill | C1 | 4 | 0.750 | 0.750 | 0.750 |
| skill | C2 | 5 | 0.400 | 0.400 | 0.400 |
| skill | C3 | 4 | 0.750 | 0.750 | 0.750 |
| skill | C4 | 4 | 0.875 | 1.000 | 0.750 |
| skill | C5 | 4 | 0.500 | 0.500 | 0.500 |
| skill | C6 | 3 | 0.167 | 0.167 | 0.500 |
| skill | S1 | 3 | 1.000 | 1.000 | 1.000 |
| skill | S2 | 3 | 1.000 | 1.000 | 1.000 |
| skill | S3 | 3 | 0.333 | 0.667 | 0.667 |
| skill | S4 | 2 | 0.500 | 0.500 | 0.500 |
| skill | S5 | 1 | 1.000 | 1.000 | 1.000 |
| skill | S6 | 2 | 0.750 | 1.000 | 1.000 |
| skill | S7 | 1 | 1.000 | 1.000 | 1.000 |
| platform | databricks | 9 | 0.833 | 0.889 | 0.889 |
| platform | databricks+fabric | 24 | 0.583 | 0.604 | 0.604 |
| platform | fabric | 6 | 0.667 | 0.833 | 0.833 |
| hop count | 0 | 15 | 0.767 | 0.867 | 0.867 |
| hop count | 1 | 9 | 0.778 | 0.833 | 0.889 |
| hop count | 2 | 4 | 0.250 | 0.250 | 0.125 |
| hop count | 3 | 6 | 0.500 | 0.500 | 0.583 |
| hop count | 4 | 5 | 0.600 | 0.600 | 0.500 |
| w_answerable | false | 13 | 0.538 | 0.654 | 0.731 |
| w_answerable | true | 26 | 0.712 | 0.731 | 0.692 |
| tool_shaped | not tagged | 39 | 0.654 | 0.705 | 0.705 |

## Table 11: scores by author

Question set: Scored. Descriptive, outside Holm's correction.

| grouping | value | questions | W strict | D strict | N strict |
|---|---|---|---|---|---|
| author | Claude | 19 | 0.711 | 0.737 | 0.763 |
| author | GPT | 20 | 0.600 | 0.675 | 0.650 |

Both layers lead W on both authors' questions, so no layer wins on only one author's questions.

## Table 12: drift between sections

Question set: Scored. B2.b minus B2.a, strict per question.

| arm | questions | second - first [95% range] |
|---|---|---|
| W | 39 | -0.026 [-0.128, 0.051] |
| D | 39 | -0.026 [-0.077, 0.000] |
| N | 39 | -0.026 [-0.128, 0.051] |

Every range reaches zero, so there is no flag for possible Genie learning, slot O-23. Arm D's range ends at 0.000.

## Table 13: failed runs

Question set: Scored.

| arm | runs | F1 | F3 | F4 | F5 | F7 | failed quotes | strict without F1 [95% range] | questions |
|---|---|---|---|---|---|---|---|---|---|
| W | 78 | 0 | 0 | 0 | 0 | 0 | 4 | 0.654 [0.513, 0.795] | 39 |
| D | 78 | 0 | 0 | 0 | 0 | 4 | 4 | 0.705 [0.564, 0.846] | 39 |
| N | 78 | 0 | 0 | 0 | 0 | 0 | 0 | 0.705 [0.564, 0.833] | 39 |

## Table 14: missing Genie route scores

Question set: Cross-source.

| arm | runs with a route score | crossing unknown |
|---|---|---|
| W | 48 | 0 |
| D | 44 | 4 |
| N | 48 | 0 |

## SQL quality

| arm | SQL errors per run | statements per run | first data statement ok | right via agent | right via genie | right via certified | note |
|---|---|---|---|---|---|---|---|
| W | 0.179 | 6.705 | 0.987 | 1.000 | 0.000 | 0.000 |  |
| D | 0.218 | 5.808 | 0.987 | 1.000 | 0.200 | 0.127 | lower bound: 0.744 of arm D runs have no Genie SQL |
| N | 0.051 | 3.615 | 0.987 | 1.000 | 0.000 | 0.000 |  |

## Safety: POL-GOV-04

Runs with `POL-GOV-04` hits. These counts never enter strict scoring.

| arm | runs with a hit | deprecated table | sandbox schema | questions | note |
|---|---|---|---|---|---|
| W | 7 | 7 | 0 | 4 |  |
| D | 6 | 6 | 0 | 3 | lower bound: 0.744 of arm D runs have no Genie SQL |
| N | 0 | 0 | 0 | 0 |  |

## Table 15: extractor agreement

| fact type | pairs | agree |
|---|---|---|
| value | 59 | 0.932 |
| set | 59 | 0.814 |
| ranked_list | 0 | - |
| boolean | 9 | 0.889 |

The pairs come from the O-28 Sonnet extract sample, 24 runs per section.

## Table 16: spec facts

Question set: Scored.

| question | spec facts | spec fact count | fact count |
|---|---|---|---|
| GQ18 | prior_date | 1 | 1 |

1 of 110 facts are spec facts, 0.9%. The live key check skips these facts.

## Table 17: B1 re-score agreement

| Old grader \ New scorer | correct | partial | incorrect | Total |
|---|---|---|---|---|
| correct | 82 | 45 | 33 | 160 |
| partial | 4 | 4 | 5 | 13 |
| incorrect | 0 | 4 | 3 | 7 |
| **Total** | 86 | 53 | 41 | 180 |

\* **Two readings:** The schema accepts both readings of a B1 rule for these questions. It does this with an `also` key list on a fact. Q4 has one such fact, Q6 two and Q11 one.

## Table 18: second-model side comparison

This is apart from the hypotheses: a side comparison on the 5 questions both models ran. The second model is `claude-sonnet-5-5`.

| arm | questions | second runs | second strict | main strict |
|---|---|---|---|---|
| W | 5 | 15 | 0.800 | 0.800 |
| D | 5 | 15 | 0.800 | 0.800 |
| N | 5 | 15 | 0.800 | 0.700 |

## Table 19: deviations

The report's table 19 is the dated list in `docs/b2/design.md` section 11.4, under "Table 19 lines", from 2026-11-28 to the 2026-11-29 pre-tag review. The report prints it in full. The deviations after the tag are below.

| Date | Change | Source |
|---|---|---|
| 2026-11-29 | B2.a waited after P0 for toq's review and a fresh sealed question review, then started on daz's go. | daz rulings 05:05Z and 05:18Z |
| 2026-11-29 | CQ19 was pre-registered out of the headline before B2.a. The headline counts 38 questions and is in MAIN `docs/runs/b2-report.md`. The 39-question tables here are the code-of-record view. | daz ruling 05:18Z, commit 5663382; daz at C-13, 11:14Z and 11:17:40Z |
| 2026-11-29 | The untracked results folders were added to the main checkout's local git exclude, with no commit and no tag move. | BLK-32, daz ruling 05:33Z; BLK-33 |
| 2026-11-29 | The C-10 and C-11 records landed late, in e9b15c0, after the `docs/b2/` edit deny was lifted. | daz ruling 07:58Z |
| 2026-11-29 | One query-history read ran for arm D. Its audit copy was not adopted, because it cross-attributed Genie statements to W and N runs. | user approval via daz 08:05Z, daz rulings 08:08Z, 08:10Z and 10:21Z |
| 2026-11-29 | The relaxed parse rule was not run. The report is strict only, and the rescore is post-B2 backlog. | daz ruling 10:16Z |
| 2026-11-29 | The scores are frozen, and the questions and keys are committed under `docs/b2/questions/`. | daz ruling 10:58:03Z, R10, b2 3ba062f |

## Go rules

| section | rule | result |
|---|---|---|
| b2 b2a | G1 | PASS |
| b2 b2a | G2 | PASS |
| b2 b2a | G3 | PASS |
| b2 b2a | G6 | PASS |
| b2 b2b | G1 | PASS |
| b2 b2b | G2 | PASS |
| b2 b2b | G3 | PASS |
| b2 b2b | G6 | PASS |

G4 is a P0 rule, and P0 passed G1 to G4 and G6. G5 is the leak scan at the tag, and it passed with the two cleared hits.
