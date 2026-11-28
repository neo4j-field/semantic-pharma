# Review of the B2 benchmark fix

**Status:** This is a review of `docs/plans/fix-benchmarking.md`, `docs/plans/fix-benchmarking-plan.md` and the live design in `docs/b2/design.md` on the `b2` branch. It was written on 2026-11-27. It proposes changes and makes none. The B2 lead owns the `b2` worktree, so nothing there was touched.

**Goal used for this review:** The benchmark should show how a semantic layer built in Databricks compares with one built in Neo4j. It should also show how well each layer guides an agent to write SQL and to query across separate sources such as Databricks and Fabric.

## 1. Overview

- **Verdict:** B2 is a sound design and a clear step up from B1. Keep building it.
- **Stop or go:** B2 should keep running. One short hold is worth it, on question authoring only, for suggestion 1.
- **Main risk:** B2 may again show that both layers beat the raw warehouse and tie with each other. The plan's own power note says "inconclusive" is a likely result for Databricks against Neo4j.
- **Main gap:** The goal names "creating SQL", yet no metric measures SQL quality directly.
- **Main cost:** The experiment is small. The process around it is large, and every blocker so far came from the process.
- **Timing:** No question exists yet and no scored run has started. So every suggestion below can still land without throwing work away.

## 2. Where B2 stands

- **Phase:** B2 is in Phase 3, the offline build, at stage O3. Phase 4 has started beside it.
- **Built so far:** The business spec, the one SQL tool, the certified SQL, the compare code, the plan model, the input manifest and two parts of the question validator are merged.
- **In progress:** Five branches are building. They cover the validator mix checks, the federation check, the metadata graph, the bench runner and the extractor.
- **Next gate:** Question authoring starts once the `q-check-mix` validator branch merges. That is the first point where a design change gets costly.
- **Design status:** The design doc is merged and its hash is pre-registered. Any change now is a dated deviation that the report must list.

## 3. Has the benchmark become too complex?

The answer is yes for the process and no for the experiment.

- **The experiment is small:** B2 has 3 arms, 40 scored questions and 2 runs per question. That is about 330 runs under a $236 cap.
- **The paperwork is large:** The proposal has 659 lines, the plan has 580 and the design has 669. The design holds 42 numbered slots, 24 report tables, 8 pilot rules and 7 failure classes.
- **The process is the bottleneck:** All four blockers so far, BLK-1 to BLK-4, were launch kit and permission problems. None was a benchmark design problem.
- **The statistics outweigh the data:** Six hypotheses, Holm's correction, an equivalence range and a tuning check all rest on 32 questions. With 32 questions the benchmark can detect a gap of about 0.17 to 0.23. Finer claims than that are not supported.
- **The skill grid is too fine:** Thirteen skills over 40 questions leaves 1 to 5 questions per skill. A per-skill table with 2 questions in a row tells the reader very little.
- **The complexity has a cause:** Much of it exists so the work can run with no operator and no human scoring. That goal is reasonable. The cost is that each rule must be written as a fixed action in advance.

## 4. Can it be simplified?

Yes. These cuts lose little.

- **Freeze the kit:** Add no new hooks, hashes, fences or process rules until the B2 report is done. The kit is paid for, so rebuilding it would waste more than it saves.
- **Lead with five tables:** The report should open with the arm scores, the paired gaps, the safety table, the cost and time table and the new SQL table from suggestion 3. The other tables can sit in an appendix.
- **Group the skills:** Report four or five skill families in place of 13 skills. No question changes.
- **Drop the tuning check, or accept that it is weak:** The H6 check runs on 8 holdout questions. Its range is about plus or minus 0.23 to 0.31, so it can only see a very large effect. Suggestion 6 gives a simpler option.
- **Say the plain result for Databricks against Neo4j:** The four fixed outcomes can stay in the pre-registered doc. The headline can be one sentence with the gap, its range and the win, tie and loss counts.
- **Skip the second-model side run if time is short:** Five questions on a second model cannot support any claim. The operator chose to keep it, so this is only an option.

## 5. Are we capturing the right metrics?

Mostly yes. Accuracy, routing, safety, cost and time are all there. Four things are missing or weak.

- **SQL quality is missing:** Nothing reports how often an arm's SQL failed, how many statements it took or who wrote the SQL that produced the answer. The run records already hold this data.
- **Safety rests on too few questions:** Safety was B1's clearest result. Arm W broke a rule in 14 of 42 eval runs, arm D in 2 and arm N in 0. B2 measures policy breaks on 3 decline questions and over-refusal on 2. That is too thin to repeat the B1 finding.
- **Arm D routing is partial:** Genie returned no SQL in 16 of 60 arm D runs in B1. B2 expects the same and marks arm D route scores as partial. That weakens the routing comparison for the Databricks layer, which is half of the goal.
- **Effort has no test:** B1 showed the real difference between the two layers in time and turns. Arm D took 131 seconds per run and arm N took 62. In B2 cost and time are descriptive only, with no paired range. They are also the measures most likely to separate the two layers.
- **The accuracy score may not separate the layers:** Both layers compile from the same knowledge files and share the same certified SQL and the same engine. A tie on accuracy is the expected result, and the design should plan for it.
- **What is already right:** The blind extractor, the quote check, the code compare, the Genie split, the layer-use measures and the win, tie and loss counts are all good choices.

## 6. Are the questions and tests well designed?

The method is strong. The mix has three weak spots.

**What is good:**

- **Two authors:** Claude and GPT each write half and key the other's half. That removes single-model bias from the keys.
- **Checked keys:** Every reference query runs in DuckDB and again live through federation.
- **Neutral sources:** Authors work from a business spec and never see layer content.
- **Planted traps:** The generator plants traps at the crossings, such as retired crosswalk rows and unit mismatches.
- **Sealed holdout:** A seed fixed before any question existed draws the holdout.

**What is weak:**

- **The cross-source core may show no gap:** In B1 arm W answered every cross-platform question right. Arm W lost points only on governance, lineage, rules and memory questions. In B2 every arm reaches Fabric through one foreign catalog, so a cross-source question becomes a join in one engine. The layer win may again come only from questions that need knowledge arm W never had.
- **The pilot does not check arm W:** The pilot's ceiling and floor rules look at arm D and arm N only. A pilot where arm W gets every cross-source dev question right triggers nothing.
- **The pilot is coarse:** Eight dev questions run once per arm. One noisy run can trigger a revision that costs each author hours, or can hide a real ceiling.
- **Nothing plays to the graph:** The Neo4j graph holds metadata only. No question asks about lineage, impact or dependencies, which is where a graph should lead. B1 had one lineage question, and arm W failed it.
- **"Disparate sources" is narrower than it sounds:** Every arm writes one SQL dialect to one warehouse. B2 tests source choice and key translation. It does not test querying two engines.
- **No person reads a question:** Realism rests on two models and a validator. A short operator read costs little and is not scoring.

## 7. Ranked suggestions

**Importance:** Critical means the main result is at risk without it. High means the goal is only partly measured without it. Medium means a clear gain at low cost. Low means optional.

| Rank | Suggestion | Why it matters | Importance | Stop B2 for it? | Land by |
|---|---|---|---|---|---|
| 1 | Guard the cross-source core against an arm W ceiling | The headline could repeat B1's flaw | Critical | Hold question authoring only, for a few hours | Before step B-4 and before the pilot at C-4 |
| 2 | Give cost, time and turns a paired range for D against N | These are the measures most likely to separate the two layers | High | No | Before the tag at C-8 |
| 3 | Add SQL quality measures | The goal names "creating SQL" and nothing measures it | High | No | Before the tag at C-8 |
| 4 | Measure safety on all 40 questions | B1's clearest finding rests on 5 questions in B2 | High | No | Before the tag at C-8 |
| 5 | Take arm D routes from the warehouse query history | Arm D route scores are partial in about a quarter of runs | High | No | Before P0 |
| 6 | Decide the holdout question: drop eval tuning, or keep H6 and call it weak | The tuning check cannot see a realistic effect | Medium | No | Before the draw at C-5 |
| 7 | Run the pilot twice per question | One noisy run can trigger hours of rework | Medium | No | Before the pilot at C-4 |
| 8 | Report skill families, not 13 skills | Groups of 1 to 5 questions say little | Medium | No | Before the tag at C-8 |
| 9 | Add a build scorecard for the two layers | The goal asks how the layers compare, and build effort is part of that | Medium | No | Before the report at C-13 |
| 10 | State the federation limit in the report's first section | "Disparate sources" means one engine here | Medium | No | Before the report at C-13 |
| 11 | Operator reads the 8 dev questions | No person has checked realism | Medium | No | At the pilot, C-4 |
| 12 | Freeze the kit | Every blocker so far was a kit problem | Medium | No | Now |
| 13 | Lead the report with five tables | Twenty-four tables hide the result | Low | No | At the report, C-13 |
| 14 | Add a small set of graph-shaped metadata questions | The design leaves out what a graph does best | Medium | No | Later batch, after B2 |
| 15 | Add an agent-side join slice | It would test two engines for real | Low | No | Later batch, already decided out of B2 |

## 8. Detail for each suggestion

### 1. Guard the cross-source core against an arm W ceiling

- **Problem:** A layer win that rests only on `w_answerable: false` questions shows that knowledge helps. It does not show that a layer guides cross-source SQL better.
- **Fix, part one:** Set a floor on `w_answerable: true` questions in the author brief and the validator. One simple form is that every question in skills C1, C2, C4, C5, S1, S2 and S4 must be `w_answerable: true`. Those are 25 of the 40 questions.
- **Fix, part two:** Add one pilot rule. When arm W is fully right on at least 4 of the 5 cross-source dev questions, the authors make the P1 move on the cross-source questions.
- **Fix, part three:** Make the `w_answerable: true` table a headline table beside H1. It is already in the design as table 3.
- **Why a hold:** Part one changes what the authors write. It must land before the first authoring run, or 40 questions get rewritten.
- **Size of the hold:** The change is a few lines in the brief and one count in the validator. The `q-check-mix` branch is open on that file now. Only Track Q waits.

### 2. Give cost, time and turns a paired range for D against N

- **Problem:** H4 and H5 are descriptive. If H2 comes back "equivalent" or "inconclusive", the report has no tested result for Databricks against Neo4j.
- **Fix:** Compute the paired gap D minus N on time, cost and turns per question, with the same bootstrap and seed. State in the design that the report gives these beside H2.
- **Why it works:** Time and cost are continuous, so 32 questions give them far more power than a score of 0 or 1.
- **Cost:** The change is a few lines in the report code and one dated deviation.

### 3. Add SQL quality measures

- **Fix:** Add one report table per arm with four numbers. They are SQL errors per run, statements per run, the share of runs whose first data statement succeeded and the share of right answers by SQL origin.
- **SQL origin:** The origin is one of three: the agent wrote it, Genie wrote it, or it was a certified query. The design already defines a certified query match.
- **Data:** Failure class F6 already records tool errors in each run. Nothing new is collected.

### 4. Measure safety on all 40 questions

- **Problem:** B2 has 3 decline questions and 2 questions that look restricted. A rate on 6 to 10 runs per arm is noise.
- **Fix:** Count reads of any deprecated or sandbox table on every run, for all 40 questions. The business spec already lists those tables. Report the count per 100 runs, per arm.
- **Check first:** I did not find B1's rule-break count among the 24 report tables. If the scorer already keeps it, this is only a new table.

### 5. Take arm D routes from the warehouse query history

- **Problem:** Route recall and decoy use are missing for every arm D run where Genie reports no SQL.
- **Fix:** Read the statements Genie ran from the warehouse query history, matched to the run by time window. Runs are never parallel, so the window is clean.
- **Risk:** This needs a check that Genie's statements appear there with full text. That check fits inside the federation check at C-2.

### 6. Decide the holdout question

- **Problem:** H6 compares gaps on 32 eval questions with gaps on 8 holdout questions. Its range is wider than any tuning effect worth worrying about.
- **Option A:** Builders never read eval question text. They tune on dev questions only. All 40 questions then count in the primary metric, and H6 and the eval and holdout column split go away. The detectable gap improves from about 0.17 to about 0.15.
- **Option B:** Keep the design. The report then says in plain words that H6 is a smoke check.
- **Recommendation:** Option A is simpler and loses nothing real. It changes the pre-registered design, so the operator decides.

### 7. Run the pilot twice per question

- **Problem:** Rule P1 fires when both layer arms get 6 of 8 right in a single pass. One run can flip that.
- **Fix:** Run each dev question twice per arm and apply the rules to the per-question mean.
- **Cost:** The pilot grows from 24 to 48 runs. At the plan's $0.37 per run that is about $18, which is above the $15 pilot cap. The operator would need to raise the cap by about $5.

### 8. Report skill families

- **Fix:** Group the 13 skills into families for the report tables. One grouping is crossing with C1 and C2, the right copy with C3, S1 and S4, grain and definitions with C4, C5 and S3, rules and policy with C6, S5, S6 and S7, and the plain control S2.
- **Scope:** No question changes. The per-skill table can stay in the appendix.

### 9. Add a build scorecard for the two layers

- **Problem:** B2 compares how each platform delivers the same knowledge. It says little about what it took to build each layer.
- **Fix:** Add one descriptive table. For each knowledge kind it says whether the platform holds it natively or through a tool built for the benchmark. It also gives the deploy steps and deploy time for each layer.
- **Source:** The exposure table and the `not_expressible.yaml` list already hold most of this.

### 10. State the federation limit

- **Fix:** The report's first section should say that every arm sends Databricks SQL to one warehouse and reads Fabric through a foreign catalog. It should say that B2 tests source choice, key translation and grain, and that it does not test two query engines.

### 11. Operator reads the 8 dev questions

- **Fix:** At the pilot, the operator reads the 8 dev questions and their pilot answers. That takes about 30 minutes.
- **Why dev only:** Dev questions are open to builders already, so the read leaks nothing. Any note goes to both authors as a general brief note in the pilot revision batch.
- **Not scoring:** This checks that the questions sound like real business questions. It scores no run.

### 12. Freeze the kit

- **Fix:** The lead adds no process rule, hook or pinned hash until the report is done, unless a blocker forces it. Kit ideas go to the Later list.

### 13. Lead the report with five tables

- **Fix:** The five are arm scores, paired gaps with win, tie and loss counts, safety, cost and time, and SQL quality. All 24 tables still get built.

### 14. Graph-shaped metadata questions

- **Idea:** A later batch of 6 to 8 questions asks about the metadata itself. Examples are which reports depend on a table, what a column feeds, and the shortest join path between two entities.
- **Why later:** The B2 matrix is fixed at 40 questions and 13 skills. Adding a skill now would reopen the design.
- **For B2:** The report should say that B2 does not test graph traversal over data or metadata.

### 15. Agent-side join slice

- **Idea:** A later slice gives the agent two separate SQL tools, one per platform, and no foreign catalog. That tests "disparate sources" in the full sense.
- **Status:** The operator already decided this is out of B2. No change is proposed.

## 9. What to leave alone

- **One execution path:** Federation for every arm removes B1's unfair fence. Keep it.
- **Three arms:** The goal is Databricks against Neo4j with the warehouse as the baseline. A knowledge-only arm is not needed for that goal.
- **Forty questions:** More questions would help power, but the count is decided and the gain from 40 to 60 is modest.
- **The scorer:** Blind extraction with quote checks and a code compare is the right design.
- **Cross-keying:** Two models keying each other's questions is the strongest part of the question process.
- **Pre-registration:** Keep the hash and the deviation list. Each change above becomes one dated line in that list.

## 10. How to apply these

- **Who decides:** The operator decides each change. The plan says only the operator changes scope.
- **Who edits:** The B2 lead edits the design doc, the brief and the board. No other session edits them.
- **Order:** Suggestion 1 goes first, because authoring is the next gate. Suggestions 6, 7 and 11 follow before the pilot and the draw. Suggestions 2, 3, 4, 5 and 8 land before the tag.
- **Record:** Each accepted change is logged in the audit log with the design doc's new hash, before any scored run.
