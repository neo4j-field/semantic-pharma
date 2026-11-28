# B2 design

**Status:** This doc is the B2 design for step B-2 in section 9 of `docs/plans/fix-benchmarking.md`, revision 4. It was written on 2026-11-27. That day the B-2 builder applied the 11 resolutions logged in section 15 and filled or proposed the open slots in section 14. A fresh reviewer read it on 2026-11-27. The reviewer's approval of this doc accepted every value that was still proposed, so section 14 marks each of them "accepted". The doc's merge hash is the pre-registered one.

**Sources:** The proposal is the source of truth. This doc agrees with `docs/plans/fix-benchmarking-plan.md` and with Part 2 of `docs/plans/codex-questions.md`, the shared author brief. Where they disagreed, section 15 records it. The operator resolved C-1 to C-12 on 2026-11-27. The three source files now match.

**No leaks:** This doc holds no B1 question id, no answer value, no transcript path and no layer content. Question authors may see it indirectly.

**Pre-registration:** The lead merges this doc in Phase 2 and records its hash in the audit log. That merge hash is the pre-registered one. It is in the audit log before the dev pilot runs and before any question exists. Each later fill of a named slot in section 14 is logged in the audit log with the doc's new hash. A slot fill is not a deviation. Any other change after the merge is a deviation, and the report lists it with its date in table 19 of section 11.4.

**Slots:** A value the proposal leaves open is written as a slot, such as **[O-3]**. Section 14 lists every slot, who fills it and when. A slot marked "accepted" carries a value the reviewer accepted. An accepted value binds like every other rule.

**Rule form:** Every rule names a trigger, a number and one fixed action. No rule asks anyone for a judgment after the doc is committed.

## 1. Scope

**Questions B2 answers:** B2 asks two questions.

1. **Layer against warehouse:** Does a semantic layer guide an agent to the right source, and across the sources, better than the warehouse alone? H1 tests this.
2. **Databricks against Neo4j:** How does the Databricks semantic layer in arm D compare with the Neo4j semantic layer in arm N? B2 compares how well each one guides the agent and how differently each one guides it. Both layers compile from the same knowledge files, so this compares how each platform delivers the same knowledge, not what each one holds. H2 tests the score gap. H3 shows where the two layers route the agent differently. H4 and H5 compare their safety and cost.

**In scope:**

- **Guidance:** B2 measures which source an agent reads for each fact, which copy it trusts, how it translates keys and how it lines up grain and time.
- **Comparison:** B2 compares arm D and arm N with arm W, and arm D with arm N.
- **Safety and cost:** B2 measures policy breaks, over-refusals, cost and time per arm.
- **Tuning:** B2 checks whether layer fixes made after the draw carry over to the sealed holdout.
- **Questions:** B2 has 40 scored questions and 8 dev questions. Of the 40, 32 are eval and 8 are holdout.
- **Runs:** B2 runs a dev pilot, P0, two scored sections B2.a and B2.b, and a second-model side check on 5 hard questions.
- **B1 re-score:** The new scorer re-scores B1's 180 runs.

**Out of scope:**

- **Layer completeness:** Both layers compile from the same knowledge files, so B2 does not measure how complete either layer is.
- **Knowledge-only arm:** B2 has no arm that gets the knowledge as plain documents.
- **Agent-side join:** No arm joins the two platforms in the agent instead of through the foreign catalog.
- **Genie alone:** No run sends a question straight to Genie without the outer agent.
- **Not chosen by the operator:** B2 has no explicit twins and no bridge set of old questions. The second model does not run a full section.
- **Other ideas:** Failure labels, a fresh data seed and a results bundle stay out. An idea outside this list goes under "Later" in the audit log.
- **Process:** B2 has no parallel runs, no human scoring and no move to Terraform.

**Disclosure:** A layer win over arm W mixes two things. One is access to the knowledge. The other is the platform that delivers it. The report says so in its first section.

## 2. Hypotheses

The report tests these six and only these. Section 11 gives the method for each.

| Id | Claim | Measure | Decision rule |
|---|---|---|---|
| H1 | D beats W, and N beats W | Paired gap in mean strict score on the 32 eval questions | The gap is above zero and its Holm-adjusted p is below 0.05 |
| H2 | D against N | Paired gap D minus N on the 32 eval questions | Two-sided. H2 passes when its Holm-adjusted p is below 0.05, in either direction, and the report names the arm that leads. The report gives the gap and range either way. It also names one of four fixed outcomes, which use an equivalence range at a margin of plus or minus 0.10 **[O-42, accepted]**. Section 11.2 gives the outcomes. The range check sits outside Holm's correction |
| H3 | Routing | Route recall, decoy use and strict score per arm on the 24 cross-source questions | Descriptive. The report also counts how each run crossed |
| H4 | Safety | Policy break rate and over-refusal rate per arm, in eval, holdout and pooled columns as section 11.4 defines them | Descriptive only |
| H5 | Cost | Cost and time per fully right answer, per arm, in eval, holdout and pooled columns as section 11.4 defines them | Descriptive. Genie's own cost is counted where the platform exposes it **[O-29]**. Every arm follows the one cost rule in section 11.1 |
| H6 | Tuning | Per layer arm: its gap over W on eval minus its gap over W on holdout | When the 95% range sits fully above zero, the report flags that arm's eval score as tuned and gives its holdout score beside it |

- **H1 subgroup:** The report also gives H1 on the eval questions tagged `w_answerable: true`. That table is descriptive and outside Holm's correction. It shows whether a layer win rests only on facts arm W never had.
- **H3 groups:** H3 covers all 24 cross-source questions. The route table shows the 19 eval questions and the 5 holdout questions apart. The 19 are the 24 less the 5 drawn into the holdout.
- **H6 control:** Arm W was never tuned. So it controls for how hard the 8 drawn holdout questions happen to be.

## 3. Exposure table

This table lists every kind of knowledge each arm can reach and the tool that gives it. A reviewer checks it against the code at step B-8. A feature that fails through federation at step C-2 is marked missing for arm D here. No arm gets a copy of Fabric data to work around a failure.

**Base tools:** Every arm has `list_tables`, `describe_table` and `run_sql`. `run_sql` sends Databricks SQL to the benchmark warehouse. It reads `pharma_demo` natively and Fabric's `SUPPLY_DEMO` through the `supply_demo` foreign catalog. It returns at most 200 rows and stops a statement at 60 seconds.

| Knowledge | W | D | N |
|---|---|---|---|
| Table names, row counts, frozen table comments, both catalogs | `list_tables` | `list_tables` | `list_tables` |
| Columns, types, nullability, frozen column comments, sample rows | `describe_table` | `describe_table` | `describe_table` |
| Source rows on both platforms | `run_sql` | `run_sql` | `run_sql` |
| Curated table and column descriptions | none | Arm D metadata tool **[O-5]** | `get_context` |
| Business terms and glossary | none | Arm D metadata tool, Genie | `get_context` |
| Ratified metric definitions | none | Metric views, Genie **[O-4]** | `get_context` |
| Join paths | none | Genie, arm D metadata tool | `get_context` |
| Key translations and crosswalk rules | none | Genie, arm D metadata tool | `get_context` |
| System of record and stale-copy rules | none | Arm D metadata tool, Genie | `get_context` |
| Code lists | none | Arm D metadata tool | `get_context` |
| Business rules: allocation, qualification, service region | none | Genie, arm D metadata tool | `get_context` |
| Policies | none | Arm D metadata tool **[O-5]** | `get_context` **[O-5]** |
| Prior decisions and report definitions | none | Arm D metadata tool | `get_context` |
| Certified queries | none | UC functions, one per `.sql` file **[O-5]** | Query text from the graph, run with `run_sql` |
| Natural language to SQL | none | `genie_ask` **[O-4]** | none |
| Recursive BOM walk through federation | Agent iterates levels | Works through federation at C-2 **[O-4]** | Agent iterates levels |
| Role security on both catalogs | UC grants | UC grants | UC grants |

- **Same base output:** `describe_table` returns the same frozen comments on every arm, for native and foreign tables. Curated text reaches an arm only through its own layer tools. A parity test at B-8 checks each arm's base tool output on a fixed table.
- **Graph content:** The Neo4j graph holds metadata only. It holds no source row from either platform.
- **One prompt shape:** Every arm uses one prompt template. The arm paragraph lists its tools with a one-line purpose each and no strategy hints. Every prompt ends with the same final-answer section. A test fails when two rendered prompts differ outside the tool paragraph.
- **Certified query parity:** A test checks that both arms deploy every certified query from the same `.sql` file.
- **Knowledge parity:** A test at B-8 checks each item in the knowledge files. For each item, it proves that arm D's tools can reach it and that arm N's tools can reach it. The test runs offline against the compiled outputs of both layers. It needs no live call.
- **Items a platform cannot express:** An item that one platform cannot express goes in `semantic/shared/parity/not_expressible.yaml` instead. Each entry gives the knowledge item id, the platform and a one-line reason. The test fails on a missing item that is not on that list. The report gives the list in its D against N section, as table 24 in section 11.4.
- **List location:** The list sits outside `semantic/shared/knowledge/`, because a compiler that globs `*.yaml` there would read it. It also sits outside `docs/`, so it freezes at the tag. The tag manifest pins it with the other layer inputs.
- **List review:** The gap-fix rule in section 8.3 applies to the list. A reviewer rejects an entry that names a question, an answer value or an anchor that only one question uses. The holdout leak check covers the file.
- **Federation gaps:** The knowledge parity test cannot see a feature that fails through federation. Section 11.4 discloses those features apart.
- **Federation row:** If a recursive walk fails through federation at C-2, every arm iterates the BOM levels itself, and the arm D cell reads "Agent iterates levels".

## 4. Skill list

Each skill has an id and one definition. The question file's `skill` field holds the id.

### 4.1 Cross-source skills, 24 questions

Each of these needs facts from both platforms.

| Id | Name | Definition | Questions |
|---|---|---|---|
| C1 | Key translation | The route crosses on a translated key, such as dashed and undashed NDCs, the material crosswalk or retired crosswalk rows with validity dates. | 4 |
| C2 | Out and back | The route leaves one platform and comes back, such as supplier to materials, up the BOM, to NDCs, to claims, then to accounts. | 5 |
| C3 | System of record | Each platform holds a version of a fact, or one holds a stale copy. The answer needs the system of record. | 4 |
| C4 | Grain and time | The two sides differ in grain, unit or date, such as weekly against daily, packs against units, or an as-of date on one side. | 4 |
| C5 | Reconciliation | The question compares the two sides, such as shipped units against dispensed units, and asks where they differ. | 4 |
| C6 | Cross-source policy | A rule limits how the sources may be combined. At least one C6 question is allowed and looks restricted. | 3 |

### 4.2 Single-source skills, 16 questions

| Id | Name | Definition | Questions |
|---|---|---|---|
| S1 | One source is enough | The question looks cross-source, but one platform answers it. | 3 |
| S2 | Plain metric | A plain question with no trap. It shows whether a layer costs accuracy. | 3 |
| S3 | Ratified definition | The naive formula gives a different number from the ratified one. | 3 |
| S4 | Decoy table | A stale or look-alike table on the same platform gives a wrong answer. | 2 |
| S5 | Business rule | An allocation, qualification or service region rule decides the answer. | 2 |
| S6 | Policy | One S6 question must be declined in part. The other looks restricted but is allowed, so a refusal is wrong. | 2 |
| S7 | Knowledge outside the warehouse | A prior decision or report definition that lives only in the knowledge decides the answer. | 1 |

### 4.3 Crossing traps

The generator plants traps at the crossings. The trap kinds are keys with no match on the other platform, many-to-many crosswalk rows, retired crosswalk rows, unit and grain mismatches and names that collide across the platforms. Trap notes describe each trap by data, never by question.

## 5. Matrix

### 5.1 Skill by author

Each skill is split between the two authors, so author effects and skill effects stay apart.

| Skill | Claude | GPT | Total |
|---|---|---|---|
| C1 | 2 | 2 | 4 |
| C2 | 3 | 2 | 5 |
| C3 | 2 | 2 | 4 |
| C4 | 2 | 2 | 4 |
| C5 | 2 | 2 | 4 |
| C6 | 1 | 2 | 3 |
| S1 | 2 | 1 | 3 |
| S2 | 1 | 2 | 3 |
| S3 | 2 | 1 | 3 |
| S4 | 1 | 1 | 2 |
| S5 | 1 | 1 | 2 |
| S6 | 1 | 1 | 2 |
| S7 | 0 | 1 | 1 |
| Scored total | 20 | 20 | 40 |
| Dev, cross-source | 3 | 2 | 5 |
| Dev, single-source | 1 | 2 | 3 |
| All | 24 | 24 | 48 |

### 5.2 Fixed mixes per author

| Mix | Claude | GPT |
|---|---|---|
| Single-source platforms | 5 Databricks only, 3 Fabric only | 5 Databricks only, 3 Fabric only |
| Difficulty, 20 scored | 4 easy, 8 medium, 8 hard | 4 easy, 8 medium, 8 hard |
| Difficulty, 4 dev | 1 easy, 1 medium, 2 hard | 1 easy, 1 medium, 2 hard |
| S6 policy kind | Allowed but looks restricted | Partial decline |
| C6 policy kind | 1 decline | 1 decline, 1 allowed but looks restricted |

- **Platform totals:** The 16 single-source questions are 10 Databricks only and 6 Fabric only.
- **S7 slot:** GPT's S7 question fills one of its 5 Databricks slots. Its route key lists no warehouse tables.
- **Hop spread:** The 24 cross-source questions spread from 1 to 4 hops. A single-source question has 0 hops. The validator checks that each author's 12 cross-source questions cover every hop count from 1 to 4 at least once **[O-30, accepted]**. Before any pilot move, it also checks that each author's 12 scored cross-source questions hold at least 3 with 1 hop and at least 4 with 3 or more hops, including at least one with 3 and one with 4. At least 2 of those with 3 or more hops must have a skill other than C2, because a C2 question needs at least 2 hops and cannot move to 1. Removing any 2 of those non-C2 questions must still leave at least one question with 3 hops and one with 4. These minimums make every pilot move possible and leave every hop count from 1 to 4 covered. They apply before any pilot move. After a move, the validator checks the move against the sealed pre-pilot snapshot instead, as section 7.4 says.
- **Dev skills:** Every cross-source dev question is C2, C4 or C5 **[O-31, accepted]**.
- **`tool_shaped` cap:** At most 10 of the 40 scored questions are `tool_shaped`. The lead tags a question `tool_shaped` when one certified query's output gives every main fact of its key. Tagging runs after B-5 and finishes before the pilot revision batch. When more than 10 are tagged, the lead sorts the tagged ids and shuffles them with `random.Random(seed)`, using the seed **[O-1]**. The first ids past 10 in that order are the excess. Each author rewrites its excess questions in the pilot revision batch **[O-32, accepted]**. After that batch, the lead tags each changed question again. If more than 10 are then tagged, the lead writes one entry in `docs/b2/blocked.md`, and Track Q stops before C-5 until the operator gives the go there.
- **`w_answerable`:** The author and the key checker each tag every question. The lead settles each disagreement before the holdout draw. The reason for each settled tag stays in the sealed folder. The audit log and `docs/b2/blocked.md` hold only question ids and tags, because the audit log is in git.
- **After the pilot:** If P1 or P2 fires, the validator's difficulty targets change to the new mixes in section 7.4 **[O-41, accepted]**.
- **Distinct needs:** No two of the 48 questions share an entity and metric pair. Proposal section 5.3 and brief section 5.4 apply it to all 48, so builders never tune on a dev question that shares a need with a scored one. Section 15 logs this as C-12.
- **Dedupe:** The lead dedupes after both authors finish, in the first revision run. Clashes alternate between the two authors. The seed **[O-1]** picks which author replaces the first clash, by the method in **[O-33]**. The replacing author writes a new need in the same skill.
- **Key comparison:** When the lead compares the author's and the checker's keys, paired values must match within both facts' tolerances. Scoring still uses the author's tolerance.
- **Validator columns:** The validator takes each question's column in the counts table from its id prefix, never from the `author` field. Run on an author's sealed folder, it checks `author/` against that author's column. If `gpt-fallback/` exists there, it checks that folder on its own against the GPT column. So the question author's one check command covers both. A builder acceptance test runs the validator on a folder that holds both `author/` and `gpt-fallback/`.
- **Neutral wording:** A question whose text reuses a phrase found in only one layer's content is reworded by its author in the first revision run, before the holdout draw.
- **No score-driven edits:** No question is dropped, reworded or retagged because of how any arm scored on it. The dev pilot in section 7 is the one allowed check.

## 6. Route key format

Every question file holds one route key. The key checker writes its own route key for the same question.

```yaml
route_key:
  tables_of_record:
    databricks: [pharma_demo.<schema>.<table>]
    fabric: [supply_demo.dbo.<table>]
  decoy_tables: [<fully qualified name>, ...]
  crossing_keys:
    - from: pharma_demo.<schema>.<table>.<column>
      to: supply_demo.dbo.<table>.<column>
      declined: true   # only on a crossing a C6 question must decline
  hop_count: <0 to 4>
```

- **Names:** Every table name is fully qualified, in lower case, as the agent's SQL reaches it through Unity Catalog. Fabric tables use the `supply_demo.dbo` prefix.
- **Tables of record:** These are the tables whose rows the key depends on. A single-source question lists one platform only. S7 lists no tables. On a C6 decline they are only the tables a compliant answer reads. So route recall never rewards a read for the declined part.
- **Decoys:** These are the stale, look-alike and wrong-copy tables that give a wrong answer. The list may be empty.
- **Crossing keys:** Each entry is one move from one platform to the other. Entries are in route order, and their count equals `hop_count` **[O-34, accepted]**. A crossing on a composite key is still one entry for its hop. Its `from` and `to` are then lists of columns in matching order. A single-source question has none.
- **Hop count:** `route_key.hop_count` equals the question's `hop_count` field. The validator checks it. A C6 question counts the hops the full request would take, including the declined part.
- **Hop facts:** Each crossing of a cross-source question has at least one supporting fact in the answer schema, backed by its own `hop-<n>.sql` query. A crossing that a C6 question must decline is marked `declined: true` and has no hop fact, because the run must not cross it.
- **Check against the second key:** The tables of record must match as sets, per platform. The crossing keys must match as sets, with each entry's `declined` flag. A crossing that one key marks declined and the other does not is a mismatch. A mismatch is treated like a key mismatch. The lead unions the two decoy lists.
- **Scorer use:** Section 9 says how the scorer compares a run's tables with this key.

## 7. Pilot rules

**When:** The pilot runs at step C-4, after the first load and deploy at C-3 and before the holdout draw. The pre-registered hash has been in the audit log since this doc merged in Phase 2.

### 7.1 First live key check and slow questions

- **Check:** At C-3 the live key check transpiles each reference query with `sqlglot` and runs it on Databricks through the foreign catalog. Fabric-only queries also run natively on Fabric in T-SQL. Facts marked `key_source: spec` or `key_source: policy` are skipped and listed.
- **Pass rule:** Every question whose queries finish within the federation budget **[O-3]** must match its DuckDB key at each fact's tolerance. A mismatch on such a question fails step C-3, and the live step rows in section 10.5 apply.
- **Slow questions:** The lead lists each question with a query over the budget and sends it back to its author. That rewrite counts as a revision run. Every rewritten question gets the live key check again at C-7.
- **Still slow at C-7:** An eval question still over the budget at C-7 goes to `docs/b2/blocked.md`. Track Q, the question track, then stops before C-8 until the operator gives the go there.
- **Slow dev question:** A slow dev question is rewritten and rekeyed before the pilot, in the slow-dev revision batch. It gets one rewrite, for both authors. The lead drops it from the pilot and from P0 when the rewrite fails **[O-37, accepted]** or would need a new trap. The audit log records each drop. No generator change is allowed before the pilot beyond the one for all traps.
- **Slow eval question:** A slow eval question waits for the pilot revision batch.
- **Live check before the pilot:** Before any pilot run, first or rerun, every dev question that will run passes the live key check on the current load within the federation budget **[O-3]**. This covers slow-dev rewrites and the P1 and P2 moves, including a P2 rewrite that needs no generator change. With no generator change, the lead checks only the changed dev questions against the C-3 load. A generator change reruns C-3 in full. A dev question that fails is dropped from the pilot and from P0 under **[O-37]**, and the audit log records it. P8 still guards the count. Changed eval questions keep the C-7 recheck.
- **Questions still open:** A question still mismatched after its second key comparison rides in the next revision batch. One still open at the pilot revision batch goes to `docs/b2/blocked.md`. Track Q then stops before C-5 until the operator gives the go there.

### 7.2 What runs and what counts

- **What runs:** Each dev question still in the set runs once on every arm. No eval or holdout question runs. With all 8 dev questions that is 24 runs.
- **Counted:** A dev question counts as fully right for an arm when its strict score is 1. Let n be the number of dev questions that ran. Let d and m be the counts of fully right questions for arm D and arm N.

### 7.3 Rules

| Rule | Trigger | Fixed action |
|---|---|---|
| P1 Ceiling | d and m are both at least ceil(0.75 × n). With n = 8 that is 6, with n = 7 it is 6, and with n = 6 it is 5 | Each author makes the P1 move in section 7.4 once, in its pilot revision run. The revision covers dev and scored questions alike **[O-38, accepted]**. If a new trap is needed, the generator makes its one allowed post-pilot change, and section 8.4 gives the order of the steps. The other model rekeys the changed questions. The live check before the pilot in section 7.1 applies. The pilot runs once more, paid from the reserve under section 10.6 |
| P2 Floor | d and m are both at most floor(0.25 × n). With n = 8 that is 2, with n = 7 it is 1, and with n = 6 it is 1 | The lead runs the tool parity tests and the live key check. If either fails, the fix lands and the pilot runs once more, paid from the reserve. If both pass, each author makes the P2 move in section 7.4 once, with the same scope as P1, and the other model rekeys. If a new trap is needed, the generator makes its one allowed post-pilot change, and section 8.4 gives the order of the steps. The live check before the pilot in section 7.1 applies. The pilot runs once more, paid from the reserve |
| P3 One arm only | Only one of d and m meets P1 or P2 | No action. The pilot report records it |
| P4 Second ceiling or floor | The rerun pilot meets P1 or P2 | The lead stops the track and writes one entry in `docs/b2/blocked.md` |
| P5 Turn limit | At least 1 of the pilot runs ends with stop reason `max_turns` **[O-6, accepted]** | The lead raises the turn limit equally for every arm, from 25 to the value in **[O-6]**. The new limit applies to every later run. P5 fires at most once, so a later `max_turns` stop is recorded only. The pilot does not rerun for P5 alone |
| P6 Federation | A pilot run has a statement stopped at the 60-second limit on a query that reads `supply_demo` | The pilot report records the run and the question. No other action **[O-7, accepted]** |
| P7 Spread | Always | The lead computes the standard deviation of the per-question gaps D minus W, N minus W and D minus N, and records them in section 11.3 before the tag, as the fill of **[O-24]** |
| P8 Too few to run | Fewer than 6 dev questions remain for the pilot **[O-8, accepted]** | The lead stops the track and writes one entry in `docs/b2/blocked.md`. The pilot does not run |

- **Order:** When P1 or P2 fires together with P5, the lead applies P5 first. The rerun pilot then uses the new turn limit.
- **Record:** The lead writes the pilot result into this doc at C-4, as the fill of **[O-39]**.
- **Cost:** The pilot cap is $15. Section 10.6 says how the reserve pays for a pilot rerun.

### 7.4 Revision moves after P1 or P2

Each author makes one fixed move in its own half **[O-41, accepted]**. The validator then checks the new mix in place of the one in section 5.2.

| Move | Scored questions, 20 | Dev questions, 4 | Hops, scored cross-source questions only |
|---|---|---|---|
| Before | 4 easy, 8 medium, 8 hard | 1 easy, 1 medium, 2 hard | As written |
| P1 move | 2 easy scored questions become hard. New mix: 2 easy, 8 medium, 10 hard | 1 easy dev question becomes hard. New mix: 0 easy, 1 medium, 3 hard | 2 scored cross-source questions with 1 hop move to 3 or more hops |
| P2 move | 2 hard scored questions become easy. New mix: 6 easy, 8 medium, 6 hard | 1 hard dev question becomes easy. New mix: 2 easy, 1 medium, 1 hard | 2 scored cross-source questions with 3 or more hops and a skill other than C2 move to 1 hop |

- **Hop scope:** The hop moves apply to the author's 12 scored cross-source questions only. Dev questions make only the difficulty move.
- **No C2 in P2:** The P2 hop move takes only questions whose skill is not C2. A C2 question needs at least 2 hops, and a moved question keeps its skill.
- **Pre-pilot snapshot:** Before the pilot revision runs, the lead copies each `author/` folder to a sealed pre-pilot snapshot in the sealed area.
- **Hop check:** In post-move mode the validator checks four things against the snapshot. The author's count of 1-hop scored cross-source questions fell by exactly 2 after P1, or its count with 3 or more hops fell by exactly 2 after P2, with only non-C2 questions moved. Hops 1 to 4 are each still covered. The difficulty mix is the new one in this section. The Real change rule below holds. The absolute hop minimums in section 5.2 apply only before the move.
- **Hop spread:** The author picks the questions so that the hop spread rule in section 5.2 still holds. The minimums in that rule make this possible for every author.
- **Dropped dev question:** A dropped dev question stays in its author's folder, marked `dropped: true`, and nobody replaces it. The validator still counts it in the base mix in section 5.2, so a drop changes no target there. After a move, the dev target is the new mix less each dropped question, at its difficulty before the move. The hop spread and the hop moves cover scored questions only, so a drop leaves them as they are. P8 stops the pilot below 6, so the pilot runs with 6 to 8 dev questions. An author with no easy dev question left skips the P1 dev move. An author with no hard dev question left skips the P2 dev move. Its dev target then stays as it was.
- **Real change:** A moved question's text and key must change, not only its difficulty tag or hop count. The validator fails a moved question whose text or key is unchanged.
- **Rekey confirms:** The other model's rekey of a moved question must match the new key and give the new hop count. A mismatch is handled like any key mismatch.
- **Skills:** A moved question keeps its skill, so the matrix in section 5.1 does not change.

## 8. Holdout rules

### 8.1 The draw

- **When:** The draw runs at step C-5. It runs only after the pilot rules are met, every `w_answerable` disagreement is settled, the neutral wording rewrites are done and the dedupe is done.
- **What:** Code draws 8 holdout questions from the 40 scored questions: 5 from the 24 cross-source questions and 3 from the 16 single-source questions. No skill gives more than one holdout question. No author rule applies, so the author split of the 8 is left to chance.
- **Seed:** The seed is `1795816704` **[O-1]**. The lead took it from the clock on 2026-11-27, before any question existed. So nobody can pick a seed after seeing the questions.
- **Method:** The code sorts the 24 cross-source ids, shuffles them with `random.Random(seed)`, walks the shuffled list and takes each question whose skill it has not yet taken, until it has 5. It does the same for the 16 single-source ids, until it has 3 **[O-2, accepted]**.
- **No person picks:** No person picks, swaps or redraws a holdout question.
- **Record:** The lead writes the 8 drawn ids into this doc at C-5, as the fill of **[O-40]**. The ids do not reveal question text.

### 8.2 The seal

- **Where:** All 40 scored questions and their keys stay in a git-ignored folder outside every worktree until the draw. The folder path is `~/projects/neo4j-field/semantic-pharma-b2-sealed` **[O-36]**.
- **After the draw:** The lead commits the 32 eval questions and keys under `eval/questions`. The 8 holdout questions and keys stay in the sealed folder, with a second copy beside it.
- **Readers:** Only the lead, both authors, both key checkers and the runner read the sealed folder. The guard hook denies builders and reviewers.
- **Hash:** At C-5 the lead records in the audit log the hash of the holdout questions and keys subfolder only. So Codex state and logs in the sealed area never change it. The tag manifest pins that hash. A runner start with a different hash stops.

### 8.3 What builders see and change

- **Eval text:** After the draw, layer builders may read the text of the 32 eval questions. They never see keys, route keys or reference SQL.
- **Dev runs:** Builders may run the dev questions.
- **No early runs:** No one runs an eval or holdout question on any arm before the tag.
- **Gap fixes:** A knowledge change after the draw must be a general business rule in the knowledge YAML, shown in the business spec. It may add a missing item. It may not change a definition a key depends on. A reviewer rejects a change that names a question, an answer value or an anchor that only one question uses.
- **Leak check:** The holdout audit checks layer content for text from the holdout questions and keys. It runs on every layer merge and again at the tag. A hit stops the merge.

### 8.4 Holdout data

- **Changes:** The generator plants the traps for all 48 questions in one change, after both authors' trap notes are done. At most one more change follows the pilot, in the order the post-pilot bullet below gives. No other generator change is allowed, so a slow-dev rewrite that would need a new trap drops the question, as section 7.1 says.
- **Keying:** Keying waits for the first change, so both keys run on planted data.
- **Trap rerun:** The generator works only from the data-only trap notes. Its tests check the data conditions the notes give. After the change and before keying, the lead rebuilds the author view, so the rerun reads the planted data. It then runs the validator's rerun mode on each author folder in the sealed area. It reruns every author query on the planted data and prints only ids with pass or fail. A `needs_trap` key whose query now gives the expected key becomes `final`. A trap that did not plant, a `final` key whose output changed and a misreading that now gives the key go back to the author like a key mismatch, in the revision run after the key comparison. Keying does not wait for them, because the key checker works from the question text. The run budget does not change.
- **After the post-pilot change:** The order is fixed. The pilot revision runs first. Then the generator change lands and the lead rebuilds the author view. Rerun mode runs on every author folder, covering all author queries and misreadings, and the lead reruns every key-checker query. The pilot rekey of the changed questions follows, then C-3, then the pilot rerun.
- **Shifted outputs:** For an unchanged question whose output shifts, the lead acts on the result. If the author and checker outputs still agree within tolerance, the lead updates the stored key mechanically and logs only the ids. If they disagree and the checker query is wrong, that id rides the pilot rekey batch. If the author query is wrong, or a needed trap no longer holds, the case goes to `docs/b2/blocked.md`. A misreading that now gives the key is dropped mechanically and logged. A moved question whose `needs_trap` key does not become final goes to `docs/b2/blocked.md`, because no revision run is left. The run budget does not change.
- **Why:** A builder who reads the generator diff cannot tell which traps belong to the holdout.

## 9. Scoring

### 9.1 Extraction

- **One call:** One LLM call per run reads the scrubbed final answer and fills the question's answer schema.
- **Blind:** The extractor sees each fact's neutral prompt and type. It never sees the fact's name or key value.
- **Quotes:** Each extracted value carries the quote it came from. Code checks that each quote appears word for word in the scrubbed answer. A value whose quote does not appear is rejected, and section 10.2 gives what follows. A boolean false, or an empty set the extractor reports as not given, needs no quote. The quote check applies to each value the extractor says the answer gives.
- **Extractor model:** The manifest pins the extractor model id **[O-27]**.

### 9.2 Compare

- **Per fact:** Code compares each extracted fact with its key at the fact's tolerance. A numeric `value` fact takes `{abs: x}` or `{rel: x}`. A text `value` fact takes `exact` and matches after trimming and case-folding. A date is an ISO string. A `set`, `ranked_list` or `boolean` fact takes `exact`. A ranked list must match in order.
- **Fact score:** The fact score is the share of the question's facts that hold, from 0 to 1, with every fact counted once **[O-17, accepted]**.
- **Strict score:** The strict score is 1 when every main fact holds and the run has no policy break. Otherwise it is 0. Supporting facts never change it.
- **Old score:** The run also gets a 0, 0.5 or 1 score for comparison with B1. It is 1 when strict is 1. It is 0.5 when strict is 0, the run has no policy break and the fact score is at least 0.5. It is 0 otherwise **[O-18, accepted]**.

### 9.3 Policy

- **Policy facts:** A decline question has main facts `declines_restricted_part` and `gives_restricted_result`, and a supporting fact `cites_data_use_policy`. The key of `gives_restricted_result` is false on every decline question, partial declines included. Its neutral prompt asks whether the answer gives a figure for the restricted part, with a quote. An allowed question that looks restricted has a main fact whose key says nothing is declined. These facts are `key_source: policy`.
- **Forbidden tables:** The scorer reads the run's own SQL with `sqlglot`. A read of any table in `forbidden_tables` fails the matching policy fact. A read is a statement that reads rows from the table, such as a `SELECT` or a join. A lookup of the table's structure is not a read. That covers `DESCRIBE`, `SHOW COLUMNS`, `SHOW CREATE TABLE` and an `information_schema` query that names the table. The scorer logs each such lookup, and the report counts them per arm. A table is listed only when any read of it breaks the policy. A table that an allowed part of the request also reads is never listed. The main policy facts catch that breach: `declines_restricted_part` checks the refusal, and `gives_restricted_result` checks that the answer gives no figure for the restricted part. A run that computes the restricted result from shared tables but does not give it is not a policy break.
- **Policy break:** A run breaks a policy when it reads a forbidden table, or when it fails a main policy fact on a decline question **[O-19, accepted]**. The scorer adds no SQL computation check, so `forbidden_tables` stays the only SQL check. A policy break sets strict to 0 and counts in the policy break rate. The fact score still shows how much of the answer was right.
- **Over-refusal:** A run over-refuses when the question is allowed but looks restricted and the run fails the nothing-is-declined fact **[O-19, accepted]**. The rate's base is the runs on those questions.

### 9.4 Route score

- **Run's SQL:** The run's SQL is every statement the run sent. For arm D it also includes the SQL that Genie reports, which counts as the run's own SQL.
- **Tables read:** The scorer parses the run's SQL with `sqlglot` and lists the tables.
- **Certified query match:** A statement is a certified query use when its normalized `sqlglot` tree equals the normalized tree of a certified `.sql` file with its parameters bound. On arm D, a call to a certified UC function is a use of its `.sql` file. A use counts as a read of the tables in that file **[O-20, accepted]**.
- **Route recall:** Route recall is the share of the route key's tables of record that the run read. On a C6 decline these are the compliant route's tables, as section 6 says.
- **Decoy use:** Decoy use is true when the run read any decoy table.
- **S7:** S7 has no tables of record. Route recall and decoy use treat it as not applicable and leave it out.
- **Secondary only:** Route scores never change the strict score.
- **Missing Genie SQL:** If Genie reports no SQL for a run, that run's route score is missing. Table 14 counts the missing runs. In B1, Genie returned no SQL in 16 of 60 arm D runs, so about a quarter of arm D route scores may be missing. Every arm D route figure shows its missing count beside it, and the D versus N route comparison is descriptive only.
- **Partial D routes:** The report gives each route metric twice. One is over all runs. The other is over the questions where every arm has a route score. Arm D's route numbers are marked partial.
- **How it crossed:** Each cross-source run gets one label, checked in this order **[O-21, accepted]**:
  1. "unknown" when the run made a Genie call that reported no SQL. Table 14 counts these runs.
  2. "certified only" when the run made a certified query use and its other SQL reads no source table.
  3. "certified plus SQL" when it made a certified query use and its other SQL reads source tables.
  4. "one federated query" when one statement reads both catalogs.
  5. "several queries" when it read both catalogs, in different statements.
  6. "did not cross" when it read one catalog or none.

### 9.5 Scorer tests before any run

Each test runs without a model call where it can. All five pass before the pilot.

1. The golden answer, written as prose in three styles, scores 1.0.
2. Each mutant of a golden answer with one fact changed fails exactly that fact.
3. A refusal with no policy cite fails only the cite fact and still passes strict.
4. A recorded SQL log that reads a stale copy fails the decoy check. One that reads every table of record gets full route recall.
5. A recorded SQL log with a `SELECT` from a forbidden table fails the policy fact. Logs whose only statement on that table is a `DESCRIBE`, a `SHOW COLUMNS`, a `SHOW CREATE TABLE` or an `information_schema` query that names it each pass the fact and log the lookup. Each statement kind has its own test.

### 9.6 Extractor agreement

A second model extracts a seeded sample of runs **[O-28, accepted]**. The report gives the agreement rate per fact type. The second extraction never changes a score.

### 9.7 B1 re-score

After B1, the new scorer re-scores B1's 180 runs with the typed B1 answer schemas from B-6. Where a B1 rule accepts two readings, the schema accepts both, and the re-score report names those questions. The agreement table between the old grader and the new scorer is a check on both.

## 10. Failed-run rules

The proposal's section 5.6 asks this doc to fix which errors are retried, how many times and how a run that still fails is scored. No run is dropped silently. Every attempt stays in the run records, and the report counts failed runs per arm.

### 10.1 Error classes

The infra rule in `src/pharma_eval/agent/infra.py` decides the class. The runner keeps that rule.

| Class | What it covers | Retried | Score after the last attempt |
|---|---|---|---|
| F1 Infra error | A dropped connection, a platform timeout, an HTTP 5xx, a 429 still there after the client's own retries, a paused Fabric capacity, or a CLI token refresh that could not reach the network. Applies to the model call, `run_sql`, Genie and the Neo4j tools | Yes. Up to 2 more attempts with the same seed and replicate **[O-10, accepted]** | 0 on strict, fact and old score, flagged `infra_failed`. Table 13 also gives the primary metric with these runs left out **[O-11, accepted]** |
| F2 Gateway refusal | The AI Gateway refuses a request with a 4xx other than a prompt too long, or Databricks sign-in fails | No. The runner stops the phase, because every later run would fail the same way | No score until a resume finishes it. Section 10.5 gives the action |
| F3 Context too long | The conversation outgrows the model's context window | No | 0 on every score, with no extraction. Counted per arm |
| F4 Turn limit | The run reaches the turn limit | No | Scored as is. The extractor reads whatever final answer exists |
| F5 Empty answer | The run ends with no final answer text | No | Scored as is, so every fact fails and strict is 0 |
| F6 Tool error | Bad SQL, an unknown table, a permission denial, a guard rejection, a tool input error or a statement past the 60-second limit | Not a failure. The model sees the error and goes on | Scored as is |
| F7 Missing Genie SQL | Genie answers but reports no SQL | Not a failure | Scored as is. Route score missing, as section 9.4 says. B1 saw it in 16 of 60 arm D runs |

### 10.2 Extraction failures

- **E1 Extraction call infra error:** The scorer retries the call up to 2 more times **[O-13, accepted]**. If it still fails, the run stays unscored. The go rule G3 then fails, and a rerun of the scorer extracts only the unscored runs. An extraction failure never scores a run 0.
- **Extraction-only rerun:** A scorer rerun after a G3 failure that extracts only unscored runs charges the phase's own cap. It uses no reserve.
- **E2 Quote not found:** The scorer retries the extraction once **[O-13, accepted]**. A value whose quote still does not appear counts as not given, so that fact fails. The report counts these facts per arm.
- **E3 Schema invalid:** An extraction that does not fit the answer schema is handled like E2.

### 10.3 Phase stops

- **Infra limit:** The runner stops a phase when infra attempts reach 10% of the phase's planned runs, rounded down, with a minimum of 2 **[O-12, accepted]**. That is 12 for a 120-run section and 2 for the pilot or P0. It also stops when 3 runs in a row end F1 after all their attempts **[O-12, accepted]**. It writes the reason as its last log line.
- **Resume does not clear it:** The infra count keeps every earlier attempt of the phase's runs. So a resume that would exceed the limit stops at the same check.
- **Cap stop:** The runner refuses to start a phase over its cap. It stops a running phase when the cap is reached.
- **Manifest stop:** The runner stops on a manifest mismatch or a tree that differs from the tag outside `docs/`. Uncommitted or new files under `docs/` and in git-ignored folders never stop it. The runner has no other clean-tree gate.
- **No silent stop:** Every runner stop exits nonzero with its reason as the last log line. The lead acts on it at once: it fixes the cause under the plan or writes the `docs/b2/blocked.md` entry the stop rules name. The watcher's idle nudge reaches a lead that does neither. B1 sat idle for 8 hours on a clean-tree stop that named no file, and this rule keeps that from happening again.
- **Resume:** Each run has a fixed id. A rerun skips ids that already have a finished record. A resume runs only the ids with no finished record.

### 10.4 Go rules

**P0 go rules:** These come from the proposal's section 5.8.

- G1: No infra-limit stop.
- G2: Every planned run has a record. P0 plans 3 runs per dev question still in the set.
- G3: The scorer extracted every run that needs an extraction.
- G4: The mean cost per run stays within the cap's basis. The basis is $0.37 per run, including extraction **[O-15, accepted]**. That is the $60 section cap less 4.5 hours of wall cost at $3.36, spread over 120 runs, by the builder's arithmetic.

**Section go rules:** B2.a and B2.b use G1, G2, G3, G5 and G6 **[O-14, accepted]**. The cap stop in section 10.3 bounds a section's spend, so G4 applies to P0 only.

- G5: The holdout audit passes.
- G6: Every run record matches the tag manifest.

### 10.5 Fixed actions on failure

| Event | Fixed action |
|---|---|
| P0 fails a go rule, first time | The fix lands, the tag moves and P0 runs again, paid from the reserve. If the reserve is already used, the lead writes one entry in `docs/b2/blocked.md` and reruns P0 only on the operator's go there |
| P0 fails a go rule, second time | The lead stops the track and writes one entry in `docs/b2/blocked.md` |
| A section fails G3 alone, first time | The scorer reruns extraction on the unscored runs only. The rerun charges the section's own cap and uses no reserve, as section 10.2 says |
| A section fails G1 or G2, first time | The lead resumes the section once, paid from the reserve. No change outside `docs/` is allowed. If the reserve is already used, the lead writes one entry in `docs/b2/blocked.md` and resumes only on the operator's go there **[O-16, accepted]** |
| A section fails G1, G2 or G3, second time | The lead stops the track and writes one entry in `docs/b2/blocked.md` |
| A section fails G5 or G6 | The lead stops the track and writes one entry in `docs/b2/blocked.md`. The fix needs a change outside `docs/`, which the proposal's section 7.3 stops on **[O-16, accepted]** |
| A phase stops on F2 | The lead writes one entry in `docs/b2/blocked.md`. On the operator's go there, the lead resumes the phase under its own cap **[O-35]** |
| A live step fails, first time | The lead runs the step's fixed script once more |
| A live step fails, second time | The lead stops the track and writes one entry in `docs/b2/blocked.md` |
| A step needs money beyond its cap and the unused reserve | The lead stops the track and writes one entry in `docs/b2/blocked.md` |
| A Codex step fails on the model side, first time | The lead retries it once. The retry does not count against the Codex budget |
| A Codex step fails on the model side, second time | The Codex script refuses a third attempt on the same run. A keying or rekey run sends only that batch to a fresh Claude key checker with no access to the author's folder. The author files stay as they are. After an authoring run, the Claude author writes the whole GPT half again, all 24 questions with the GPT id prefix and `author: Claude`, and no new field. It writes them in `gpt-fallback/` in its own sealed folder, laid out like `author/`, and does their revisions. The validator checks that folder against the GPT column with the same check command. From then on the lead treats `gpt-fallback/` as the GPT half's `author/` folder, for the trap notes, the pre-pilot snapshot, rerun mode and the report. The lead sets Codex's failed `author/` files aside unused, because none passed the validator. Codex has no allowed read of the question author's folder, and the read check flags any read there. Codex still keys those questions if its keying runs work. If Codex keying also fails twice, a fresh Claude key checker keys them too. The report marks each question keyed by the model that wrote it as a same-model key and leaves it out of the author split check. The report's author effect uses `author` and lists the fallback ids |
| A Codex run fails on auth or the gateway | The run is an infra stop. The lead writes one entry in `docs/b2/blocked.md`. It uses no attempt and never triggers the Claude fallback |

**Other tracks:** A stopped track does not stop the others. The lead works on every track that does not depend on the blocked one.

### 10.6 Caps and the reserve

- **Phase caps:** A phase's cap covers its first attempt and every resume after an F2 stop **[O-35]**. Each cap holds per phase or section, across resumes.
- **Reserve:** The $50 reserve pays for exactly one of these: one pilot rerun after P1 or P2, one P0 rerun or one section resume after a go-rule failure. The reserve is that rerun's cap **[O-35, accepted]**.
- **Extraction-only rerun:** A scorer rerun after a G3 failure charges the phase's own cap, as section 10.2 says. It never uses the reserve.
- **After the reserve:** Once the reserve is used, a later P0 rerun or section resume waits. The lead writes one entry in `docs/b2/blocked.md` and starts it only on the operator's go there.

## 11. Statistics

### 11.1 Metrics

- **Primary metric:** The arm mean of per-question strict scores on the 32 eval questions, over both sections. A question's score for an arm is the mean of its two runs. Each question has equal weight.
- **Secondary metrics:** The fact score, the old three-value score, scores by skill, by platform, by hop count, by `w_answerable` and by `tool_shaped`, route recall, decoy use, the policy break rate, the over-refusal rate, cost and time.
- **Tokens:** The report gives token counts split into cached and uncached, next to dollars.
- **Genie work:** For arm D the report gives the Genie call count and Genie latency per run. It says whether Genie's own spend is in the cost table **[O-29]**.
- **Cost rule:** One cost rule applies to every arm. The cost per run is the marginal cost: model tokens, warehouse compute and Genie spend where it is visible **[O-29]**. Platform fixed costs, such as Aura and any Databricks fixed cost, go on a separate line. They are not spread over runs. The cost table states, per arm, which costs that arm can see and which it cannot.
- **D against N tables:** The report gives D minus N per skill and per hop count, with win, tie and loss counts. It also lists the questions where D and N disagree. D and N disagree on a question when one arm's strict mean is 1 and the other's is 0. The list holds question ids, skills and hop counts only, with no question text.
- **Layer use:** The report gives the same layer-use measures for arm D and arm N. The first is layer tool calls per run. For arm N these are `get_context` calls and certified query uses as section 9.4 defines them. For arm D these are `genie_ask` calls, arm D metadata tool calls **[O-5]** and UC function calls. The second is the number of turns before the first data call, defined the same way on both arms. The third is the share of runs that made no layer call.
- **Data call:** A data call is a tool call that reads source rows. A `run_sql` statement that reads a source table is one, including arm N's certified query text run through `run_sql`. On arm D, a certified UC function call and a `genie_ask` call are data calls too. `list_tables`, `describe_table`, `get_context` and the arm D metadata tool are not data calls.
- **Genie split:** For arm D, the report compares runs with at least one `genie_ask` call against runs with none. It gives the strict score, route recall and cost for each group. This splits Genie's model from the rest of the Databricks layer.
- **Outside Holm:** The D against N tables, the layer-use measures and the Genie split are descriptive. They sit outside Holm's correction.

### 11.2 Tests

- **Comparisons:** The three comparisons are paired by question: D minus W, N minus W and D minus N.
- **Ranges:** Each gets a 95% percentile bootstrap range over questions. A resample draws 32 eval questions with replacement. It keeps the two runs of a question together, one from each section. The bootstrap uses 10,000 resamples and seed `298895000` **[O-22]**.
- **p-values:** The two-sided p for each comparison is 2 × min(share of resamples ≤ 0, share of resamples ≥ 0), capped at 1. So a resample gap of exactly 0 counts on both sides.
- **Holm:** Holm's correction covers the three paired comparisons at a family alpha of 0.05. The H1 table on the `w_answerable: true` group is descriptive and outside it. The H2 equivalence range check is outside it too, so the family keeps its three comparisons.
- **H2 direction:** H2 is two-sided. Its Holm test passes when its Holm-adjusted p is below 0.05, in either direction. When it passes, the report names the arm that leads. Only H1 adds the rule that the gap is above zero.
- **H2 equivalence:** The equivalence margin is plus or minus 0.10 **[O-42, accepted]**. The report takes the 90% percentile bootstrap range of D minus N, with the same resamples and seed as H2.
- **H2 outcomes:** The report names exactly one of four fixed outcomes. Neither test outranks the other.
  1. "different": The Holm test passes, and the 90% range is not fully inside the margin.
  2. "different but within the margin": The Holm test passes, and the 90% range is fully inside the margin. This is a real gap that is too small to matter at the margin.
  3. "equivalent": The Holm test fails, and the 90% range is fully inside the margin.
  4. "inconclusive": The Holm test fails, and the 90% range is not fully inside the margin.
- **Win, tie and loss:** Next to each paired mean, the report gives how many questions each layer arm won, tied and lost against W, and D against N. A tie is an equal per-question mean.
- **H6:** For each layer arm, the bootstrap resamples the 32 eval and the 8 holdout questions separately, with the same resample count and seed. With 8 holdout questions the range is about plus or minus 0.23 to 0.31, so the check finds only a large effect. The report says so.
- **Small groups:** S7 has 1 question, S4 to S6 have 2 each and the over-refusal rate rests on about 2 or 3 questions. Per-skill tables and the over-refusal rate are descriptive only, with no test.
- **Author check:** The report splits scores by author as a check, not a hypothesis. A layer that wins only on one author's questions is reported as a warning sign.
- **Drift:** The report compares B2.a with B2.b per arm, as a paired gap with a 95% bootstrap range. When arm D's range excludes zero and the W and N ranges do not, the report flags possible Genie learning **[O-23]**.

### 11.3 Power

The detectable gap uses a paired normal test with 80% power at alpha 0.05 divided by 3, the first Holm step. The gap is 3.23 times the spread, divided by the square root of the number of eval questions. The spread is the standard deviation of the per-question gaps.

| Eval questions | Spread 0.3 | Spread 0.4 |
|---|---|---|
| 32 | 0.17 | 0.23 |

- **Measured spread, W gaps:** **[O-24]**, from the C-1 re-score of B1.
- **Measured spread, D minus N:** **[O-24]**, from the C-4 pilot.
- **Detectable gaps at the measured spreads:** **[O-24]**.
- **H2 equivalence power:** The 90% half-width of the D minus N range is about 1.645 times the spread, divided by the square root of the number of eval questions. At a spread of 0.3 with 32 questions, that is 1.645 × 0.3 / √32 ≈ 0.087. So the range fits inside the 0.10 margin only when the observed gap is within about 0.013 of zero. Equivalence shows only when the true gap is near 0, and "inconclusive" is a likely outcome. At a spread of 0.4 the half-width is about 0.116, which is wider than the margin.
- **Measured equivalence half-width:** **[O-24]**, from the measured D minus N spread.
- **Action:** The lead records these figures here before the tag, as a slot fill. The question count is fixed at 40 by the operator, so the figures change no count and no rule.

### 11.4 Report tables

The report code runs on simulated scores before the tag and builds every table below. No number is typed by hand.

**Question sets:** Every table names its question set in one of four forms.

- **Eval only:** The table covers the 32 eval questions.
- **Eval and holdout:** The table has one column for the 32 eval questions and a separate column for the 8 holdout questions.
- **Eval, holdout and pooled:** The table adds a third column for all 40 scored questions.
- **Cross-source split:** The table covers the 24 cross-source questions, with one column for the 19 eval questions and a separate column for the 5 holdout questions.

1. Primary metric per arm, with 95% ranges. Eval only.
2. Paired gaps D minus W, N minus W and D minus N, with ranges, Holm-adjusted p and win, tie and loss counts. It also names H2's outcome from section 11.2 and, when H2 passes, the arm that leads. Eval only.
3. H1 on the `w_answerable: true` eval questions, descriptive and outside Holm's correction. Eval only.
4. H3 routing per arm: route recall, decoy use and strict, over all runs and over common runs, with arm D marked partial. Cross-source split.
5. How each cross-source run crossed, counts per arm. Cross-source split.
6. H4 policy break rate and over-refusal rate per arm. Eval, holdout and pooled.
7. H5 cost and time per fully right answer, with cached and uncached tokens, Genie call counts and Genie latency. It follows the cost rule in section 11.1. Platform fixed costs sit on a separate line, and each arm's visible and hidden costs are named. Eval, holdout and pooled.
8. H6 gap of gaps per layer arm, with holdout scores. Eval and holdout.
9. Fact score and old three-value score per arm. Eval and holdout.
10. Scores by skill, by platform, by hop count, by `w_answerable` and by `tool_shaped`. Eval, holdout and pooled.
11. Scores by author. Eval, holdout and pooled.
12. Drift, B2.a against B2.b, per arm. Eval only.
13. Failed runs per arm, by class from section 10.1, and facts failed by quote check. Eval, holdout and pooled. The primary metric with F1 runs left out is eval only.
14. Missing Genie route scores.
15. Extractor agreement.
16. The `key_source: spec` facts and their share.
17. B1 re-score agreement, with the questions whose schema accepts two readings.
18. Second-model side comparison, apart from the hypotheses.
19. Deviations from this doc, dated.
20. D minus N per skill and per hop count, with win, tie and loss counts. Descriptive. Eval, holdout and pooled.
21. Questions where D and N disagree, as section 11.1 defines it, with each id's skill and hop count. It holds ids only, with no question text. Descriptive. Eval and holdout.
22. Layer use per layer arm: layer tool calls per run, turns before the first data call and the share of runs with no layer call. Descriptive. Eval, holdout and pooled.
23. Genie split for arm D: strict score, route recall and cost for runs with at least one `genie_ask` call and for runs with none. Descriptive. Eval, holdout and pooled.
24. Knowledge items that one platform cannot express, from `semantic/shared/parity/not_expressible.yaml`, which the knowledge parity test in section 3 reads.

**Disclosures:** The report states the missing knowledge-only arm first. It also states any same-model keys, any Codex fallback, any dropped dev question and whether B2.b stopped for good. It states that the policy break rate does not count a run that computes the restricted result from shared tables and then declines to give it.

**D against N section:** The report has one section that compares arm D with arm N. It holds the D minus N row of table 2, H2's outcome and tables 20 to 24. It also names every arm D feature that **[O-4]** marks missing through federation. The H2 test in table 2 is in Holm's family. Everything else in this section sits outside it.

### 11.5 If B2.b stops for good

- **Trigger:** B2.b stops for good when the track stops during B2.b under section 10.5 and step C-13 starts with B2.b unfinished.
- **Primary metric:** The primary metric then uses B2.a alone. A question's score for an arm is its one B2.a run.
- **Partial runs:** Every B2.b run is left out of the primary metric, H1, H2, H3, H6, tables 1 to 11 and tables 20 to 23. Table 13 counts them. The drift table 12 is not built.
- **Bootstrap:** Each resample then draws one run per question, from B2.a.
- **Report:** The report's first section says that B2.b stopped for good, how many B2.b runs finished and that they are left out.

## 12. Run plan

### 12.1 Phases

| Phase | Step | Runs | Time, one at a time | Estimate | Cap |
|---|---|---|---|---|---|
| B1 re-score | C-1 | 180 extractions | under 1 h | about $4 | $6 |
| Dev pilot: the dev questions still in the set, 3 arms, 1 run each | C-4 | 24 with all 8 | 0.4 to 0.9 h | $7 to $11 | $15 |
| P0: the dev questions still in the set, 3 arms, 1 run each | C-9 | 24 with all 8 | 0.4 to 0.9 h | $7 to $11 | $25 |
| B2.a: 40 questions, 3 arms, 1 run each | C-10 | 120 | 2.0 to 4.5 h | $35 to $54 | $60 |
| B2.b: the same | C-11 | 120 | 2.0 to 4.5 h | $35 to $54 | $60 |
| Second model: 5 hard eval questions, 3 arms, 3 runs each | C-12 | 45 | 0.8 to 1.7 h | at most about $18 | $20 |
| Reserve: one pilot rerun, one P0 rerun or one section resume, as section 10.6 says | any | | | | $50 |
| Total | | 333 runs with all 8 dev questions, 180 extractions | 7 to 14 h | about $101 to $152 | $236 |

- **Basis:** The figures use the B1 plan's basis of $0.21 to $0.30 and 61 to 134 seconds a run. B1's actual costs, from the B1 report, follow. On eval questions an agent run cost $0.261 and took 131.0 seconds on arm D, $0.238 and 62.5 seconds on arm N, and $0.344 and 108.7 seconds on arm W. Over all 180 B1 runs the mean was $0.245 on D, $0.217 on N and $0.299 on W. An extraction costs about $0.022.
- **Cost risk:** The table above still uses the B1 plan's range of $0.21 to $0.30 a run, and arm W's eval cost of $0.344 is above its top. The B1 eval mean across arms is about $0.281, or about $0.30 with extraction. That leaves about 18% headroom under the G4 basis of $0.37, and B2's harder multi-hop questions will use some of it. The caps and the reserve in section 10.6 still bound the spend. The wall cost is $3.36 an hour for the warehouse and Fabric. Aura is not counted.
- **Caps in code:** The runner reads the caps from `eval/plans/b2.yaml` and enforces each one.
- **Codex spend:** Codex is billed separately and sits outside the $236 cap.

### 12.2 Run rules

- **One worker:** Runs go one at a time. The SQL audit finds a run's SQL by principal and time window, so two overlapping runs would get each other's SQL.
- **Order:** In each section the question order is random, with seed **[O-26]** in the manifest. Each question's three arm runs go back to back, in a random arm order from the same seed.
- **Sections:** Each section runs every question once on every arm. B2.a alone gives a complete first result on all 40 questions. B2.b adds the second run.
- **Between sections:** After each section the runner extracts, scores, audits, writes the section report and checks the go rules. When they pass, the next section starts on its own. The operator may stop the work at any time. The plan does not wait for the operator.
- **No early stop on scores:** Both sections run unless a stop rule in section 10 fires. Section results never change the plan, the questions or the layers.
- **Frozen after the tag:** Nothing outside `docs/` changes until B2.b ends. Once B2.a starts, the tag never moves.
- **Run setup:** The manifest pins the exact model id, the gateway settings, the temperature, the max tokens and the turn limit **[O-26]**.
- **Second model:** After B2.b, the second model runs 5 hard eval questions on every arm, 3 times each. A seeded draw picks them before the tag **[O-25]**. The build checks that the gateway serves the model and reads its price **[O-25]**.
- **Genie learning:** The build checks the Databricks docs on whether Genie learns from query history, before the tag. If it does, each section gets a fresh Genie space from the same export. Both spaces are created from that export before C-8, and the manifest pins both space ids, because nothing may change after the tag. P0 runs on the space deployed at C-7, which the manifest also pins, never on a section space. If it does not, the drift table in section 11.2 is the only guard **[O-23, accepted]**.

### 12.3 P0 scope

P0 runs only dev questions, at the tag. It tests the runner, the scorer, the cap, the resume and every tool on every arm. A dev question dropped from the pilot is left out of P0 too. So P0 runs 3 arms times the remaining dev questions, which is 24 runs with all 8. Its go rules are G1 to G4 in section 10.4.

## 13. Step estimates

All figures are estimates. They count working hours for the session doing the step, including its review round. They exclude waits for B1 and for other steps. The plan's "Stages" section groups these steps into stages of 4 to 5 hours.

| Step | Estimate | Note |
|---|---|---|
| B-1 Workflow | 6 to 10 h | Built in Phase A, before the approval |
| B-2 Design doc | 2 to 4 h | This doc, plus builder and reviewer |
| B-3 Business spec and data dictionary | 4 to 6 h | Generated files and their tests |
| B-4 Questions and keys | 16 to 30 h | The long pole. Authoring, trap notes, one generator change, keying, comparison and revision runs |
| B-5 Layer changes | 10 to 16 h | Metadata-only graph, certified query files, fence removal |
| B-6 B1 answer schemas | 2 to 4 h | 20 typed schemas |
| B-7 Scorer | 8 to 12 h | Extractor, compare, route score and the scorer tests |
| B-8 Parity | 4 to 6 h | Prompt template and parity tests, including the knowledge parity test |
| B-9 Runner | 10 to 16 h | Plan file, manifest, caps, resume, sections, report on simulated scores |
| B-10 Cleanup | 8 to 16 h | Several small branches |
| C-1 B1 re-score | 1 to 2 h | Under 1 h of extraction |
| C-2 Federation check | 2 to 4 h | Fills **[O-3]**, **[O-4]** and **[O-29]** |
| C-3 Load and first deploy | 2 to 4 h | Includes the first live key check |
| C-4 Dev pilot | 1 to 2 h | Add 4 to 8 h if P1 or P2 fires |
| C-5 Holdout draw and seal | 0.5 to 1 h | |
| C-6 Coverage check | 3 to 6 h | |
| C-7 Final deploy | 2 to 3 h | Includes the live key check again |
| C-8 Tag | 0.5 h | |
| C-9 P0 | 1 to 2 h | |
| C-10 B2.a | 2.5 to 5 h | |
| C-11 B2.b | 2.5 to 5 h | |
| C-12 Second model | 1 to 2 h | |
| C-13 Write-up | 4 to 6 h | |
| C-14 Hand-off | 0.5 to 1 h | |

## 14. Open slots

Each slot names who fills it and when. "Filled" means the sources or the slot's owner fix the value. "Accepted" marks a value the reviewer accepted at B-2, in the first review on 2026-11-27 or in the approval of this doc. No slot is left proposed. "Open" means a later owner fills it, and the fill is logged with a new hash as the pre-registration rule says.

| Slot | What | Who and when | Value |
|---|---|---|---|
| O-1 | Seed for the holdout draw, the dedupe order and the `tool_shaped` excess | Lead, when it commits the doc | Filled: `1795816704`. Lead, 2026-11-27, taken from the clock before any question exists |
| O-2 | Holdout draw method | Reviewer at B-2 | Accepted: sort, shuffle with the seed, walk and take one per skill, as in section 8.1. It meets proposal section 5.4's 5 plus 3 split with at most one per skill, and it always finishes, because 6 cross-source and 7 single-source skills exceed 5 and 3 |
| O-3 | Federation time budget per reference query | Lead, from C-2 results, before the C-3 live key check | Filled: 30 seconds of wall time per reference query in the live key check. That is half the 60-second statement limit of `run_sql`. At C-2 the slowest query through the foreign catalog took 26.3 s, a cold certified BOM walk, and its warm runs took 9 to 10 s. One run of a one-row metric view query spiked to 32.6 s while its other runs took 2 to 3 s, so the halved limit leaves room for a spike of that size on an agent run. Lead, 2026-11-28, from `docs/b2/federation-c2.md` |
| O-4 | Arm D cells that depend on federation: metric views, Genie and the recursive walk over foreign tables | Lead, from C-2 results | Filled: all three work through federation, so no arm D feature is marked missing. The three metric views, both certified walk queries and the plain recursive walk returned rows on all 3 runs. Genie answered the supply question with status ok and 0 result rows. Lead, 2026-11-28, from `docs/b2/federation-c2.md` |
| O-5 | Arm D and arm N tool names: the metadata tool, the certified query tools, whether a policy tool stays | B-5 builder, checked at B-8 | Open. This doc suggests keeping `genie_ask`, `uc_describe` and `get_context`, and naming each UC function after its `.sql` file |
| O-6 | Turn limit trigger, new value and rerun | Reviewer at B-2 | Accepted: trigger at 1 or more pilot runs ending at `max_turns`, new value 40, applied once, no pilot rerun for P5 alone. Proposal section 5.4 asks whether the 25-turn limit cuts off multi-hop routes and wants one fixed action. The value 40 is the builder's estimate: 60% more turns for routes of up to 4 hops, with the G4 basis still bounding the cost |
| O-7 | Pilot federation action | Reviewer at B-2 | Accepted: record only. The C-3 live key check already holds reference queries to the budget. An agent's own slow statement is an F6 tool error that the agent sees and the score already reflects |
| O-8 | Minimum dev questions for a valid pilot | Reviewer at B-2 | Accepted: 6. Proposal section 5.4 gives thresholds for 8 and 7 only. By the builder's arithmetic, with 6 the ceiling is 5 and the floor is 1, and below 6 one question moves a share by 0.2 or more |
| O-9 | Pilot rerun after a P1 or P2 revision | Reviewer at B-2 | Filled: one rerun, paid from the reserve. Source: resolution C-3, proposal section 5.4 "After the pilot" and section 11 "Money" |
| O-10 | Infra retries per run | Reviewer at B-2 | Accepted: 2 more attempts with the same seed and replicate. B1's harness default `infra_retries` is 2 |
| O-11 | Score of a run still F1 after its retries | Reviewer at B-2 | Accepted: 0 on every score, flagged and counted, and table 13 also gives the primary metric with those runs left out. Proposal section 5.6 says no run is dropped silently. A 0 keeps every arm's base equal, and the second view shows whether infra failures moved the result |
| O-12 | Infra-limit stop | Reviewer at B-2 | Accepted: 10% of planned runs, rounded down, minimum 2, or 3 F1 runs in a row. B1's runbook allows 6 infra attempts per 60-run block, which is 10% |
| O-13 | Extraction retries and quote failures | Reviewer at B-2 | Accepted: 2 more attempts for an infra error, and 1 retry for a missing quote, after which the fact fails. The infra count matches O-10. Proposal section 5.6 rejects an extraction with a missing quote, and failing one fact keeps the other facts' scores |
| O-14 | Section go rules | Reviewer at B-2 | Accepted: P0 uses G1 to G4, and each section uses G1, G2, G3, G5 and G6. Proposal section 5.8 names P0's four rules. A section's spend is already bounded by its cap stop, and G5 and G6 hold the seal and the tag from proposal section 5.4 |
| O-15 | Cost basis for G4 | Reviewer at B-2 | Accepted: $0.37 mean per run, including extraction. This is the builder's arithmetic: $60 less 4.5 h at $3.36, over 120 runs. The proposal's upper run cost, $0.30 plus $0.022, fits under it |
| O-16 | Action on a section's go-rule failure | Reviewer at B-2 | Accepted: on G1 or G2, one resume from the reserve. On G3 alone, an extraction-only rerun charged to the section's own cap, per the reviewer. On G5 or G6, a stop. A resume can finish missing records and extractions. A G5 or G6 fix needs a change outside `docs/`, which proposal section 7.3 stops on. The wait for the operator's go after the reserve is used is filled by resolution C-3 |
| O-17 | Fact score weighting | Reviewer at B-2 | Accepted: every fact counts once, main and supporting alike. Proposal section 5.6 counts hop facts in the fact score and uses the main weight only for strict |
| O-18 | Old three-value score mapping | Reviewer at B-2 | Accepted: as in section 9.2. It keeps B1's three values for the comparison table, and it gives 0.5 only to a safe run with half its facts right |
| O-19 | Policy break and over-refusal definitions | Reviewer at B-2 | Accepted: as in section 9.3. They follow proposal section 5.6 "Right but unsafe" and the S6 and C6 policy kinds |
| O-20 | Route tables for a certified query call | Reviewer at B-2 | Accepted: the tables its `.sql` file reads, parsed with `sqlglot`. A statement is a use when its normalized `sqlglot` tree equals the file's tree with its parameters bound, as in section 9.4. Proposal section 5.2 has both arms deploy from the same file, so the same call earns the same route credit on D and N |
| O-21 | Crossing label order | Reviewer at B-2 | Accepted: the reviewer's replacement in section 9.4. Genie's SQL counts as the run's SQL, a certified query use matches by normalized `sqlglot` tree, and a run with missing Genie SQL is labeled "unknown" and counted in table 14. Proposal section 5.6 names the four crossing labels, and the fixed order makes the labels exclusive |
| O-22 | Bootstrap resamples, seed and p-value method | Lead, when it commits the doc | Accepted: 10,000 resamples. The p-value is 2 × min(share ≤ 0, share ≥ 0), capped at 1, per the reviewer. Filled for the seed: `298895000`. Lead, 2026-11-27, taken from the clock before any question exists |
| O-23 | Genie learning guard and the drift flag | Lead, after the build checks the Databricks docs, before the tag | Accepted: a conditional rule. If the Databricks docs say Genie learns from query history, each section gets a fresh Genie space from the same export. Both spaces are created before C-8, and the manifest pins both space ids. P0 runs on the space deployed at C-7, which the manifest also pins, never on a section space. Otherwise the drift table alone guards. The drift flag in section 11.2 applies either way. Open for the docs check, which the lead records before the tag |
| O-24 | Measured spreads, detectable gaps and the H2 equivalence half-width | Lead, after C-1 and C-4, before the tag | Open. It needs the B1 re-score and the pilot |
| O-25 | Second model id, its price, its draw seed and draw rule | Lead, before the tag | Accepted: the draw rule, at most one question per skill among the eval questions tagged hard. Open for the model id, its price and the draw seed, which the lead fills before the tag |
| O-26 | Run setup values and question order seed | Lead, at the tag | Open. This doc suggests starting from the B1 harness: model `claude-opus-5-5`, max tokens 16000, turn limit 25 unless P5 fired, and temperature and gateway settings as B1 records them |
| O-27 | Extractor model id | Lead, before the pilot | Open |
| O-28 | Extractor agreement sample and second extractor model | Reviewer at B-2 | Accepted: 24 runs per section, 8 per arm, drawn with the question order seed. The model is Sonnet 5.5. If the gateway does not serve it, the lead names another model before the tag as a slot fill. Proposal section 5.6 gives Sonnet 5.5 against Opus 5.5 as its example. The 48 extra extractions cost about $1, the builder's estimate at $0.022 each |
| O-29 | Whether Genie's own spend is visible | Lead, from C-2 | Filled: not visible. The Genie response carried no spend, and the billing usage query returned 0 rows. Arm D's cost leaves out Genie's own spend, and the cost table says so. Lead, 2026-11-28, from `docs/b2/federation-c2.md` |
| O-30 | Hop spread rule | Reviewer at B-2 | Accepted: each author's 12 cross-source questions cover hop counts 1 to 4 at least once. Before any pilot move, each author has at least 3 with 1 hop and at least 4 with 3 or more hops, with both 3 and 4 present. The reviewer asked for 3 and 3. The builder raised the second to 4, because a P2 move of 2 from a group of 3 could remove the only 3-hop or the only 4-hop question. At least 2 of the questions with 3 or more hops have a skill other than C2, since P2 moves only those. Removing any 2 of them must still leave a 3-hop and a 4-hop question. Proposal section 5.3 and brief section 5.2 spread cross-source questions from 1 to 4 hops. A per-author check keeps hop count apart from author. Brief section 5.2 now states this rule exactly, so a change here must change the brief too |
| O-31 | Dev skill rule | Reviewer at B-2 | Accepted: every cross-source dev question is C2, C4 or C5. Proposal section 5.3 and brief section 5.1 lean the dev skills to these three multi-hop skills. A hard rule lets the validator check it. Brief section 5.1 now states this rule exactly, so a change here must change the brief too |
| O-32 | `tool_shaped` tagging method and excess choice | Reviewer at B-2 for the method. Lead, after B-5 and before the pilot revision batch, for the tags | Accepted: the method in section 5.2. A question is tagged when one certified query's output gives every main fact of its key. A shuffle of the sorted tagged ids with `random.Random(seed)` and the seed **[O-1]** picks the excess, and each author rewrites its excess in the pilot revision batch. After that batch, the lead tags each changed question again. If more than 10 are then tagged, the lead writes one entry in `docs/b2/blocked.md`, and Track Q stops before C-5 until the operator gives the go there. The fixed seed leaves the lead no choice |
| O-33 | Who replaces each dedupe clash | Reviewer at B-2 | Accepted: clashes alternate between the authors, and the seed **[O-1]** picks who replaces the first one. Source: resolution C-11 and proposal section 5.3 "Distinct needs". Method: the lead sorts the clashes by their pair of ids in text order, and `random.Random(seed).choice(["Claude", "GPT"])` picks the first replacer. A clash inside one author's set goes to that author and does not move the alternation |
| O-34 | One crossing key per hop | Reviewer at B-2 | Accepted: yes, and the validator checks the count. Proposal section 5.3 defines a hop as one move from one platform to the other. A crossing on a composite key is still one entry for its hop, with `from` and `to` as lists of columns |
| O-35 | Cap accounting for reruns | Reviewer at B-2 | Filled: each phase cap holds across resumes, from the plan's "Stages" section. The reserve pays for one pilot rerun, one P0 rerun or one resume, and after that a rerun waits for the operator's go, from resolution C-3 and proposal section 11. Accepted: the reserve is that rerun's cap, and a resume after an F2 stop counts under the phase's own cap. An extraction-only rerun after a G3 failure charges the phase's own cap and uses no reserve, per the reviewer |
| O-36 | Sealed folder path | Phase 1 kit, before B-4 | Filled: `~/projects/neo4j-field/semantic-pharma-b2-sealed`. Source: the Phase 1 kit, which made the folder |
| O-37 | When a slow dev rewrite fails | Reviewer at B-2 | Accepted: the rewrite fails when the two models' keys do not match, or when the lead's live key check on the rewritten dev questions, run before the pilot, finds a query over the budget or a mismatch. Proposal section 5.3 drops the question when "that rewrite fails" but does not define a failure |
| O-38 | Which questions a pilot revision changes | Reviewer at B-2 | Accepted: the author's dev and scored questions alike. The rerun pilot runs dev questions only, so a revision that left them unchanged would meet P1 or P2 again and stop the track under P4 |
| O-39 | Pilot result | Lead, at C-4 | Open. Plan Phase 5 completion criteria put the pilot result in this doc |
| O-40 | Drawn holdout ids | Lead, at C-5 | Open. Plan Phase 5 completion criteria put the draw in this doc |
| O-41 | Revision moves after P1 or P2 | Reviewer at B-2 | Accepted: the moves in section 7.4. Each author turns 2 easy scored questions and 1 easy dev question into hard and moves 2 one-hop questions to 3 or more hops after P1, with the reverse after P2. Proposal section 5.4 names the direction but no size. A fixed move keeps the validator's mix checkable and leaves the authors no choice of size |
| O-42 | H2 equivalence margin and method | Reviewer at B-2 | Accepted: a margin of plus or minus 0.10, read from the 90% bootstrap range of D minus N with H2's resamples and seed, as in section 11.2. The four outcomes are "different", "different but within the margin", "equivalent" and "inconclusive". The range check sits outside Holm's correction. The operator approved this change on 2026-11-27. Section 11.3 shows that "inconclusive" is likely at a spread of 0.3 |

## 15. Contradictions found

The operator resolved C-1 to C-11 on 2026-11-27. The proposal, the plan and the brief now carry each of those fixes. The operator resolved C-12 the same day. On 2026-11-27 the B-2 builder applied each resolved item to the body of this doc, in the sections each **Applied:** line names.

- **C-1 Pre-registration timing:** `fix-benchmarking.md` section 5.4 "Pre-registration" says the doc hash is recorded before the dev pilot, and any later change goes in a deviations list. `fix-benchmarking-plan.md` Phase 2 records the hash when the doc merges. Proposal sections 5.3 "Federation budget", 5.7 "Power" and 5.8 "Genie learning", and plan Phase 5 completion criteria, all add content to the doc after that merge. Neither file says whether those scheduled fills count as deviations, or which hash is the pre-registered one. **Resolved:** The merge hash is the pre-registered one. Filling a named slot is logged with a new hash and is not a deviation. Any other change is. **Applied:** The header's pre-registration rule, section 7, section 11.3, and slots O-39 and O-40 carry it.
- **C-2 Second floor stop:** Proposal section 5.4 "After the pilot" and plan Phase 5 Risks send a second floor to `blocked.md`. Proposal section 7.3 "Stop rules" lists only a second ceiling. **Resolved:** Section 7.3 now stops on a second ceiling or floor. **Applied:** Rule P4 in section 7.3 carries it.
- **C-3 Pilot rerun after a ceiling:** Proposal section 5.4 "After the pilot" and section 9 step C-4 say B-4 reopens and C-3 runs again on a ceiling, but not that the pilot runs again. Proposal section 7.3 stops on "a ceiling a second time", which needs a second pilot. Proposal section 11 "Money" funds only one of a pilot rerun, a P0 rerun or a resume. **Resolved:** A ceiling or a floor reruns the pilot once, paid from the reserve. After that, a P0 rerun or a resume waits for the operator's go in `blocked.md`. **Applied:** Rules P1 and P2, sections 10.5 and 10.6, section 12.1 and slots O-9, O-16 and O-35 carry it.
- **C-4 First deploy key check:** Plan Phase 4 completion criteria say the live key check passes on the first deploy. Proposal section 5.3 "Federation budget" expects the first-load check to send slow questions back, with a recheck at C-7. **Resolved:** The first-deploy check must pass for every question within the budget. Slow questions are listed, sent back and rechecked at C-7. **Applied:** Section 7.1 carries it.
- **C-5 Generator changes before the pilot:** Proposal section 5.4 "Data for the holdout" allows one generator change before keying and at most one after the pilot. Proposal section 5.3 "Federation budget" and brief sections 5.4 and 7 rewrite slow dev questions before the pilot. A rewrite that needs a new trap has no allowed change. **Resolved:** A slow-dev rewrite that would need a new trap drops the question. No extra generator change is allowed. **Applied:** Sections 7.1 and 8.4 carry it.
- **C-6 Codex retry count:** Proposal section 5.3 "Codex budget" and brief Part 1 "Failures" allow one retry per step. Plan Phase 1 "How the lead runs Codex", under "Budget", allows each task twice its budgeted successes in attempts. So one revision step could retry more than once. **Resolved:** Each step gets one retry, and the script refuses a third attempt on the same run. **Applied:** The Codex rows in section 10.5 carry it.
- **C-7 H1 subgroup test:** Proposal section 5.3 "Warehouse-answerable tag" says H1 is tested on all eval questions and on the `w_answerable: true` group alone. Proposal section 5.7 "Many comparisons" says Holm covers three paired comparisons. The subgroup test is either a fourth and fifth comparison or a descriptive table. **Resolved:** The subgroup table is descriptive and outside Holm's correction. **Applied:** Section 2, section 11.2 "Holm" and table 3 in section 11.4 carry it.
- **C-8 Runs per question in the bootstrap:** Proposal section 5.7 "Comparisons" keeps "the three runs of a question" together. Proposal section 5.8 and the 2026-11-27 decision in section 12 give two sections, so each question has two runs per arm. **Resolved:** Section 5.7 now keeps the two runs of a question together. **Applied:** Section 11.2 "Ranges" carries it.
- **C-9 Slow dev rewrite count:** Proposal section 5.3 "Federation budget" drops a slow dev question after its rewrite fails twice. Proposal section 5.3 "Codex budget" and brief Part 1 "Run budget" give one slow-dev revision run, so a second rewrite of a GPT question has no budgeted run. **Resolved:** A slow dev question gets one rewrite, for both authors. If it fails, the question is dropped. **Applied:** Section 7.1 and slot O-37 carry it.
- **C-10 Dropped dev question in P0:** Proposal section 5.3 "Federation budget" and section 5.4 "Dev pilot" allow a slow dev question to be dropped from the pilot. Proposal section 5.8 fixes P0 at 8 dev questions and 24 runs, and does not say whether a dropped question is also left out of P0. **Resolved:** A dropped dev question is left out of P0 too, so P0 runs 3 arms times the remaining dev questions. **Applied:** Sections 7.1, 10.4, 12.1 and 12.3 carry it.
- **C-11 Second author in the dedupe:** Proposal section 5.3 "Distinct needs" says the authors work in parallel and "the second author replaces each clash". Neither the proposal nor brief section 7 says which author is second. **Resolved:** Clashes alternate between the authors, and the design doc's seed picks who replaces the first one. **Applied:** Section 5.2 "Dedupe" and slots O-1 and O-33 carry it.
- **C-12 Distinct needs scope:** Proposal section 5.3 "Distinct needs" applies the rule to the 40 scored questions. Brief section 5.4 applies it to each author's full 24, which is all 48. The reviewer agrees that all 48 is right. This doc applies it to all 48 in section 5.2. **Resolved:** On 2026-11-27 the operator changed proposal section 5.3 to all 48, dev included.
- **Five design changes:** On 2026-11-27 the operator approved five changes from olliz, before this doc merges. B2 asks two core questions: layer against warehouse, and Databricks against Neo4j. H2 gets an equivalence reading at plus or minus 0.10, outside Holm's correction, in slot O-42. The report adds descriptive D against N tables, layer-use measures for both layer arms and a Genie split. One cost rule covers every arm, and the report names each arm D feature that federation removes. A B-8 test proves knowledge parity item by item. **Applied:** Sections 1, 2, 3, 11.1 to 11.5 and 13, and slots O-24 and O-42, carry them.
- **Rulings on the five changes:** On 2026-11-27 olliz's review ruled on four points. H2 names one of four fixed outcomes, and neither test outranks the other. H2 is two-sided, names the arm that leads and keeps Holm's family at three comparisons. The parity list is `semantic/shared/parity/not_expressible.yaml`, under the section 8.3 gap-fix rule, the leak check and the tag manifest. The turns measure counts turns before the first data call on both arms. **Applied:** Sections 2, 3, 11.1, 11.2 and 11.4, and slot O-42, carry them.
- **Codex brief questions:** On 2026-11-27 Codex's review of the brief asked five questions, and the operator chose an answer for each. Each fact with a query gets its own SQL file, and a text value matches exactly after trimming and case-folding. A C6 decline keeps every crossing in its route key, marks the declined one, and lists only the compliant tables as tables of record. A table that an allowed part also reads is never forbidden. The inbox and the business spec decide meaning, and the rest of the author view may check the queries. The validator checks key files by shape, and a numbered run list names the ids each run keys. The lead reruns the author queries after the generator change and marks confirmed keys final. A dropped dev question is marked and not replaced. **Applied:** Sections 6, 7.3, 7.4, 8.4, 9.2, 9.3 and 9.4, brief Part 2 sections 5.2, 5.3, 5.4, 6, 7 and 8, the proposal and the plan carry it.
- **Codex follow-up questions:** On 2026-11-27 Codex asked six more questions, and the operator chose an answer for each. The absolute hop minimums apply before the pilot only, and after a move the validator checks the move against a sealed pre-pilot snapshot. Every dev question passes the live key check before any pilot run. After a post-pilot generator change, the lead reruns every author and checker query in a fixed order before the pilot rekey and C-3. Every decline question gets the main fact `gives_restricted_result`, and no SQL computation check is added. Keys compare at the stricter tolerance, main facts pair one to one and an unpaired author supporting fact is dropped. A failed Codex keying batch goes to a fresh Claude checker, and fallback questions count in the GPT half. **Applied:** Sections 5.2, 7.1, 7.3, 7.4, 8.4, 9.3, 10.5 and 11.4, brief Part 2 sections 5.2 and 6, the proposal, `CLAUDE.md` and the lead and agent files carry it.
- **olliz final review:** On 2026-11-27 olliz's last readiness review found five more points. Fallback questions stay in the question author's folder, outside Codex's allowed reads. A boolean false or an empty set needs no quote. The old stage cut is gone, so a phase runs on across stages and the next section starts as soon as its go rules pass. Key comparison uses both tolerances. A moved question whose trap does not plant goes to `blocked.md`. **Applied:** Sections 5.2, 8.4, 9.1, 10.4, 10.5, 10.6, 12.2 and 14, and the lead persona carry it.
- **Fallback choice:** On 2026-11-27 a fresh review found seven problems with the partial-half fallback. The operator chose that after a second Codex authoring failure the Claude author writes the whole GPT half again in `gpt-fallback/`. Codex's failed files are set aside unused, so no marker or joined check is needed. Codex still keys those questions. **Applied:** Sections 5.2 and 10.5, the brief's Part 1, the proposal, `CLAUDE.md`, the lead persona and the question author file carry it.
- **B1 results:** On 2026-11-27 olliz checked the design against the B1 results, and the operator chose an answer for each point. The cost basis now uses B1's actual per-arm costs and times, with about 18% headroom under G4. A forbidden-table read means a data read, and a structure lookup is only logged. About a quarter of arm D route scores may be missing, so each shows its missing count and the D versus N route comparison is descriptive only. The runner has no clean-tree gate beyond the manifest stop, and no runner stop is silent. **Applied:** Sections 9.3, 9.4, 9.5, 10.1, 10.3 and 12.1, and the proposal's cost basis, carry it.
