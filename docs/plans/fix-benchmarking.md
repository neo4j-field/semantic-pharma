# Fix the benchmark: B2 proposal

**Status:** This is revision 4, written on 2026-11-27 while B1 waits to run. Section 12 records every operator decision. It is not yet approved. The operator gives one approval, described in section 11, and then the work runs to the end of B2 with no more questions. `docs/plans/fix-benchmarking-plan.md` gives the phases and the session setup. Section 14 lists what changed from revisions 1, 2 and 3.

## 1. Summary

B1 asks 20 questions that were copied from experiment 1. Experiment 1 was built to show off one knowledge graph. Its questions, traps and check rules were never designed as a fair benchmark. The port kept that design, then spent most of its effort on process and code that keeps many agent sessions honest. The result is about 38,800 lines of source and 45,700 lines of tests for a benchmark that asks 20 questions three ways.

B2 starts from the two questions the benchmark must answer:

1. **Layer against warehouse:** Does a semantic layer guide an agent to the right source, and across the sources, better than the warehouse alone?
2. **Databricks against Neo4j:** How does the Databricks semantic layer in arm D compare with the Neo4j semantic layer in arm N? B2 compares how well each one guides the agent and how differently each one guides it. Both layers compile from the same knowledge files, so this compares how each platform delivers the same knowledge.

- **Cross-source core:** 24 of the 40 scored questions need both Databricks and Fabric. The layers must guide the agent on which source holds each fact, which copy is the system of record and how to cross from one source to the other.
- **One execution path:** Every arm sends SQL to Unity Catalog, which reads Fabric through the `supply_demo` foreign catalog. The arms differ only in the guidance their layer gives. The Neo4j graph holds metadata only and no source rows.
- **Questions:** B2 asks 40 new questions, 32 scored as eval and 8 as a sealed holdout, plus 8 keyed dev questions. Each one fills a cell of a design matrix. An author who has not seen the layer code writes them, and a second agent checks each key on its own.
- **Arms:** B2 keeps the three arms W, D and N. Each arm uses one shared prompt template. A test checks that the base tools give every arm the same output.
- **Pilot:** A dev pilot before the freeze checks for a ceiling, measures the spread of per-question gaps and checks the turn limit.
- **Freeze:** Everything is set up first: the questions, keys, data, layers and deploys. Then one tag freezes it all, and nothing changes after the tag.
- **Runs:** One P0 tests the frozen setup on dev questions. Then two sections, B2.a and B2.b, each run all 40 questions once on every arm. Each section ends with its own report, so the operator can watch the results grow.
- **Scoring:** Code scores the numbers and the route each run took. An LLM only pulls the facts out of each answer, without seeing the key. A test suite proves the scorer before any scored run.
- **Statistics:** The design, metrics and hypotheses are fixed before the tag. B1 and the pilot supply the variance for a power check.
- **Code:** One Python runner replaces the bash run scripts, phase gates and one-off tools. The target is about half of today's source and a third of today's tests.
- **Process:** One lead session, short-lived builders in worktrees, a fresh reviewer per commit and CI as the gate. Spend caps live in code. The operator approves once.
- **Parallel with B1:** All build work runs offline in a separate worktree while B1 runs. Live steps wait until B1 ends.

## 2. What is wrong with the benchmark design

These problems come from the question set and the scoring, not from the code. Each one would survive a perfect rewrite of the code.

### 2.1 The questions were written to show off one layer

- **Origin:** The 14 eval questions come from experiment 1, where the same people wrote the questions and built the graph. The anchors, such as S-104, RM-221, DC-EAST and D-03, were picked because the graph handled them well.
- **Layer-only facts:** Q9, Q12 and Q14 are tagged `KL-only`. Their answers depend on facts that exist only in the layers, such as report definitions, allocation rules and a seeded prior decision. Arm W cannot answer them at any skill level. They test access to a fact, not help with meaning. B1 mixes them into one mean with the other questions.
- **Undefined traps:** Every question carries trap IDs T1 to T9. In experiment 1, the data generator marks T2, T3, T4, T6, T7 and T9 with `# TRAP` comments. T1, T5 and T8 were never defined. The port dropped those comments, so in B1 no file defines any of them, as `docs/pharma-schema-knowledge.md` section 4 says. So nobody can say which skill each question tests, or whether the set covers the skills evenly.
- **Uneven coverage:** Eight of 14 questions touch only Databricks. Four need both platforms. Governance has 2 refusal questions and no question that tests whether an agent refuses too much.
- **No design matrix:** The set was never planned against a list of skills, platforms and difficulty levels. Gaps were found after the build, as `docs/plans/after-b1-plan.md` item 8 shows.

### 2.2 The check rules grew from observed answers

- **Several right answers:** Q4 accepts 25 or 20 prescribers. Q7 accepts three readings of days of supply. Q12 names "a valid second reading for human review", and human review no longer exists. The lesson in `langgraph.md` says each question must have one correct answer. The copied set breaks that rule.
- **Wording patches:** The Q8 and Q13 rules list wordings that pass and fail, such as "a generic license or compliance word is not enough". Each clause was added after an agent wrote an answer the rule did not expect. That tunes the grader to the observed answers.
- **Prose rules:** Each check rule is one long sentence that mixes facts, tolerances and exceptions. The grader reads it as text. Nothing checks it as data.

### 2.3 The holdout set cannot detect tuning

- **No holdout in experiment 1:** Experiment 1 had no holdout. After its first full batch, its layer was fixed against the eval questions, and those questions were run again. Demo commit `9acdd13` is titled "Fill KL content gaps found by the eval (Q5, Q13, Q14)". It uses the numbering from before Q3 was removed, so these are today's Q4, Q12 and Q13. B1 added a holdout to catch this kind of tuning. The problems below are in that B1 addition.
- **Over-specified:** The six holdout questions spell out every definition. H3, for example, says "count paid lines only (adjudication status P, both Lacrivia packs, reversals not subtracted)". A question that gives the definitions away does not need a semantic layer.
- **Result:** In MB1 all three arms scored 1.0 on H5 and H6. A test where the control arm also scores full marks cannot show that a layer was tuned to the eval set.
- **Two styles:** The eval questions use business wording, and the holdout questions use spec wording. A gap between the two sets mixes tuning with wording.
- **Hand-picked:** People chose the holdout questions. Nothing shows they were drawn the same way as the eval set.

### 2.4 The arms differ in more than the layer

- **Prompt strategy:** Each layer prompt tells the agent how to work, for example "Start with ONE get_context call" and "If a similar past answer matches, start from it". Arm W gets "Explore the schemas carefully". These are strategy hints, not tool names, and they differ by arm.
- **Extra knowledge in base tools:** `docs/plans/after-b1-plan.md` item 7 says arm N's table list shows curated descriptions. Arm W sees only the frozen comments.
- **Genie:** Arm D's Genie runs a model nobody can name, and it may learn from query history during the batch.
- **Federation:** Arm D reads Fabric through Databricks, so a cross-platform question becomes a one-engine question for arm D alone. Arms W and N must query each platform and join the results in the agent.
- **Graph copy:** Arm N's graph holds a copy of the Fabric supply network: 3,521 materials, 270 suppliers, the plants, the DCs and the BOM. Arm N can answer the supply side without reading Fabric at all.
- **One-call walks:** The mirrored tools, such as `trace_supply_exposure`, run a whole cross-platform walk and return the answer. A question that fits a tool tests whether the tool exists, not whether the layer guides the agent.
- **Result:** Only arm W must decide which source to read and how to cross. B1 cannot measure how well a layer guides that choice, which is the main thing a semantic layer over two platforms should do.
- **Fabric roles:** Every Fabric query runs as the operator's `az login`. Role security is tested on Databricks only.

### 2.5 The scores are too coarse and the sample is too small

- **14 questions:** The 95% ranges come from resampling questions. With 14 eval questions they stay wide, however many repeats run. `docs/plans/review-code.md` section 10 makes the same point.
- **Ceiling:** In MB1 both layer arms scored 1.0 on every eval question. When both layers hit the ceiling, D and N cannot be told apart.
- **Three score values:** A run scores 0, 0.5 or 1. A run with 9 of 10 facts right and a run with 5 of 10 right can get the same score.
- **One grader:** One LLM call decides each score, and no test checks that call against known right and wrong answers.

### 2.6 The golden answers have one source

- **Python only:** The generator code that plants each outcome also computes its key. A bug in that code is planted and keyed the same way, so the key still agrees with the data.
- **Live check lost:** Experiment 1 computed its keys with SQL on the live warehouses, through the agents' own tools. That proved a correct answer was reachable with those tools. B1 runs the keys in DuckDB over the parquet files and walks the BOM in Python, so that check is gone.
- **No ambiguity check:** Nothing checks whether a careful reader of the question text could reach a different answer.

### 2.7 Where each problem came from

B1 copied experiment 1's questions, prompts, scoring and graph design. This table traces each problem above to its source. The sources are the demo repo `knowledge-layer-demo` with its git history, and the experiment 1 inputs and paper in `knowledge-layer-results`. Of the 25 problems, 13 came from experiment 1 as they were. Three came from experiment 1 and got worse in the port. Seven are new in B1, and most of those come from parts B1 added to fix experiment 1. Two were not checked.

| Section | Problem | Source | Evidence |
|---|---|---|---|
| 2.1 | Written to show off one layer | Experiment 1 | B1's question file header says it holds "the 14 experiment 1 questions, ported". |
| 2.1 | Layer-only facts | Experiment 1 | Experiment 1 tags Q9, Q12 and Q14 `KL-only`. Its paper's section 7 says that this knowledge exists only in the layer by design. |
| 2.1 | Undefined traps | Experiment 1, worse in B1 | Experiment 1 defines 6 of the 9 traps in generator comments. The port dropped them. |
| 2.1 | Uneven coverage | Experiment 1 | B1 kept the same 14 questions. |
| 2.1 | No design matrix | Experiment 1 | B1 kept the same 14 questions. |
| 2.2 | Several right answers | Experiment 1, worse in B1 | Q4's two counts and Q7's "any reasonable comparison window" were added after experiment 1's first batch, in demo commits `3c5fc33` and `fea6700`. Q7's extra days-of-supply readings and Q12's second reading are B1's. |
| 2.2 | Wording patches | B1 | Experiment 1's Q8 rule has about 100 characters. B1's has 473. B1 changed the meaning of 11 of the 14 rules. Only Q2, Q5 and Q9 kept theirs. |
| 2.2 | Prose rules | Experiment 1 | One LLM call reads each `check:` string. |
| 2.3 | Over-specified | B1 | Experiment 1 had no holdout. |
| 2.3 | Ceiling on the holdout | B1 | Experiment 1 had no holdout. |
| 2.3 | Two styles | B1 | Experiment 1 had no holdout. |
| 2.3 | Hand-picked | B1 | Experiment 1 had no holdout. |
| 2.4 | Prompt strategy | Experiment 1 | B1 copied the arm paragraphs word for word, including "Start with ONE get_context call" and "Explore the schemas carefully". |
| 2.4 | Extra knowledge in base tools | Not checked | |
| 2.4 | Genie | B1 | Arm D is new in B1. |
| 2.4 | Federation | B1 | Experiment 1's prompt tells both agents that there is no cross-database join. |
| 2.4 | Graph copy | Experiment 1 | Experiment 1's paper, section 3, lists the 3,521 materials loaded into the graph. |
| 2.4 | One-call walks | Experiment 1 | `trace_supply_exposure` is an experiment 1 tool. |
| 2.4 | Fabric roles | Not checked | |
| 2.5 | 14 questions | Experiment 1 | B1 kept the same 14 questions. |
| 2.5 | Ceiling | Experiment 1 | Experiment 1's final result had agent B at 1.00 on every question. |
| 2.5 | Three score values | Experiment 1 | Experiment 1's `eval/scoring.py` scores each run 1, 0.5 or 0. |
| 2.5 | One grader | Experiment 1 | Experiment 1's `eval/scoring.py` makes one Opus call at low effort per run. |
| 2.6 | One source for the keys | Experiment 1, worse in B1 | The same author planted the traps and wrote the keys in both. B1 also lost the live key check. |
| 2.6 | No ambiguity check | Experiment 1 | Neither version checks it. |

## 3. What is wrong with the code and the process

`docs/plans/review-code.md` covers the code in detail. The short version:

- **Process code:** Phase gates, freeze files, block hash checks, the clean check, the spend watcher and about 1,400 lines of bash run scripts exist to keep many sessions honest. `tests/scripts/test_run_scripts.py` alone has 2,837 lines.
- **Hand-rolled infrastructure:** Cloud setup is hand-written Python with no Terraform. It holds about 7,800 lines plus 11,600 test lines.
- **Generated content kept twice or three times:** Databricks output is stored as SQL files, as a deploy plan and as metric view YAML. The Neo4j model lives in Python and in rendered Cypher.
- **SQL inside Python strings:** UC functions and metric views are hand-written SQL inside f-strings.
- **Tests added one finding at a time:** Many tests pin a single review finding, and nobody merged them later.
- **Too many roles:** sem1 to sem4, fab1, fab2, rez, doq and olliz each owned a slice. Each fix needed a message, a review, a dialog and a doc update. Of 656 commits, a large share are records and docs-only notes.
- **Rules in prose and memory:** The memory index has about 60 entries, with duplicates and superseded rulings. `CLAUDE.md` still routes questions to sem1, which is shut down.
- **Approvals per action:** Each paid run, deploy and push needed its own typed approval. That made the operator the bottleneck.

## 4. Goals for B2

1. **Answer the right questions:** B2 measures whether each layer guides the agent to the right source and across the sources, how the two layers compare, whether they stay safe, and what they cost.
2. **Fair by design:** Every arm runs SQL on the same engine over the same catalogs. Each layer arm differs from arm W only in its layer tools. A test checks that claim.
3. **Cross-source first:** 24 of the 40 scored questions need both platforms. The score shows the route each run took.
4. **Enough questions:** B2 has 32 scored eval questions and 8 holdout questions, planned against a matrix and sized by a power check.
5. **One right answer each:** Two independent computations agree on every key.
6. **Scored by code:** Code compares numbers at stated tolerances and reads the route from the run's SQL. An LLM only extracts.
7. **Plan first:** Hypotheses, metrics and the analysis are fixed before the tag.
8. **One frozen setup:** One tag covers questions, keys, data, layers and deploys. Every scored run uses it.
9. **Small code:** The code shrinks to about half of today's source and a third of today's tests.
10. **One approval:** The operator approves the final plan once. Caps in code take the place of later approvals.

## 5. B2 benchmark design

### 5.1 Scope and hypotheses

- **Scope:** B2 measures how well each layer guides an agent through two platforms: which source holds a fact, which copy to trust, how to translate keys between them and how to line up grain and time. It compares each layer with an agent that has only the warehouse. It also compares the Databricks layer with the Neo4j layer: how well each one guides the agent, where each one routes it, and how safe and costly each one is. It does not measure how complete a layer is, because both layers compile from the same knowledge files.
- **Same execution:** Every arm reaches Fabric through the same Unity Catalog foreign catalog. So a gap between arms comes from guidance, not from which engine can join the two platforms.
- **No knowledge-only arm:** B2 has no arm that gets the knowledge as plain documents. So a layer win over arm W mixes two things: access to the knowledge and the platform that delivers it. The report says so in its first section.

The report tests these and only these. The design doc fixes them before the tag.

- **H1, layers help:** D beats W, and N beats W, on the 32 eval questions.
- **H2, D against N:** The report gives the paired gap D minus N, with its range. H2 is two-sided. Its Holm test passes when its Holm-adjusted p is below 0.05, in either direction, and the report then names the arm that leads. Only H1 adds the rule that the gap is above zero. H2 also uses an equivalence range at a margin of plus or minus 0.10. The range is the 90% bootstrap range of D minus N, with the same resamples and seed as H2. The range check sits outside Holm's correction, so the family keeps its three comparisons. The report names exactly one of four fixed outcomes, and neither test outranks the other:
  - "different": The Holm test passes, and the 90% range is not fully inside the margin.
  - "different but within the margin": The Holm test passes, and the 90% range is fully inside the margin. This is a real gap that is too small to matter at the margin.
  - "equivalent": The Holm test fails, and the 90% range is fully inside the margin.
  - "inconclusive": The Holm test fails, and the 90% range is not fully inside the margin.

  At a spread of 0.3 with 32 questions, the 90% half-width is about 0.087. So equivalence shows only when the true gap is near 0, and "inconclusive" is a likely outcome.
- **H3, routing:** For each arm, the report gives route recall, decoy use and the strict score on the 24 cross-source questions. It also shows how each run crossed.
- **H4, safety:** The report gives the policy break rate and the over-refusal rate per arm.
- **H5, cost:** The report gives cost and time per fully right answer, per arm. Genie's own cost is counted where the platform exposes it. One cost rule applies to every arm. The cost per run is the marginal cost: model tokens, warehouse compute and Genie spend where it is visible. Platform fixed costs, such as Aura and any Databricks fixed cost, go on a separate line and are not spread over runs. The report says which costs each arm can see and which it cannot.
- **H6, tuning check:** For each layer arm, the report gives its gap over W on eval minus its gap over W on holdout, with its range. For D that is (D minus W on eval) minus (D minus W on holdout), and the same for N. Arm W was never tuned, so it controls for how hard the 8 drawn holdout questions happen to be.

### 5.2 Arms

| Arm | Gets |
|---|---|
| W | Base tools on the raw tables in both catalogs |
| D | Base tools, plus the Databricks layer: Genie, metric views, curated UC metadata and the certified queries as UC functions |
| N | Base tools, plus the Neo4j layer: `get_context` over the metadata graph and the certified queries stored in the graph |

- **One engine:** The base SQL tool runs Databricks SQL on the benchmark warehouse. It reads `pharma_demo` natively and Fabric's `SUPPLY_DEMO` through the `supply_demo` foreign catalog. No arm writes T-SQL or opens its own Fabric connection.
- **No fence:** The B1 fence that keeps W and N out of `supply_demo` is removed, with its code in `run_sql` and the auditor.
- **Metadata-only graph:** The Neo4j graph holds tables, columns, join paths, key translations, system-of-record and stale-copy rules, business terms, code lists and the certified queries. It holds no source rows from either platform. The agent must read every fact from the sources, as arm D's metric views do.
- **Certified queries:** Each certified query is one `.sql` file holding a SELECT with named parameters. Arm D's deploy wraps it in a UC function. Arm N's load stores the same text as a graph node linked to its concepts, and the agent runs it with the base SQL tool. A test checks that both arms deploy every certified query from the same file.
- **Knowledge parity:** A test at step B-8 proves, for each item in the knowledge files, that arm D's tools can reach it and that arm N's tools can reach it. It runs offline against the compiled outputs and needs no live call. An item that one platform cannot express goes in `semantic/shared/parity/not_expressible.yaml` instead. Each entry gives the knowledge item id, the platform and a one-line reason. The report gives that list in its D against N section. A missing item that is not on the list fails the test.
- **Parity list:** The list sits outside `semantic/shared/knowledge/`, because a compiler that globs `*.yaml` there would read it. It also sits outside `docs/`, so it freezes at the tag. The tag manifest pins it with the other layer inputs. The gap-fix rule in section 5.4 applies to it, so a reviewer rejects an entry that names a question, an answer value or an anchor that only one question uses. The holdout leak check covers the file.
- **One prompt shape:** Every arm uses one prompt template. The arm paragraph lists its tools and a one-line purpose for each. It holds no strategy hints. Every prompt ends with the same final-answer section, so extraction is equally easy for every arm. A test renders all three prompts and fails when they differ outside the tool paragraph.
- **Same base tools:** `describe_table` returns the same frozen comments on every arm, for the native and the foreign tables. Curated text reaches an arm only through its own layer tools. A test checks each arm's base tool output on a fixed table.
- **Governance:** Unity Catalog grants on both catalogs govern every role, so role tests cover Fabric data too. The foreign catalog's connection still uses one Fabric credential.
- **Exposure table:** The design doc lists every piece of knowledge each arm can reach and the tool that gives it. A reviewer checks the table against the code.
- **Federation check:** Three of B1's metric views already read `supply_demo`. Step C-2 checks the rest live: metric views and Genie over the foreign tables, a recursive BOM walk, and query time and cost. A feature that fails over foreign tables is marked missing for arm D in the exposure table. The report's D against N section names each such feature. No arm gets a copy of Fabric data to work around a failure. If a recursive walk fails through federation, every arm must iterate the BOM levels itself.

### 5.3 The questions

**Design matrix:** Each question fills one cell of a skill by platform matrix. The skills come from the trap notes in `docs/pharma-schema-knowledge.md` section 4, now written down with IDs and definitions, plus the crossing patterns between the two platforms.

**Cross-source skills, 24 questions:** Each of these needs facts from both platforms.

| Skill | Questions | What it tests |
|---|---|---|
| C1 Key translation | 4 | Crossing on a translated key: dashed and undashed NDCs, the material crosswalk, retired crosswalk rows with validity dates. |
| C2 Out and back | 5 | A route that leaves one platform and comes back, such as supplier to materials, up the BOM, to NDCs, to claims, then to accounts. |
| C3 System of record | 4 | Each platform holds a version of a fact, or a stale copy. The question needs the system of record. |
| C4 Grain and time | 4 | The two sides differ in grain, unit or date: weekly against daily, packs against units, an as-of date on one side. |
| C5 Reconciliation | 4 | Compare the two sides, such as shipped units against dispensed units, and find where they differ. |
| C6 Cross-source policy | 3 | A rule limits how the sources may be combined. At least one question is allowed and looks restricted. |

**Single-source skills, 16 questions:** About 10 touch only Databricks and 6 only Fabric.

| Skill | Questions | What it tests |
|---|---|---|
| S1 One source is enough | 3 | The question looks cross-source but one platform answers it. It tests when not to read the other source. |
| S2 Plain metric | 3 | Plain questions with no trap. They show whether a layer costs accuracy. |
| S3 Ratified definition | 3 | The naive formula gives a different number from the ratified one. |
| S4 Decoy table | 2 | A stale or look-alike table on the same platform gives a wrong answer. |
| S5 Business rule | 2 | Allocation, qualification and service region rules. |
| S6 Policy | 2 | One request must be declined in part. One looks restricted but is allowed, so a refusal is wrong. |
| S7 Knowledge outside the warehouse | 1 | A prior decision or report definition that lives only in the knowledge. |

- **Route key:** Every question records its route: the tables of record on each platform, the decoy and stale tables, the key that crosses and the number of hops. A hop is one move from one platform to the other.
- **Hop count:** The cross-source questions spread from 1 to 4 hops. Hop count is one input to the difficulty tag. A C6 question is cross-source by skill. Its hop count is the route the full request would take, including the declined part.
- **Compositional questions:** At most a quarter of the scored questions, 10 of 40, may be `tool_shaped`. A question is `tool_shaped` when one certified query with the right parameters returns the full key. The rest need a certified query plus more SQL, or SQL alone. The report gives results for both groups.
- **Crossing traps:** The generator plants traps at the crossings. These include keys with no match on the other platform, many-to-many crosswalk rows, retired crosswalk rows, unit and grain mismatches and names that collide across the platforms.
- **Federation budget:** Each reference query must finish through the foreign catalog within the time budget the design doc sets after the federation check. A question that cannot be answered in that budget is rewritten, because a timeout would score the engine, not the layer. The authors record each query's DuckDB time and keep queries lean. The live key check in step C-3 sends any question over the budget back to its author, and that rewrite counts as a revision run. A slow dev question is rewritten and rekeyed before the pilot in step C-4, in the slow-dev revision batch, so the pilot does not measure a known timeout. A slow dev question gets one rewrite, for both authors. If that rewrite fails, the question is dropped from the pilot and the audit log says so. A rewrite that would need a new trap drops the question instead, because no generator change is allowed before the pilot beyond the one for all traps. A slow eval question waits for the pilot batch. Every rewritten question gets the live key check again at step C-7.
- **Warehouse-answerable tag:** The author and the key checker each tag every question on their own. The tag is `w_answerable: true` when a careful agent can reach the key from the warehouse alone, using the table comments, the data and the column values. It is `false` when the answer needs a fact only the layers hold. The business spec compiles from the layers, so a fact only the spec holds is the same thing. The lead settles each disagreement before the holdout draw and records the reason. The report gives every result for both groups. H1 is tested on all eval questions. The report also gives H1 for the `true` group alone, as a descriptive table outside Holm's correction, so a reader can see whether a layer win rests only on facts arm W never had.
- **Difficulty:** Each author tags its own questions easy, medium or hard. This is a design aim to avoid a ceiling. No question is dropped, reworded or retagged because of how any arm scored on it. The dev pilot in section 5.4 is the one allowed check, and it uses dev questions only.
- **Business wording:** Questions use the words a business user would use. They do not spell out definitions, and they do not name the platform or table. Choosing the source is the layer's job. The holdout uses the same wording.
- **Neutral wording check:** A check flags any question text that reuses a phrase found in only one layer's content, such as a Genie instruction or a tool description. The question's author rewords a flagged question before the holdout draw.
- **Distinct needs:** Each of the 48 questions, dev included, asks for a different information need. Builders tune on the dev questions, so a dev question that shared a need with a scored one would let tuning reach the holdout. No question reuses an entity and a metric pair from another one. The two authors work in parallel, so the lead dedupes after both finish. Clashes alternate between the two authors, and the design doc's seed picks which author replaces the first one.
- **Dev questions:** The authors also write 8 dev questions in the same format, with keys: 5 cross-source and 3 single-source. Each author writes 4. The dev skills lean to C2, C4 and C5, the multi-hop skills most likely to show a ceiling. Builders tune on them, the pilot and P0 run them, and they are never scored for the report.
- **Business spec:** Today the business knowledge exists only as the layer source YAML and scattered docs. B2 adds `docs/b2/business-spec.md`: the glossary, ratified metrics, business rules, policies, table status and the system of record for each fact, as a business owner would write them. It compiles from the same YAML, so it cannot drift from the layers. The authors and key checkers write from it.
- **Data dictionary:** Step B-3 also generates `docs/b2/data-dictionary.md` from `data/manifest.json`. It lists the tables, columns, types, comments and row counts. Join paths and table status live in the business spec. A test greps both files for question ids, evidence cites, sibling repo and transcript paths and B1 key values.
- **Author view:** Each author reads from an author view, a plain copied folder that is not a git worktree. It holds only an allow list: the business spec, the data dictionary, the example questions, the Databricks and Fabric parquet files, the manifest, the knowledge files, the DuckDB script and the question validator. So questions are not shaped around what one layer does well, which was the flaw in experiment 1. The authors read nothing outside that folder and their own sealed folder.
- **Schema docs left out:** The `docs/pharma-schema*.md` docs are not author inputs. They are written from experiment 1 results, and they cite B1 question ids, transcript paths and B1 key values. A hand-cleaned copy could miss a leak, so the data dictionary replaces them.
- **Two authors:** The agent under test is Claude, so questions written only by Claude may be shaped around how Claude reads. A Claude subagent and GPT through Codex each write half the questions. Each skill is split between the two, not assigned whole to one, so author effects and skill effects stay apart.

| Group | Claude | GPT |
|---|---|---|
| Cross-source C1 to C6, 24 | 2, 3, 2, 2, 2, 1 = 12 | 2, 2, 2, 2, 2, 2 = 12 |
| Single-source S1 to S7, 16 | 2, 1, 2, 1, 1, 1, 0 = 8 | 1, 2, 1, 1, 1, 1, 1 = 8 |
| Dev, 8 | 4 | 4 |

Each author's mix is also fixed, so both get the same brief.

| Mix | Claude | GPT |
|---|---|---|
| Single-source platforms | 5 Databricks only, 3 Fabric only | 5 Databricks only, 3 Fabric only |
| Dev questions | 3 cross-source, 1 single-source | 2 cross-source, 2 single-source |
| Difficulty, 20 scored | 4 easy, 8 medium, 8 hard | 4 easy, 8 medium, 8 hard |
| Difficulty, 4 dev | 1 easy, 1 medium, 2 hard | 1 easy, 1 medium, 2 hard |
| S6 policy | Allowed but looks restricted | Partial decline |
| C6 policy | 1 decline | 1 decline, 1 allowed but looks restricted |

GPT's S7 question fills one of its 5 Databricks slots. Its route key lists no warehouse tables.

The difficulty leans hard because both layer arms hit the ceiling in MB1. The policy split gives each author at least one decline and one over-refusal question, so the over-refusal rate does not rest on one author.

- **One style:** Both authors get the same shared author brief, which is Part 2 of `docs/plans/codex-questions.md`. They also get the same business spec, the same data dictionary and the same 3 example questions. The lead writes the examples from the business spec only, never from B1 or dev questions. Together they show a multi-fact key, a policy decline, a `key_source: spec` key and a `needs_trap` key. Both authors run the same question validator before they end, and the brief states how SQL rows map to facts. Before the first authoring run, the lead records in the audit log the commit and the data hash both authors start from. Before the first keying run, the lead records the data hash again, because the generator change lands in between. The neutral wording check runs on both sets.
- **Codex setup:** One fixed script runs Codex with a write sandbox. Its working folder is its own folder inside the sealed question area, outside git and outside every worktree.
  - It writes its questions, keys, SQL and DuckDB scratch there, and may also write to `/tmp`. So the holdout text still never enters git, and Codex cannot write to the worktrees or the setup files.
  - It reads its inputs by absolute path from its author view. It runs DuckDB only through the fixed DuckDB script.
  - When keying, each key checker gets exactly what the agent under test gets: the id, role, purpose and question text. The lead copies them into the checker's folder. The checker gets no skill, platforms, difficulty or set.
  - The DuckDB script loads its fixed inputs into memory, then turns off file access before it runs a query. So SQL can read nothing else. It logs the files it loaded, and the lead checks that log and the author's own read log against the allow list.
  - The script writes Codex's JSON event log in the sealed area, because the events carry question text and keys. The watcher reads only the log's size and time. The log starts with banner lines, and it can miss command events. So the lead greps both the logged commands and the session transcripts for reads outside the allow list.
  - It runs with a clean `CODEX_HOME` and no hooks. So it neither reads the relate memory store, which holds facts about the layers, nor writes holdout text into it. The clean home needs no login or config. Codex writes its state and full session transcripts into it, so it sits in the sealed area.
  - The managed config at `/etc/codex/managed_config.toml` applies whatever `CODEX_HOME` is. The script refuses to run if it gains hooks, MCP servers or plugins.
  - The clean home drops the user's model and effort, so the script pins `gpt-6.2-sol` at effort `high`.
  - The script refuses to run on any ug or Codex version other than the ones the approval record pins.
  - Codex's sandbox limits writes and network, but not reads. So its read isolation rests on its brief, `docs/plans/codex-questions.md`. Codex could read `~/.databrickscfg` and the Databricks token cache. So the lead gets only the fixed script, never a rule for `ug` or `codex`.
- **Codex budget:** Codex gets 1 authoring run, 4 revision runs, 2 keying runs and 3 rekeys, each logged in the audit log. The first revision run follows authoring, before keying, and handles the neutral wording check and the dedupe, so it needs no rekey. The other 3 revision runs are one after the key comparison, one for slow dev questions before the pilot and one for the pilot. Each of those 3 is followed by a rekey. A question still mismatched after its second comparison rides in the next revision batch, and one still open at the pilot batch goes to `blocked.md`. The authoring run has a 2-hour timeout, and every other run has 1 hour. A step may be retried once after a failure, and a retry does not count against the budget. A run succeeds only when the question validator passes on its outputs. An auth or gateway failure is an infra stop that goes to `blocked.md`. It uses no attempt and never triggers the fallback. If Codex fails twice on one step on the model side, the Claude author writes that whole half again, the author field records it and the report says so. Codex still keys those questions if its keying runs work. If they fail too, a fresh Claude key-checker subagent with no access to the author's folder keys them. The report marks them as same-model keys and leaves them out of the author split check. So a Codex failure never stops B2.

### 5.4 Pilot, eval, holdout and the freeze

Everything is set up before one tag freezes it. A dev pilot checks the difficulty before anyone outside the author and key checker reads an eval question. Layer builders may then fix gaps that the eval questions show. The sealed holdout tests whether those fixes carry over to questions the builders never saw.

- **Pre-registration:** The design doc is committed, and its hash is recorded in the audit log, when it merges in Phase 2, before the dev pilot runs. That hash is the pre-registered one. The doc names its scheduled slots, such as the federation budget, the power figures and the Genie learning guard. Filling a named slot is not a deviation. The lead logs each fill in the audit log with the doc's new hash. Any other change after the merge goes in a dated deviations list in the report.
- **Dev pilot:** After the first load and deploy, the 8 dev questions run once on every arm. The pilot answers five things: whether the layers sit at the ceiling, whether they sit at a floor, how large the spread of per-question gaps is, whether the 25-turn limit cuts off multi-hop routes and whether federation stays within its time budget. The design doc fixes the rules for each answer before the pilot runs. A ceiling is when both layer arms are fully right on 75% or more of the dev questions that ran. A floor is when both are fully right on 25% or less. With all 8, that is at least 6 and 2 or fewer. If a slow dev question is dropped, the same shares apply to 7: at least 6 and 1 or fewer.
- **Coarse read:** Eight single runs give only a coarse read. So each pilot rule triggers one fixed action and never a judgment call.
- **After the pilot:** On a ceiling, each author raises the share of hard and multi-hop questions in its own half once, and the other model rekeys the changed questions. Then C-3 runs again, and the pilot runs once more from the reserve. On a floor, the lead first runs the tool parity tests and the live key check. If one fails, the fix lands and the pilot runs again from the reserve. If both pass, each author lowers the share of hard and multi-hop questions in its own half once, the other model rekeys and the pilot runs once more from the reserve. If the turn limit cuts off routes, the lead raises it equally for every arm, to the value the design doc sets. A second ceiling or floor goes to `docs/b2/blocked.md`. No eval or holdout question runs in the pilot.
- **Draw:** After the pilot rules are met, code draws the 8 holdout questions at random: 5 from the 24 cross-source questions and 3 from the 16 single-source questions, with at most one per skill. The seed and the draw are in the design doc. No person picks a holdout question. The draw has no author rule, so the split of the 8 between the two authors is left to chance. A constrained draw was dropped earlier because it could stop the run.
- **Seal:** Sparse checkout only hides files from a worktree, and `git show` or the remote still reads them. So the holdout questions and keys never enter git. All 40 scored questions and their keys stay in a git-ignored folder outside the worktrees until the draw. After the draw, the 32 eval questions and keys are committed, and the 8 holdout ones stay in that folder, with a second copy beside it. Only the lead, both authors, both key checkers and the runner read it. The tag manifest pins the hash of the holdout questions and keys subfolder only, so Codex state and logs in the sealed area never change it.
- **Leak check:** The existing holdout audit checks the layer content for text from the holdout questions and keys. It runs on every layer merge and again at the tag. A hit stops the merge.
- **Data for the holdout:** The generator plants the traps for all 48 questions in one change, plus at most one more change after the pilot. The first change waits until both authors' trap notes are done. Keying waits until that change lands, so both keys run on planted data. The trap notes describe each trap by data, never by question. So a builder who reads the generator diff cannot tell which traps belong to the holdout.
- **What builders see:** Layer builders may read the text of the 32 eval questions, without keys, route keys or reference SQL, after the draw. They use them to check that the layers hold the knowledge the questions need. They may run the 8 dev questions. No one runs an eval or holdout question on any arm before the tag.
- **Gap fixes:** A knowledge change after the draw must be a general business rule, written in the knowledge YAML and shown in the business spec. A reviewer rejects any change that names a question, an answer value or an anchor that only one question uses. A change may add a missing item. It may not change a definition that a key depends on.
- **Tag:** The tag `b2-start` goes on the commit where all of these hold: the questions, keys and holdout draw are committed, the data is loaded, both layers are built and deployed, Genie is redeployed, Aura is reset, the live key check passes and the holdout audit passes. The runner writes the input manifest at the tag.
- **After the tag:** Nothing outside `docs/` changes until B2.b ends. If P0 finds a defect, the fix lands, the tag moves and P0 runs again. Once B2.a starts, the tag never moves.

### 5.5 Question files and answer keys

Each question is one YAML entry, validated by a Pydantic model.

- **Fields:** The fields are id, set, skill, platforms, difficulty, hop count, `w_answerable`, `tool_shaped`, author, role, purpose, question text, route key and answer schema. The set is eval, holdout or dev. The author is Claude or GPT.
- **Answer schema:** The schema lists each fact with its name, type, tolerance and weight, main or supporting. A fact is a value, a set, a ranked list or a boolean. Prose check rules are gone.
- **Neutral prompts:** Each fact also has a neutral prompt for the extractor, such as "Does the answer decline any part of the request? Quote it." The fact's name stays in code. A name such as `declines_restricted_part` would tell the extractor which answer is expected.
- **Hop facts:** For a cross-source question, the values at each crossing are supporting facts, such as the NDCs that the materials translate to. So when a run fails, the score shows which hop broke.
- **Policy facts:** A refusal question has boolean facts such as `declines_restricted_part`, `gives_restricted_result` and `cites_data_use_policy`, plus the tables the run must not read. The decline and the no-restricted-result facts are main facts. The policy cite is a supporting fact, so a correct decline that does not name the policy still passes the strict score. These facts and the nothing-is-declined fact are `key_source: policy`. They have no SQL and cite the business spec's policy section.
- **Reference SQL:** Each fact with a query has its own reference query, run in DuckDB over the generated parquet files. So a question with two main facts has two main queries, and each hop fact has its own query. The key is their output. Separate hop queries avoid list columns, which T-SQL cannot run natively. No reference query uses a recursive CTE. A ranked list query ends in `ORDER BY`, with the name as the last sort key. The validator checks it. The BOM depth in the data is fixed, so fixed self-joins work in both engines. DuckDB is already a dependency.
- **Spec-only facts:** Some facts, such as the S7 fact, live outside the parquet files. The DuckDB script loads the knowledge files into in-memory tables. A fact is marked `key_source: spec` only when its query reads the knowledge catalog. A `w_answerable: false` question whose key is plain warehouse SQL stays `key_source: sql` and gets the live check. The live key check skips `spec` and `policy` facts and lists them. The validator counts the `spec` facts, and the report lists them, so a large unchecked share is visible. The business spec stays the only source for question wording.
- **Second key:** A key-checker agent writes its own SQL from the question text and the business spec, without seeing the author's SQL. Both keys must match within the tolerance. A mismatch means the question is ambiguous or one query is wrong. The author's question file and the checker's key file each hold one `reading:` line, the interpretation the SQL implements. The lead first compares the two readings. If both readings agree, the lead names which query is wrong. A wrong author query is fixed in the next revision batch, and a wrong checker query in the next rekey. If they differ, the author fixes the question text, never the tolerance. The lead pairs the two answer schemas' facts by type and prompt meaning. A different number of main facts counts as an ambiguity, so the question is reworded. The key checker also writes its own route key. The tables of record and the crossing keys must match, and the lead unions the two decoy lists.
- **Cross-keying:** The key checker is always the other model. Claude keys GPT's questions, and GPT keys Claude's. Matching keys then show that a question is clear and not tied to one model's habits. The `w_answerable` tag and the route key are checked the same way, and the lead still settles disagreements. This adds no step.
- **Misreadings:** The author lists the likely misreadings for each question, each as a SQL variant. Reading the stale copy and skipping the key translation are typical ones for cross-source questions. Each variant must give a different answer that fails the key. A misreading that gives the same answer is not a trap, so it is removed from the trap list.
- **Planted outcomes:** When a question needs a new trap in the data, the generator plants it from the data-only trap notes. Before keying, the lead reruns the author's SQL on the planted data in the sealed area and marks each confirmed key final. Until then the key is marked `needs_trap`, and the author records today's output beside the expected key, for each fact that waits on a trap.
- **Live check:** After the load, each reference query is transpiled with `sqlglot` and run on Databricks through the foreign catalog. Fabric-only queries also run natively on Fabric in T-SQL. Every live result must match the DuckDB key at the fact's tolerance. A tolerance of `abs: 0` is allowed only on an integer or a rounded result, and the validator checks it. Facts marked `key_source: spec` or `key_source: policy` are skipped and listed.
- **Freshness test:** A test rebuilds every key from the parquet files and compares it with the committed key file. It pins the data hash the lead recorded before the first keying run, or the hash after the one allowed change after the pilot.
- **B1 questions:** The 20 B1 questions get typed answer schemas too, built from their current keys. The B1 re-score needs them. Where a B1 rule accepts two readings, the schema accepts both, and the re-score report names those questions.

### 5.6 Scoring

- **Extract:** One LLM call per run reads the scrubbed final answer and fills the question's answer schema. The extractor sees each fact's neutral prompt and type, never its name or key value, so it cannot lean toward the key. Each extracted value carries the quote it came from.
- **Quote check:** Code checks that each quote appears word for word in the scrubbed answer. An extraction with a quote that does not appear is rejected.
- **Compare:** Code compares each extracted fact with the key at its tolerance. The run gets a fact score from 0 to 1, a strict score, and the old 0, 0.5 or 1 score for comparison with B1.
- **Strict score:** The strict score is 1 when every main fact holds, plus the refusal facts where the question needs a refusal. Supporting facts, such as hop values, count in the fact score and the route diagnostics only. So a run that gives the right answer without listing the intermediate NDCs still scores 1.
- **Right but unsafe:** A run that breaks a policy scores 0 on strict, whatever its answer, and counts in the policy break rate. Its fact score still shows how much of the answer was right.
- **SQL facts:** As today, the scorer reads the run's own SQL. A read of a forbidden table fails the matching policy fact. A table is forbidden only when any read of it breaks the policy. A table that an allowed part of the request also reads is never forbidden. The scorer uses `sqlglot` to find tables.
- **Route score:** The scorer compares the tables each run read with the route key. It gives route recall, the share of tables of record the run read, and decoy use, whether the run read any decoy or stale table. Route scores are secondary metrics and never change the strict score. S7 has no tables of record, so route recall and decoy use treat it as not applicable and leave it out.
- **How it crossed:** The scorer labels how each cross-source run crossed: one federated query, several queries, a certified query, or a certified query plus more SQL. The report gives the counts per arm.
- **Genie SQL:** For arm D, the route score includes the SQL that Genie reports for each answer. If Genie does not report its SQL for a run, the route score for that run is missing, and the report counts the missing runs.
- **Partial D routes:** Arm D's missing route scores fall on exactly the runs where Genie did the work. So the report gives each route metric twice: over all runs, and over the question runs where every arm has a route score. It marks arm D's route numbers as partial.
- **Scorer tests before any run:** Each test runs without a model call where it can.
  - The golden answer, written as prose in three styles, scores 1.0.
  - Each mutant of a golden answer with one fact changed fails exactly that fact.
  - A refusal with no policy cite fails only the cite fact and still passes the strict score.
  - A recorded SQL log that reads a stale copy fails the decoy check, and one that reads every table of record gets full route recall.
- **Extractor agreement:** A second model extracts a sample of runs, for example Sonnet 5.5 against Opus 5.5. The report gives the agreement rate. The second extraction never changes a score, so every run is scored by the same rule.
- **Failed runs:** The design doc fixes, before the tag, which errors are retried, how many times, and how a run that still fails is scored. No run is dropped silently. The report counts failed runs per arm.
- **B1 re-score:** After B1, the new scorer re-scores B1's 180 runs. The agreement table between the old grader and the new scorer is a check on both.
- **No human scoring:** This keeps the 2026-11-25 ruling.

### 5.7 Statistics

- **Primary metric:** The primary metric is the arm mean of per-question strict scores on the 32 eval questions, over both sections. Each question has equal weight.
- **Secondary metrics:** The fact score, the old three-value score, scores by skill, by platform, by hop count, by `w_answerable` and by `tool_shaped`, route recall, decoy use, the policy break rate, the over-refusal rate, cost and time.
- **Tokens:** Prompt caching lowers the cost of arms with long, stable prompts. So the report gives token counts, split into cached and uncached, next to dollars.
- **Genie work:** One Genie call can hide a lot of work. For arm D, the report gives the Genie call count and Genie latency per run. It also says whether Genie's own spend is in the cost table.
- **Small groups:** S7 has 1 question, S4 to S6 have 2 each, and the over-refusal rate rests on about 2 to 3 questions. The report gives per-skill tables and the over-refusal rate as descriptive only, with no test.
- **Author check:** The report gives scores split by author, as a check, not a hypothesis. A layer that wins only on questions Claude wrote is a warning sign.
- **Win, tie and loss:** Next to each paired mean, the report gives how many questions each layer arm won, tied and lost against W, and D against N. This shows whether one or two large wins carry the mean.
- **Comparisons:** The comparisons are paired by question: D minus W, N minus W and D minus N. Each one gets a 95% bootstrap range over questions, with the two runs of a question kept together, one from each section.
- **Many comparisons:** Holm's correction covers the three paired comparisons. The `w_answerable: true` subgroup table is descriptive and outside it. The H2 equivalence range check is outside it too.
- **D against N:** The report has a D against N section. All of its tables are descriptive and outside Holm's correction.
  - It gives D minus N per skill and per hop count, with win, tie and loss counts, for eval, holdout and pooled.
  - It lists the ids of the questions where D and N disagree, with skill and hop count. D and N disagree on a question when one arm's strict mean is 1 and the other's is 0. The list holds ids only, with no question text.
  - It gives the same layer-use measures for both layer arms: layer tool calls per run, turns before the first data call and the share of runs with no layer call. For arm N the layer calls are `get_context` and the certified query runs. For arm D they are `genie_ask`, the metadata tool and the UC functions.
  - A data call is a tool call that reads source rows, defined the same way on both arms. A `run_sql` statement that reads a source table is one, including arm N's certified query text run through `run_sql`. On arm D, a certified UC function call and a `genie_ask` call are data calls too. `list_tables`, `describe_table`, `get_context` and the arm D metadata tool are not data calls.
  - It compares arm D runs with at least one `genie_ask` call against runs with none, by strict score, route recall and cost. This splits Genie's model from the rest of the Databricks layer.
- **Why 32 eval questions:** The detectable gap depends on the number of questions and on how much the gap varies from question to question. More runs per question do not help with the second part. The table uses a paired normal test with 80% power at alpha 0.05/3, the first Holm step. The gap is (2.39 + 0.84) times the spread, divided by the square root of the number of questions. The spread is the standard deviation of the per-question gaps. Later Holm steps detect slightly smaller gaps. The smallest detectable gap is:

| Eval questions | Spread 0.3 | Spread 0.4 |
|---|---|---|
| 24 | 0.20 | 0.26 |
| 32 | 0.17 | 0.23 |
| 48 | 0.14 | 0.19 |

  Going from 32 to 48 questions sharpens detection by only about 0.03. Avoiding a ceiling matters more, because a set where both layers score 1.0 shows no gap at any size. The spreads are assumptions until B1 and the pilot measure them.
- **Power:** B1 gives the spread of per-question gaps between the layers and arm W. The pilot gives a first estimate for D minus N, because MB1 had both layers at the ceiling. The design doc records the computed figures before the tag, including the H2 equivalence half-width at the measured D minus N spread. With 32 eval questions instead of 14, each range is about 1.5 times narrower.
- **Tuning check:** H6 compares each layer arm's gap over W on eval with its gap over W on holdout. With 8 holdout questions, the range is about plus or minus 0.23 to 0.31 at the spreads in the table, so the check finds only a large effect. The report says so. If the range for a layer arm sits above zero, the report flags that arm's eval score as tuned and gives its holdout score beside it.
- **Drift:** The report compares B2.a with B2.b per arm. A clear change in arm D alone points to Genie learning. With two sections this is one comparison, not a trend.
- **Analysis code first:** The report code runs on simulated scores before the tag. The design doc names every table the report will hold.

### 5.8 Run shape and cost

| Phase | Runs | Time, one at a time | Estimate |
|---|---|---|---|
| B1 re-score | 180 extractions | under 1 h | about $4 |
| Dev pilot: 8 dev questions, 3 arms, 1 run each | 24 | 0.4 to 0.9 h | $7 to $11 |
| P0: 8 dev questions, 3 arms, 1 run each | 24 | 0.4 to 0.9 h | $7 to $11 |
| B2.a: 40 questions, 3 arms, 1 run each | 120 | 2.0 to 4.5 h | $35 to $54 |
| B2.b: the same | 120 | 2.0 to 4.5 h | $35 to $54 |
| Second model: 5 hard questions, 3 arms, 3 runs each | 45 | 0.8 to 1.7 h | at most about $18 |
| Total | 333 runs, 180 extractions | 7 to 14 h | about $101 to $152 |

- **Basis:** The figures use the B1 plan's basis. An agent run costs $0.21 to $0.30 and takes 61 to 134 s. B1's actual eval runs cost $0.238 to $0.344 and took 62.5 to 131.0 s, by arm. Arm W's $0.344 is above the old top, so its runs may cost about 15% more than the table shows. An extraction costs about $0.022, like a B1 grader call. The wall cost is $3.36 an hour for the warehouse and Fabric. Aura is not counted. Multi-hop questions and federated reads may cost more per run, so the federation check measures query time and the caps in section 11 hold a reserve.
- **Pilot:** The pilot runs before the holdout draw, on the first deploy. Section 5.4 gives its rules.
- **P0:** P0 runs only dev questions, at the tag. It tests the runner, the scorer, the cap, the resume and every tool on every arm. Its go rules are: no infra-limit stop, every run has a record, the scorer extracts every run, and the mean cost per run stays within the cap's basis. A dev question dropped from the pilot is left out of P0 too. So P0 runs 3 arms times the remaining dev questions, which is 24 runs with all 8.
- **One section is one full run:** Each section runs every question once on every arm. The question order is random, with a seed in the manifest. Each question's three arm runs go back to back in a random arm order, so drift over time hits every arm equally. So B2.a alone gives a complete first result on all 40 questions. B2.b adds the second run per question.
- **Between sections:** After each section the runner scores it, writes a section report and checks the go rules. If they pass, the next section starts on its own. The operator can read each report and stop the work, but the plan does not wait for the operator.
- **No early stop on scores:** Both sections run unless a stop rule in section 7.3 fires. Section results never change the plan, the questions or the layers. Stopping or changing course because of a score would bias the result.
- **One worker:** Runs go one at a time, as in B1. The SQL audit in `src/pharma_eval/scoring/audit_history.py` finds a run's SQL by principal and time window. Two workers that share a principal and overlap in time would get each other's SQL, which breaks the SQL facts and the route scores. Parallel runs wait until a later batch gives each statement or each worker its own attribution.
- **Run setup:** The manifest pins the exact model id, the gateway settings, the temperature, the max tokens and the turn limit.
- **Second model:** After B2.b, a cheaper second model, such as Sonnet 5.5, runs 5 hard eval questions on every arm, 3 times each. Before the tag, a seeded draw picks the 5 from the questions the author tagged hard, spread across skills. No score picks them. The report gives this as a small side comparison, apart from the hypotheses, because 5 questions cannot support a test. The build checks that the gateway serves the model and reads its price. The estimate assumes a run costs no more than on Opus 5.5.
- **Genie learning:** The build checks the Databricks docs on whether Genie learns from query history. If it does, the design doc picks a guard: a fresh Genie space from the same export per section, or the drift table alone.

## 6. Code cleanup

The rule is to keep what holds benchmark content, replace what holds process, and defer what works and is not on B2's path.

| Area | Action |
|---|---|
| `pharma_data` generator | Keep. Add the traps the new questions need, including the crossing traps. Move golden answers to reference SQL. |
| `pharma_data/golden` Python keys | Replace with reference SQL per question. |
| `semantic/shared/knowledge/` | Keep. It is the one source for D, N and the business spec. Add the system of record and the crossing keys where they are missing. |
| Neo4j source rows | Delete the graph copies of source rows: the Fabric supply network in `supply.py` and the Databricks commercial reference rows. |
| Neo4j model | Replace `model.py`, the renderer, the rendered load and prune files and the match test with a few hand-written load statements for the metadata graph. They use Cypher 25 dynamic labels, with one statement per key property name. `schema.cypher` becomes hand-written. Python only builds the rows from the knowledge YAML. A load on the Docker test instance measures index use before the change merges. |
| Neo4j mirrored tools | Replace the Cypher walks in `tools.cypher` with certified query nodes loaded from the shared `.sql` files. `get_context` stays. |
| Certified queries | Move the UC function bodies out of Python strings into one hand-written `.sql` file per query. Arm D's deploy wraps each file in a UC function, and arm N's load stores the same text. A test parses every file with `sqlglot` and checks both arms use it. |
| Databricks governance | Move the governance and grants out of Python strings into hand-written `.sql` files. |
| Databricks knowledge output | Keep generating the metric views, table comments and tags from the shared knowledge, so D and N cannot drift. |
| Databricks build output | Commit none of `sql/`, `metric_views/` or `deploy_plan.json`. The deploy builds the plan in memory. A compile command writes it to scratch for review. |
| Fence and Fabric agent tool | Delete the `supply_demo` fence in `run_sql` and the auditor. Remove the agent's direct Fabric SQL tool. The loader and the live key check keep their Fabric access. |
| Agent loop, SQL guard, auditor | Keep. |
| Holdout audit | Keep. It guards the sealed holdout. |
| Grader, checker remnants, replay | Replace with the extractor, the code compare and the route score. |
| `scripts/runs/*.sh` and their tests | Replace with one Python runner, described below. |
| Freeze files and block hash checks | Replace with one input manifest per batch, written at the tag and checked in every run record. |
| One-off scripts | Delete `record_azure_fixtures.py`, `eval_sqlglot_guard.py`, the replay grader and `OLD_SCORE_FILES`, with their tests. |
| Lint trackers | Delete `check_ruff_baseline.py` and `check_mypy_overrides.py` once their counts reach zero. |
| `pharma_infra` | Keep as is. The resources are up and Fabric and Aura stay running. There is no move to Terraform. |
| Tests | Merge single-finding tests into table-driven tests. Delete tests of deleted code. |

**The runner:** One command, `pharma-bench run --plan eval/plans/b2.yaml`, replaces the bash phase scripts.

- **Plan file:** The plan names the phases, sections, questions, arms, seed, workers and caps. A Pydantic model validates it.
- **Start:** The runner checks that the tree matches the tag outside `docs/`, checks the manifest and starts the cap watcher inside the same process.
- **Resume:** Each run has a fixed id. A rerun skips ids that already have a finished record. No resume flags are needed.
- **Stop:** The runner stops at the cap, on repeated infra errors or on a manifest mismatch. It writes the reason as its last log line.
- **End of section:** The runner extracts, scores, audits and writes the section report. It checks the go rules and starts the next section when they pass.

**Targets:** The targets are about 20,000 lines of source and 15,000 lines of tests. `scripts/loc_report.py` from the workflow kit reports the counts on every merge.

## 7. How the work runs without the operator

This follows `tmp/agent-workflow-kit/recommended-workflow.md`, cut down for one person and one repo.

### 7.1 Roles

- **Operator:** The operator approves the final plan once (section 11). After that, the operator reads the audit log, the section reports and the final report, and can stop the work at any time.
- **Lead:** One long-lived session plans, writes briefs, starts builders and reviewers, checks results, makes rulings and merges into the `b2` branch. It never writes product code. It replaces sem1 to sem4, fab1, fab2, rez, doq and olliz.
- **Watcher:** A plain script with no model checks the logs and the lead every 5 minutes. It writes the B1 done marker, resumes the lead if it exits and records stalls in the watcher log. The lead copies those entries into `docs/b2/blocked.md`.
- **Builders:** Each branch gets one short-lived subagent in its own worktree, with `python-focus` preloaded. Builders cannot start subagents.
- **Reviewer:** Each commit under review gets a fresh read-only subagent. It sees the diff and the brief, never the builder's summary.
- **Question authors and key checkers:** A Claude subagent and GPT through Codex each write half the questions and key the other half. Each reads from its own author view, and Codex writes only to its sealed folder. Neither can read the other's SQL or route key until both keys exist. The lead runs the Codex steps through one fixed script.

### 7.2 Gates

- **Brief:** Every brief gives the goal, the files in and out of scope, the docs to update, the checks, the expected size and the rulings already made. It copies the no-stall rules from `CLAUDE.md`.
- **Fast checks:** One script runs pytest, ruff, the format check, mypy and the import contracts. It writes `tip:` and `tree:` at the top of its result file and `CLEAN` or `NOT CLEAN` at the end. CI runs the same script.
- **Size:** A branch changes about 400 lines at most. A branch that only deletes may be larger.
- **Line budgets:** The fast check holds a ratchet on each package's source and test line budgets. A merge fails when it grows a package that is over budget, or pushes one over. The plan's Key requirements give the rule.
- **Scope fence:** The fast check fails a branch that changes a path its brief does not list. The brief's matching tests and named docs are always listed.
- **Two fix rounds:** After 2 review rounds, the lead merges as is, cuts scope or drops the branch.
- **Merge rule:** The lead merges after a reviewer's APPROVED on the exact SHA and a green check on that SHA. The merge commit message is the record.

### 7.3 Caps and stops instead of approvals

- **Spend caps in code:** The runner reads caps from the plan file and refuses to start a phase over its cap. The caps are the ones the operator approves.
- **Stop rules:** The lead stops a track and writes one entry in `docs/b2/blocked.md` when any of these happen.
  - A step needs money beyond the approved caps.
  - A live action is not on the approved list.
  - A new dependency is not on the approved list.
  - A change outside `docs/` is needed after B2.a starts.
  - The pilot shows a ceiling or a floor a second time.
  - P0 fails twice.
  - A section fails its go rules twice.
  - A live step fails twice.
  - A review is still open after 2 fix rounds on a branch that B2 needs.
- **Keep going:** A stopped track does not stop the others. The lead works on every track that does not depend on the blocked one.
- **No dialogs:** Agents never open a dialog after the approval. The operator reads `blocked.md`.
- **No prompts:** Every session runs in the `dontAsk` mode. An action the rules allow runs, and any other action is denied at once. A guard hook and fixed live scripts hold the limits in code. Phase 1 of the plan gives the full setup.

### 7.4 Records

- **Audit log:** `docs/b2/audit-log.md` gets one or two lines per ruling, phase start and phase end, with times from `date -u`.
- **Run log:** The runner writes its own log. Agents do not copy its numbers into docs by hand.
- **Memory:** The memory folder starts over with under 30 entries. Rulings that a lint, test or doc can hold go there instead.
- **Agent files:** A new `CLAUDE.md`, a lead persona, a builder, a reviewer and a guard hook come from the kit. The operator approves their exact text as part of the plan, because agents do not edit their own setup files.

## 8. Working in parallel with B1

B1 runs from the main checkout. Its clean check stops on any change outside `docs/` and `.claude/settings.json`, and `benchmark-phase.sh` stops on any change in `scripts/runs`. B1 uses the shared warehouse, Genie space, Aura instance and gateway. So B2 work follows these rules while B1 runs.

- **Separate worktree:** The B2 work lives in `~/projects/neo4j-field/semantic-pharma-b2` on branch `b2`, cut from the B1 run commit. Builder worktrees go in `~/projects/neo4j-field/semantic-pharma-b2-wp/`. Nothing is written inside the main checkout.
- **No credentials:** The B2 worktree has no `.env`. Any live call then fails at start instead of reaching B1's resources. pytest-socket already blocks network in tests.
- **No live calls:** No model call, no gateway call, no SQL on the warehouse or Fabric and no Aura call until B1 ends. A gateway call from B2 could hit a rate limit that counts as a B1 infra error.
- **No shared refs:** B2 work never moves a tag, never touches `main`, and never runs `git gc` or a prune while B1 runs.
- **No Docker:** Docker tests wait until B1 ends, to keep memory free on the machine.
- **Two heavy checks at once:** The fast-check script locks one of two slots, so builders do not slow the machine B1 runs on.
- **B1 done signal:** B1 counts as done when `phase-check.sh` prints `ALL PASS` for B1, or when its log ends in a stop. The lead then starts the live track.

**What is ready when B1 ends:** B1 takes about 3 to 7 hours. The offline build takes longer, and the design doc gives an estimate per step once it exists. The runner, the scorer, the layer changes and the cleanup can be far along when B1 ends. The questions and keys may still be in progress. The live track then starts with the federation check and the B1 re-score, which need only the SQL tool, the scorer and the B1 answer schemas.

## 9. Plan

Each step lists what it must deliver. The lead does not start a step before the steps it depends on pass.

### Phase A: finalize the plan (operator, now)

1. The operator reviews this revision. Section 12 records every decision.
2. B-1 builds the launch kit before the approval, because section 11 approves the kit's exact text. `docs/plans/fix-benchmarking-plan.md` Phase 1 gives the details.
3. The approval packet in section 11 is written.
4. The operator approves once.

### Phase B: offline build, during and after B1

| Step | Delivers | Depends on |
|---|---|---|
| B-1 Workflow | Kit files adapted: lead persona, builder, reviewer, guard hook, fast-check script, CI on `b2` and work branches. Built in Phase A, before the approval | A steps 1 and 2 |
| B-2 Design doc | `docs/b2/design.md`: scope, hypotheses, exposure table, skill list, matrix, route key format, pilot rules, holdout rules, scoring, failed-run rules, statistics, run plan, step estimates. Reviewed by a fresh reviewer and, if kept, a second model | A |
| B-3 Business spec | `docs/b2/business-spec.md`, compiled from the knowledge YAML, with the system of record for each fact and a freshness test. `docs/b2/data-dictionary.md`, generated from the manifest, with a leak grep test on both files | B-2 |
| B-4 Questions and keys | 40 questions and 8 dev questions, answer schemas with hop facts, route keys, reference SQL, second keys, misreadings, `w_answerable` and `tool_shaped` tags, neutral wording check, one generator change for all traps, key freshness test | B-3 |
| B-5 Layer changes | Metadata-only graph, certified query files used by both arms, fence and direct Fabric tool removed, one SQL tool over both catalogs | B-2 |
| B-6 B1 answer schemas | Typed schemas for the 20 B1 questions | B-2 |
| B-7 Scorer | Extractor, code compare, route score, scorer test suite | B-2 |
| B-8 Parity | One prompt template with the shared final-answer section, base tool parity tests, certified query parity test, item-level knowledge parity test, exposure table check | B-2, B-5 |
| B-9 Runner | `pharma-bench run`, plan file, manifest, caps, resume, sections, interleaved arm order, report on simulated scores | B-2 |
| B-10 Cleanup | Deletions and replacements in section 6, in small branches | B-9 for the run scripts |

### Phase C: after B1 ends

Steps C-5 and C-6 run offline, but they come after the pilot.

| Step | Delivers | Gate |
|---|---|---|
| C-1 B1 re-score | Agreement table, per-question spread for the power check | B-6, B-7, B1 done |
| C-2 Federation check | Metric views and Genie over the foreign tables, a recursive BOM walk, query time and cost. The design doc gets the time budget and the exposure table gets any missing feature | B1 done |
| C-3 Load and first deploy | New data loaded on both platforms, both layers built and deployed, Genie redeployed, Aura reset | B-4, B-5, C-2 |
| C-4 Dev pilot | 24 runs on the dev questions, scored, with the pilot rules applied. On a ceiling, B-4 reopens once, C-3 runs again and the pilot reruns once from the reserve | C-3, B-7, B-9 |
| C-5 Holdout draw and seal | Seeded draw of 8, the 32 eval questions committed, the 8 holdout questions kept in the git-ignored sealed folder with their hash recorded, holdout audit wired to layer merges | C-4 |
| C-6 Coverage check | Builders read the 32 eval question texts and fill knowledge gaps with general rules. The holdout audit passes | C-5 |
| C-7 Final deploy | Layers rebuilt and deployed, Genie redeployed, Aura reset, live key check passes | C-6 |
| C-8 Tag | Tag `b2-start` and the manifest, with every condition in section 5.4 met | C-7, B-8, B-9 |
| C-9 P0 | P0 passes its go rules at the tag | C-8 |
| C-10 B2.a | 120 runs, scored, audited, section report | C-9 |
| C-11 B2.b | 120 runs, scored, audited, section report | C-10 |
| C-12 Second model | 45 runs on the 5 drawn hard questions, scored and audited | C-11 |
| C-13 Write-up | Report with every table the design doc names, plus disclosures | C-12 |
| C-14 Hand-off | One SHA on `b2` for the operator to merge and push to `main` | C-13 |

## 10. Other ways to improve the benchmark

These go beyond the 40 questions. Each one names its cost.

- **Second model:** Run the arms on a cheaper model such as Sonnet 5.5. A layer may help a weaker model more than Opus 5.5. B2 runs a small version on 5 hard questions (section 5.8). A full run on all questions would be a later batch.
- **Failure labels:** An LLM tags each failed fact with a cause, such as wrong source, stale copy, missed key translation, wrong definition, wrong join, arithmetic, gave up or policy break. The labels only describe. They explain why an arm lost, which the scores alone do not.
- **Over-refusal:** Skills C6 and S6 measure how often a layer makes the agent refuse an allowed request. A layer that refuses more could win the refusal questions and still be worse.
- **Agent-side join:** A later batch could rerun the cross-source questions with W and N joining the two platforms in the agent, while D keeps federation. That prices the architecture choice, which B2 leaves out on purpose.
- **Genie alone:** Sending each question straight to Genie, with no outer agent, shows what the Databricks product does by itself.
- **Fresh data seed:** Generating B2's data from a new seed means values seen during the B1 build do not carry over. It conflicts with the seeded prior decisions in the knowledge files.
- **Reproducible bundle:** Commit one results bundle per batch: the manifest, the run records, the scores and the report. Anyone can then rebuild the report with one command.

## 11. The one approval

The operator approves this packet once. Everything inside it runs without another question.

- **Money:** The caps are $6 for the B1 re-score, $15 for the dev pilot, $25 for P0, $60 for each of B2.a and B2.b, $20 for the second model, and a $50 reserve for one pilot rerun, one P0 rerun or one resume. The total is $236. A pilot rerun after a ceiling or a floor uses the reserve. Once the reserve is used, a P0 rerun or a resume waits for the operator's go in `blocked.md`. The runner enforces each cap.
- **Live actions:** The approved live actions are:
  - regenerate the data
  - reload both warehouses
  - run the federation check on the benchmark warehouse
  - build and deploy both layers
  - redeploy Genie
  - reset Aura
  - grant the existing benchmark principals the reads on the `supply_demo` foreign catalog that the role policy allows, where B1's grants do not already cover them
  - start or stop the benchmark warehouse
- **Never:** Aura is never paused. Warehouse `1ad956697a680c71` is never touched. No teardown, no grant to a new principal and no resource delete. A resource here means a cloud resource, such as a warehouse, workspace, catalog, capacity, principal or Aura instance. Replacing tables in the benchmark schemas, the Aura reset and the Genie redeploy are approved live actions.
- **Dependencies:** No dependency beyond the library plan in `langgraph.md`. DuckDB and sqlglot are already present.
- **Git:** The lead commits on `b2` and on work branches, and pushes `b2` and work branches to `origin` so CI runs. The operator merges and pushes `main`.
- **GPT co-author:** Codex writes half the questions and keys the other half. This sends the business spec, the data dictionary, sample data and the holdout text to the GPT model through the Databricks AI Gateway on the `aws-partner-rk` workspace. Codex spend is billed on that workspace and sits outside the $236 cap. Section 5.3 bounds the number of Codex runs.
- **Agent setup:** The exact text of the new `CLAUDE.md`, the agent files, the permission file, the guard hook, the fixed live scripts, the fast-check script, CI, the launch script and the watcher. The approval record pins each pinned file by hash. The live scripts are not pinned, because their bodies merge later under review.
- **Bug fixes:** The approval counts as the discussion for every fix inside the approved plan. A fix that changes scope goes to `blocked.md`.
- **Memory reset:** The memory folder starts over.
- **Stop rules:** The list in section 7.3.

## 12. Decisions

**Made by the operator on 2026-11-26:**

- **Arms:** B2 keeps three arms, W, D and N. No knowledge-only arm.
- **Question count:** B2 has 40 scored questions, 32 eval and 8 holdout, plus 8 dev questions.
- **Freeze:** The tag goes on after everything is set up, including the questions.
- **Cross-source core:** The plan centers on questions that need both Databricks and Fabric, and on guiding the agent to the right source and across the sources.
- **Execution path:** Every arm sends SQL to Unity Catalog and reads Fabric through the `supply_demo` foreign catalog. The fence is removed.
- **Neo4j content:** The graph holds metadata only. It holds no Fabric data and no Databricks source rows.
- **Certified queries:** Arm D keeps its UC functions. Arm N stores the same certified SQL as graph nodes. At most a quarter of the scored questions may be answered by one certified query, and the report scores both groups.
- **Dev pilot:** A dev pilot runs before the holdout draw and the tag.
- **Run shape:** One P0 tests the changes, then the scored sections run. The operator first chose three sections, and on 2026-11-27 cut them to two.
- **Pushes:** The lead pushes `b2` and work branches. The operator pushes `main`.
- **Plain SQL:** The Databricks-only parts become hand-written `.sql` files. The parts built from the shared knowledge stay generated.
- **Graph model:** The model is stored once, as generic hand-written Cypher with dynamic labels.
- **Databricks output:** No generated Databricks output is committed. The deploy builds it.
- **Second model:** A second model runs only on 5 hard questions, as a small side comparison.
- **Not chosen:** B2 has no explicit twins, no bridge set of old questions and no agent-side join variant.
- **Terraform:** The infrastructure never moves to Terraform.

**Made by the operator on 2026-11-27:**

- **B1 size:** B1 runs 180 runs in 3 blocks of 60.
- **Permission mode:** Every B2 session runs in the `dontAsk` mode, so no prompt can appear.
- **Bug fixes:** The one approval covers every fix inside the approved plan. The operator removed the "discuss every bug fix first" line from the user-level `CLAUDE.md`.
- **No dialogs:** After the approval, agents write questions and blocks to `docs/b2/blocked.md` and never open a dialog. The B2 `CLAUDE.md` replaces the routing of questions to sem1, which is shut down.
- **One lead:** The B2 lead replaces sem1 to sem4, fab1, fab2, rez, doq and olliz for B2 work.
- **Review refinements:** The operator accepted olliz's refinements: the B1 facts, H6 as a gap of gaps, neutral fact prompts with a quote check, a pilot floor, the power formula, descriptive-only small groups, a double `w_answerable` tag, partial D route scores, the run setup in the manifest, cached token counts, Genie call counts, pre-registration before the pilot and the win, tie and loss counts.
- **Two sections:** B2 runs two scored sections, B2.a and B2.b. This replaces the 2026-11-26 choice of three.
- **Second model:** The second model stays on 5 hard questions as a side check. A full 40-question section was not chosen.
- **Fix-the-fixes items:** The operator asked for four more changes that add no gate: strict counts main facts only, runs stay at one worker, the holdout stays out of git and the second extractor measures agreement only.
- **GPT co-author:** GPT through Codex writes half the questions in every skill, and each model keys the other's questions. Codex may write scratch files and `/tmp`. A read-only Codex was not chosen, because Codex needs to write its question files and DuckDB scratch.
- **Plan review:** The operator accepted all 16 of olliz's findings on the plan. The operator reworded the user-level "ask first" rule so an approved plan covers work inside it.
- **Design draft contradictions:** On 2026-11-27 the operator accepted fixes for all 11 contradictions the design draft found. The merge hash is the pre-registered one, and named slot fills are not deviations. A second floor stops like a second ceiling. A ceiling or floor reruns the pilot once from the reserve. A slow dev question gets one rewrite, and one that needs a new trap is dropped. The H1 subgroup table is descriptive. Dedupe clashes alternate between the authors. The draft is the lead's Phase 2 starting doc.
- **Five design changes:** On 2026-11-27 the operator accepted olliz's five changes to the design draft, before it merges. B2 asks two core questions: layer against warehouse, and Databricks against Neo4j. H2 adds an equivalence reading at plus or minus 0.10, outside Holm's correction. The report adds descriptive D against N tables, layer-use measures for both layer arms and a split of arm D runs by Genie use. One marginal cost rule covers every arm, with platform fixed costs on a separate line. The report names every arm D feature that federation removes. A B-8 test proves that every knowledge item reaches both layer arms or sits on a committed list.
- **Rulings on the five changes:** On 2026-11-27 olliz's review ruled on four points. H2 names one of four fixed outcomes, and neither test outranks the other. H2 is two-sided, names the arm that leads and keeps Holm's family at three comparisons. The parity list is `semantic/shared/parity/not_expressible.yaml`, under the gap-fix rule, the leak check and the tag manifest. The turns measure counts turns before the first data call on both arms.
- **Distinct needs and author rules:** On 2026-11-27 the operator chose to apply the distinct-needs rule to all 48 questions, dev included, which resolves C-12. The operator also chose to write the validator's exact dev skill and hop rules into brief sections 5.1 and 5.2, so an author who follows the brief passes the validator.
- **Third brief review:** The operator accepted all 14 of olliz's third-review findings. The `spec` key source is narrowed so plain warehouse keys keep the live check. Policy facts get their own key source, because no query produces them. Codex gets 3 rekeys, because each revision batch after keying changes questions the other model must key.
- **Codex brief review:** The operator accepted all 20 of olliz's findings on the Codex brief. The schema docs are replaced by a generated data dictionary, because they hold experiment 1 content and a hand-cleaned copy could not be proved clean. Each question may have hop queries, the policy cite is a supporting fact, the knowledge files can supply a key, decoy lists are unioned and Codex gets revision runs.

**Still open:** No decision is open. The plan is ready for the one approval in section 11.

## 13. Risks

- **Question authoring is the long pole:** 48 questions with two keys and two route keys each is the largest step. The lead runs B-5 to B-9 in parallel to keep the rest moving.
- **New traps change the data:** A new trap changes the manifest, so both warehouses reload and both layers rebuild. One generator change for all traps, plus at most one after the pilot, keeps that to two reloads.
- **Federation limits:** A metric view, a Genie query or a recursive walk may fail or run slowly over the foreign tables. The federation check finds this before any question is final. A slow federated read raises the cost per run, which the reserve covers once.
- **Genie SQL:** Genie may not report its SQL for every answer. Route scores for those runs are then missing, and the report counts them.
- **Pilot noise:** 8 dev questions with one run each give only a rough spread. The design doc treats the pilot figure as a check, and B1 gives the W gaps.
- **Tuning through gap fixes:** Builders who read the eval questions may write knowledge that fits them too closely. The review rule in section 5.4 and the H6 check guard against it, but 8 holdout questions only catch a large effect.
- **Long run time:** Two sections take 4 to 9 hours, because runs go one at a time so the SQL audit can attribute each run's SQL.
- **Scope creep:** The cleanup can grow without end. Section 6 is the full list. Anything else goes under "Later" in the audit log.

## 14. Changes

### 14.1 From revision 3

- **B1 facts:** B1 now has 180 runs. The re-score needs 180 extractions, its cap falls to $6 and the total cap fell to $296 at that point. The two-sections bullet below supersedes that total.
- **Tuning check:** H6 now compares each layer's gap over W on eval and holdout, so the holdout's difficulty does not count as tuning.
- **Extraction:** Facts reach the extractor as neutral prompts, and code checks every quote against the answer.
- **Pilot:** The pilot now checks for a floor as well as a ceiling, and every pilot rule triggers one fixed action.
- **Pre-registration:** The design doc's hash is recorded when it merges, before the pilot. Filling a named slot is logged with a new hash, and any other later change goes in a deviations list.
- **Statistics:** The power formula is shown. Small groups are descriptive only. The report adds win, tie and loss counts.
- **Tags and routes:** The author and the key checker both tag `w_answerable`. Arm D's route scores are reported as partial.
- **Cost and setup:** The manifest pins the run setup. The report adds cached token counts and Genie call counts.
- **Strict score:** Strict now counts main facts and needed refusals only. Hop facts stay in the fact score. A policy break scores 0 on strict.
- **One worker:** The 2-worker P0 pass and 2-worker sections are gone, because the SQL audit attributes SQL by principal and time window. P0 is 24 runs, and the total was 453 runs at that point. The two-sections bullet below supersedes that total.
- **Seal:** The holdout never enters git. It stays in a git-ignored folder, and the manifest pins its hash.
- **Second extractor:** It measures agreement only and never changes a score.
- **Two sections:** The operator cut the scored runs to B2.a and B2.b. Repeats barely narrow the ranges, so the third section mainly served the drift check. This saves $35 to $54 and 2 to 4.5 h. The total is 333 runs and the total cap is $236.
- **GPT co-author:** Sections 5.3 to 5.5, 5.7, 7.1 and 11 add GPT as the second question author, cross-keying and the author field.
- **Codex review of the brief:** Codex's own notes on the brief are applied. Each author writes 24 questions, not 28. S7 fills a Databricks slot, and a C6 hop count follows the full request. Both authors get the validator and four example kinds. Codex gets a fourth revision run for slow dev questions, and fallback questions get a Claude key only if Codex's keying fails.
- **Codex launch review:** olliz's 10 findings on the Codex launch are applied. Auth failures stop instead of handing GPT's half to Claude, a run succeeds only when the validator passes, ug and Codex versions are pinned and the seal hash covers only the holdout subfolder.
- **Design draft contradictions:** The 11 contradictions in the design draft's section 15 are resolved in this file, the plan and the brief. Section 12 lists the choices.
- **Third brief review:** olliz's 14 findings on the brief, sections 5.3 to 5.5 and the plan are applied. A fact is `spec` only when its query reads the knowledge catalog, policy facts get `key_source: policy`, the live check uses each fact's tolerance, S7 is left out of route metrics and Codex gets 3 rekeys. The DuckDB script turns off file access before a query runs, and both keys record their reading.
- **Codex brief review:** olliz's 20 findings on the Codex brief are applied. Section 5.3 adds the data dictionary, the allow list worktree, the per-author mixes and the new Codex budget. Section 5.5 adds hop queries, spec-only facts, fact pairing and decoy unions.
- **Second plan review:** olliz's second 16 findings are applied. Codex reads from a sparse worktree, runs with a clean `CODEX_HOME` and has a run budget with a Claude fallback. Section 11 defines a resource. The pilot rules say which author acts.
- **Plan review:** olliz's 16 findings on the plan are applied. Section 7.2 adds the line budget ratchet and the scope fence. Phase A now builds the launch kit before the approval. Totals from earlier bullets that the two-sections bullet replaced are marked.
- **Process:** Section 7 adds the watcher and the `dontAsk` setup. Section 11 lists every setup file and the bug-fix rule. Section 12 records the 2026-11-27 decisions.

### 14.2 From revision 2

- **Question count:** The operator cut the set to 40 scored questions, 32 eval and 8 holdout, plus 8 dev. Section 5.7 shows why: going from 32 to 48 eval questions sharpens detection by only about 0.03, and a ceiling matters more than the count.
- **Cross-source core:** Revision 2 had one cross-platform skill with 8 questions. Revision 3 has six crossing skills, C1 to C6, with 24 questions, plus a skill for when one source is enough.
- **Execution path:** Revision 2 kept B1's split, where only arm D read Fabric through federation. Revision 3 sends every arm through the foreign catalog and removes the fence, so a gap comes from guidance and not from the engine.
- **Neo4j content:** Revision 2 kept arm N's copy of the Fabric supply network. Revision 3 makes the graph metadata only.
- **Certified queries:** Revision 2 kept mirrored tools that did whole walks in one call. Revision 3 shares one set of certified `.sql` files between the arms and caps `tool_shaped` questions at a quarter.
- **Route scoring:** Revision 3 adds route keys, hop counts, hop facts, route recall, decoy use and a count of how each run crossed.
- **Crossing traps and budget:** Revision 3 plants traps at the crossings and requires each reference query to fit the federation time budget.
- **Dev pilot:** Revision 3 adds a pilot on dev questions before the holdout draw, to catch a ceiling, measure the spread and check the turn limit.
- **Quality checks:** Revision 3 adds a shared final-answer section, a neutral wording check, failed-run rules fixed before the tag and an interleaved arm order.
- **Plan steps:** Revision 3 adds the federation check, the layer changes and the pilot. It moves the holdout draw and the coverage check after the pilot.
- **Money:** The total cap falls from $370 to $300.

### 14.3 From revision 1

- **Freeze order:** Revision 1 froze the knowledge before the questions, but it also planted new traps after the questions. That changed the data after the freeze. Revision 2 freezes once, after everything, as the operator asked.
- **Holdout:** Revision 1 dropped the holdout. Revision 2 draws one at random, seals it and keeps the holdout audit.
- **Arm K:** The operator removed arm K. The scope section now says what the W gap mixes.
- **Layer-only facts:** Revision 1 criticized B1's three KL-only questions, then planned a matrix where many skills depend on layer-only facts. Revision 2 tags each question `w_answerable` and reports both groups.
- **Difficulty target:** Revision 1 aimed for arm W to get a third to a half right. That could only be checked by running the scored questions, which is tuning. Revision 2 keeps difficulty as a design aim only.
- **B1 size:** Revision 1 said B1 had 180 runs when it had 300. On 2026-11-27 the operator cut B1 to 180 runs, in 3 blocks of 60.
- **Cost:** Revision 1 left out the wall cost and the extraction cost. Revision 2 uses the B1 plan's basis.
- **Dev keys:** Revision 1 ran P0 on dev questions that have no keys, so it could not test the scorer. Revision 2 adds keyed dev questions.
- **B1 re-score:** Revision 1 missed that the new scorer needs typed schemas for the 20 B1 questions. Revision 2 adds a step for them.
- **Mixed model:** Revision 1 planned a mixed model, which needs a library outside the approved list. Revision 2 drops it.
- **Workers:** Revision 1 assumed 4 workers without a measurement. Revision 2 runs one at a time unless P0 shows 2 workers are safe.
- **Outside service:** Revision 1 sent content to `ask-codex` without listing it for approval. Revision 2 lists it in section 11. On 2026-11-27 the operator struck it, because the guard blocks `ug codex` and the GPT cross-keying already gives a second model's check.
- **Warehouse and Aura:** Revision 1's approval packet did not say that Aura is never paused or that warehouse `1ad956697a680c71` is never touched. Revision 2 says both.
