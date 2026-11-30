# B3 benchmark design review, v2

- **Reviewer:** This review is by gogogo, a fresh session with no part in building B3.
- **Read at:** Every file was read at commit `58487384` on `origin/b3`. Line numbers refer to that commit.
- **Scope:** The review judges two things together. Is B3 a valid evaluation, and is it as simple as a valid evaluation can be?
- **Order of work:** Sections 1 to 5 and appendices A to C were written before I read seq's review. Appendix D compares the two.

## 1. Summary

B3's core mechanics are sound. It pairs arms by question, tests with a question-level bootstrap, freezes the pool before any layer sees it, and feeds one knowledge commit to both layers. It is still at risk of a second result nobody can read. The W trial keeps every broken question, and it removes every question where a layer could be seen to hurt. The design is also heavier than a valid test needs: 28 tested rows in 6 families, a readiness test whose fallback rewrites rows, and 18 fill slots. The top three fixes are these:

1. Check every W trial miss against its key before the scored pool freezes.
2. Remove the tuned D readiness fallback, and cut the tested rows to one family of 6 accuracy gaps.
3. Report the W gaps as a rescue rate, and add a small control group of questions W got right.

With those three, B3 is valid and its rule set is about half the size.

## User decisions on this review

The user answered these in a dialog with gogogo at about 2026-11-30T00:15Z to 00:19Z, after reading the summary. toq applies them. The text below states what the user chose and adds nothing.

| Topic | The user's choice | Fix table rank |
|---|---|---|
| Key check on W trial misses | Add the key check. A reviewer checks each W trial miss against its key before the scored pool freezes. | 1 |
| Readiness fallback and tested rows | Both simplifications. The batch waits until tuned D is ready, with no fallback. The tested rows become one Sonnet family of 6 accuracy gaps among W, K, T and N. Cost, time, tokens and safety are descriptive. | 2 and 3 |
| Control group | Add 15 questions W got right, on top of the 60. | 4 |
| Untuned D | Keep it as an approximate, descriptive arm at one run per question. The user asked: "can we cut the runs in half and just do an approx". | 9 |
| Run plan | "Also halve Haiku". Untuned D, the control group and Haiku run once per question. Sonnet W, K, T and N keep two runs. | new |

**The run plan the user chose:**

| Section | Runs | Estimate |
|---|---|---|
| Sonnet W, K, T and N, 60 questions, 2 runs each | 480 | $105 |
| Sonnet untuned D, 60 questions, 1 run each | 60 | $17 |
| Haiku W, T and N, 60 questions, 1 run each | 180 | $14 |
| Control group, 15 questions, 1 run each, Sonnet W, K, T, N and Haiku W, T, N | 105 | $17 |
| W trial, Sonnet | 130 | $25 |
| **Total** | **955** | **about $178** |

- **Source of the estimates:** The per-run prices are those in `docs/b3/benchmark-design.md:138-144`. Today's plan is 1,090 runs at about $190.
- **What follows from it:** Every Haiku row, the untuned D rows and the control rows are approximate and descriptive. Only the 6 Sonnet accuracy gaps are tested. The cross-model row of section 3.5 is reported with a range and is not a tested row.
**Second dialog, at about 2026-11-30T00:25Z:**

| Topic | The user's choice | Fix table rank |
|---|---|---|
| Extractor | "Blind check of the sample". A reader who cannot see the arm checks each sampled answer against its extracted values. The report gives extractor error rate and failed quotes for each arm. The final answer block does not change. | 5 |
| Candidate count | "Write about 180". That is 60 candidates for each skill group. | seq's DS9 |
| Process | "One page, no line budget". A one-page pre-registration, a run manifest for hashes, seeds and tags, and the `eval` line budget retired for B3. | 10 |
| Smaller fixes | All four: the billed-parts cost table, T minus N by skill group with a resample inside skill groups, the change list in place of the hours cap, and the power and run-order notes. | 7, 8, 12, 13, 14 |

- **The conflict rule:** The user added, in their own words: "toq also asked questions so if there is conflict in answers go with toq". Where an answer the user gave toq differs from one recorded here, toq's version stands.
- **Effect on the run plan:** 180 candidates raise the W trial from 130 to about 180 runs, about $10 more. The total becomes about 1,005 runs and $188.
- **Not chosen:** Rank 11, the answer lines in the final answer block, was offered and not chosen. Rank 6 follows from the run plan: the Haiku gap minus the Sonnet gap is a descriptive row with a range.

**toq's dialog, at about 2026-11-30T00:40Z:**

toq added this part. Under the user's conflict rule, these answers stand over anything above that differs. The answers word for word are in toq's scratch file `user-decisions-0040.md`.

| Topic | The user's choice |
|---|---|
| Replicates | "1 run everywhere". Sonnet W, K, T and N run once per question, like every other arm. This replaces the 2 runs in the run plan above. |
| Pool size | "Check difficulty first". seq found that s, W's per-run miss rate in B2, is 0.10. Before the full pool is written, W runs once on about 30 dev questions, at about $6. That run is a live step and needs the user's go when it comes. If W misses too few, the authors write harder questions before the real trial. This drops the design's "No dry run" line. |
| `b3-families` tonight | "Trim to your choices now". The builder drops rule 1 and families B and C as tested rows. It keeps only the 6 Sonnet accuracy gaps. |
| This file | "Commit to docs/b3/". toq commits it as `docs/b3/review-v2.md`. |

## 2. Overview of B3 as I read it

- **Question:** B3 asks whether a semantic layer makes an agent more accurate than the raw warehouse on questions the raw warehouse gets wrong. It also asks whether the gain comes from the layer's content or from its platform, and whether a weaker model gains more.
- **Arms:** There are five arms. W is the raw warehouse. D is the Databricks layer as B2 left it. T is the tuned Databricks layer, which is D's tools plus `uc_get_context`. N is the tuned Neo4j graph layer. K is W's tools with the shared knowledge text in the prompt.
- **Models:** Sonnet runs all five arms. Haiku runs W, T and N.
- **Pool:** About 130 candidates are written in three skill groups. Each runs once on W with Sonnet. This is the **W trial**. A candidate W gets right is dropped. A seeded draw then takes 20 survivors from each group, for 60 scored questions.
- **Size:** Each question runs twice on each arm. That is about 1,090 runs with the trial, at about $190.
- **Scoring:** An LLM extractor reads each final answer and reports a value for each fact. Code compares the values with the key. The tested score is the lenient one, `lenient_strict`. The strict score is a side row.
- **Statistics:** Each gap is a mean over questions of the per-question difference. A percentile bootstrap over questions gives the range and the p-value. Holm's correction runs inside 6 families: accuracy, effort and cost, and safety, for each model. Nothing is controlled across families.

## 3. Main areas needing fixes

### 3.1 The W trial fills the pool with broken questions

**What is wrong:** The trial keeps every candidate W misses. A question with a wrong key, unclear wording or a bad extract prompt is missed by W every time, so it always survives. The pre-registration then blocks the one check that would catch it. seq's key review is blind to the trial results, no survivor is dropped by hand, and keys never change after the freeze.

**Why it matters:** B2 shows the size of the risk. W missed at least one run on 15 of 39 questions under the strict score. Every arm failed both runs on 9 of those 15. The diagnosis traces 3 of the 9 to the key or the extract prompt, and the sealed review rated 2 more as ambiguous. The lenient score and the format contract will clear the format misses. They will not clear a case like GQ17, where the extract prompt caused a zero on all 6 runs. A question nobody can pass adds zero to every gap. If a third of the 60 are like that, a true gap of 0.30 reads as 0.20, and the reader cannot tell a weak layer from a weak pool. This is the same failure B2 had, now selected for.

**The simpler, sounder option:** Add one step between the trial and the scored-pool freeze. A reviewer reads each W trial miss beside its key and its extracted values. The reviewer sees no layer result, because none exists yet. If the key or extract prompt is wrong, the reviewer fixes it and the trial run is scored again. If W is then right, the question is dropped under the normal rule. This step can only remove questions or correct keys before any layer runs, so it cannot favor a layer. The diagnosis already asks for it at `docs/b3/b2-diagnosis.md:235`.

### 3.2 The W gaps measure a rescue rate, and harm cannot be seen

**What is wrong:** The design file says the W gaps are "conditional on a pool selected by W". That is true, and the scored W runs are fresh, so the test is fair. Three limits are still understated.

- **The claim is narrow:** A3, A4 and A5 measure how often a layer rescues a question W tends to miss. They do not measure the gain on a normal workload. The authors also aim the candidates at W misses, so the pool is built to need layer knowledge.
- **Harm is removed:** In B2, W scored right and a layer scored wrong on some runs of GQ19, CQ10 and GQ24. Every such question is dropped by the trial. B3 cannot show a layer breaking a question the raw warehouse answers.
- **Any change looks like a gain:** On a pool where W sits near its floor, any arm that behaves differently from W moves up. K, T and N will all show a gain over W for this reason alone. In B2's strict scores, N minus W was about 0.05 on all questions and about 0.19 on the questions W missed.

**The simpler, sounder option:** The minimum fix costs nothing. Word the three rows as "on questions W missed in the trial", and report the trial's survival rate and W's trial score on all candidates. The better fix adds a **control group**: 15 questions drawn at random from the candidates W got right, run on every arm. It shows harm, and it lets the report give one weighted gap for the whole candidate pool. It costs about 150 Sonnet runs and 90 Haiku runs, or nothing if 15 of the 60 slots are used.

### 3.3 The readiness test and fallback should go

**What is wrong:** If tuned D fails a four-part readiness test, both models run untuned D in its place. A1 and B1 to B4 are dropped. A2, A3, B5, C1 and C3 are relabeled. The report code takes the readiness result as an input, swaps arms and raises on a mismatch.

**Why it matters:** This is the largest piece of avoidable complexity in the design. It also weakens the study. A relabeled A3 tests the B2 layer against W, which B2 already ran. The scored batch is an "After B3" step with its own go, so no date forces the fallback.

**The simpler option:** State one rule. The scored batch does not start until tuned D is ready. That removes the readiness slot, the relabel rules, rule 1 of the `b3-families` brief and its four-case test.

### 3.4 Too many tested rows, and several test nothing

**What is wrong:** Sonnet has 18 tested rows and Haiku has 10. Six families each run at 0.05 with no control across them. If no effect is real, the chance of at least one false pass is about 26%. Several rows cannot fail in an interesting way.

- **B8:** K's prompt carries the knowledge text, so K costs more than W by construction.
- **B7 and B6:** B2 already showed N's context and cost against W.
- **B1 to B4:** These ask whether tuning changed D's effort. That is an engineering question.
- **Family C:** The design itself says it may be inconclusive, and it adds the k = 5 rule to cope.
- **A6 without a twin:** N minus K is tested and T minus K is not. The content-against-platform question is asked of one layer only.

**The simpler option:** Keep one tested family, on Sonnet, on accuracy. It holds the 6 pairwise gaps among W, K, T and N. T, N and K minus W are one-sided. T minus N, T minus K and N minus K are two-sided. That is the same count as today's family A, and it is symmetric between layers. Time, turns, tokens, cost and safety become descriptive rows with ranges and event counts. A reader loses nothing, because a range is shown either way.

### 3.5 The Haiku question is not tested

**What is wrong:** The Haiku question is "does a weaker model gain more from a layer?". That is a difference between two gaps. The design gives Haiku its own three families and leaves the cross-model comparison descriptive, as metric 8. If Haiku's rows pass and Sonnet's do not, readers will take that as proof. It is not proof, because the two models have different noise.

**The simpler option:** Replace Haiku's three families with one row for each layer. For each question, take the layer's gap over W on Haiku, minus the same gap on Sonnet. Use the same bootstrap. Expect a wide range at 60 questions, and say so. The claim "Haiku gains more" is made only if the range excludes zero. Note also that Sonnet's W picked the pool, so Haiku's W is not at its own floor.

### 3.6 The extractor is the least checked link

**What is wrong:** Every score passes through an LLM extractor. It is blind to the arm and it scrubs tool names, which is good. It also needs a word-for-word quote, and a quote that fails twice leaves the fact "not given", which scores as wrong. B2 showed three kinds of extractor damage. Two runs on GQ24 gave the same figures and scored 1 and 0. GQ17 scored 0 on all 6 runs because of its extract prompt. Four runs had an unread fact. Arms write answers in different styles, so extractor errors can differ by arm.

**Why it matters:** A gap of 0.13 is about 8 questions out of 60. A handful of extractor misses on one arm is the same size.

**The simpler, sounder option:** The code already draws 8 runs for each phase, section and arm into `extract-sample.jsonl`, and it counts failed quotes for each run. The pre-registration says nothing about either. Add two lines to it. A reader who cannot see the arm checks each sampled answer against its extracted values. The report then gives the extractor error rate and the failed quote count for each arm, beside the accuracy rows. One more optional step would cut the risk at the source. The final answer block, the same for every arm, could ask for one line per requested item in the stated format. Then the strict and lenient scores should nearly agree, and the strict twin rows can shrink to one "format miss rate" row for each arm.

### 3.7 Cost and time rows measure the wrong thing

**What is wrong:** The tested cost is model tokens at the runner's list prices. It leaves out Genie, the warehouse and Aura. In B2 the gap between D and N was $0.007 a run recorded and $0.086 a run billed. A buyer cares about the second figure. A test on the first can pass or fail for reasons that vanish on the bill. Wall time is paired within a question, which is good. It still mixes in Genie latency, warehouse warm-up, provider load and the route. I found no setting that turns the warehouse result cache off.

**The simpler option:** Test nothing on cost or time. Give one cost table built from billed parts: model tokens at the route's real price, warehouse seconds, Genie, and Aura's share named even if it is not measured. Give wall time with medians and say what it includes. Turns and tokens are the sturdy effort measures. If the direct API switch lands, use one route for the whole batch, as the plan already says.

### 3.8 Power is stated for B2's pool, not B3's

**What is wrong:** The detectable gap of 0.13 uses B2's spread of 0.28. B2's pool was mostly ties. B3's pool is chosen so that arms disagree, so per-question gaps will sit near 0, 0.5 or 1 more often. A spread near 0.45 gives a detectable gap near 0.20. That is fine for the W gaps if a layer rescues a third of the questions. It is weak for layer against layer. A6's equivalence outcome needs the whole 90% range inside plus or minus 0.10. At a spread of 0.40 the half-width is about 0.085, so A6 reads "inconclusive" unless the observed gap is almost exactly zero.

**The simpler option:** State power as a range now, for spreads of 0.28 and 0.45. Recompute it from the scored W runs' spread at the freeze, as a planning figure. Say in advance that layer-against-layer rows can show only a large gap. A lower-cost design change exists for a later batch: B2's replicates agreed on 92% to 97% of questions, so 120 questions run once would buy more power than 60 run twice, for the same run cost and double the authoring.

### 3.9 The untuned D arm is the user's call

**What is wrong:** Untuned D serves only A1 and B1 to B4. Those ask whether tuning helped D. N is tuned too and has no untuned twin, so the design answers the question for one layer only. The arm costs about 120 Sonnet runs, a second Genie space and the fresh-space rules.

**The simpler option:** Drop it, or keep it as a descriptive arm with no tested rows. The user kept it in rev 10, so I flag it and do not rank it high.

### 3.10 Process weight

**What validity needs:** Validity needs the two pool freezes with hashes, the tested rows fixed before the first scored run, the seeded draw, one tag, frozen keys, and tuning on dev questions only.

**What is ceremony:** The version chain runs 1, 1.1, 1.2 and then 2. Most of the 18 fill slots are facts about the run, such as hashes, seeds and tags, and they belong in a run manifest. The readiness test, the k = 5 rule and the A2 label rules exist only to support rows that sections 3.3 and 3.4 remove. The `eval` line budget was set and then raised three more times in one day, and a fifth change is queued for the scoring rows. A budget that is raised each time it binds is not a control.

**The simpler option:** Aim for a one-page pre-registration: the question, the arms, the pool rule, the 6 tested rows, the test method and the failed-run rule. Everything else goes in a manifest written by the run.

### 3.11 Smaller points

- **T minus N depends on the mix:** The pool has 20 "Graph" and 20 "Databricks" questions. Equal counts do not mean equal difficulty, and the trial may thin one group more than the other. Report T minus N for each skill group beside the headline, and state that the headline is an average over a chosen mix.
- **The bootstrap ignores the skill groups:** The draw is by group and the resample is not. This matters only if a group comes up short. A resample inside each group fixes it in a few lines.
- **Hours are a soft fairness measure:** Agents build both layers, so hours mean little. The list of changes and the shared dev questions carry the fairness claim. Keep those and drop the cap slot.
- **Run order between models is unstated:** Arms are shuffled inside each question for one phase. If Sonnet and Haiku run as separate phases, cross-model time compares two different days or hours. Say so beside metric 8.

## 4. Fix table

Severity: Critical means the scored batch would give a wrong or unreadable answer. Complexity says whether the fix removes rules, adds them or neither.

| Rank | Severity | Fix | Why | Where | Effort | Complexity |
|---|---|---|---|---|---|---|
| 1 | Critical | Check every W trial miss against its key and extract prompt before the scored-pool freeze. Fix and rescore, then apply the normal drop rule. | Broken questions always survive the trial. They pull every gap toward zero, as in B2. | `docs/b3/preregistration.md:90-94`, `docs/b3/benchmark-design.md:72`, `docs/b3/b2-diagnosis.md:235` | 2 to 4 reviewer hours, no code | Adds, small |
| 2 | High | Remove the tuned D readiness test and fallback. The batch waits until tuned D is ready. | It rewrites 5 rows and drops 5 more, for a deadline that does not exist. | `docs/b3/preregistration.md:39`, `:51`, `:58-73`, `:133`; `docs/b3/briefs/b3-families.md:17-20` | Doc edit, less code to build | Removes |
| 3 | High | One tested family: 6 pairwise accuracy gaps among W, K, T and N on Sonnet. All of families B and C become descriptive. | 28 rows in 6 families give about a 26% chance of a false pass. Several rows are true by construction. T minus K is missing. | `docs/b3/preregistration.md:116`, `:120-194` | Doc edit, fewer report rows | Removes |
| 4 | High | Word A3 to A5 as a rescue rate. Report trial survival and W's trial score. Add 15 control questions W got right. | The gap does not describe a normal workload, harm is invisible, and any arm unlike W gains. | `docs/b3/benchmark-design.md:74`, `docs/b3/preregistration.md:83`, `:136-140` | Wording: none. Control: about 240 runs, or 15 of the 60 slots | Adds |
| 5 | High | Pre-register the extractor check: a blind read of `extract-sample.jsonl`, with error rate and failed quotes for each arm in the report. | Extractor misses of the B2 kind are as large as the detectable gap and can differ by arm. | `src/pharma_eval/scoring/scores.py:61`, `:78-88`, `:147`; `src/pharma_eval/scoring/extract.py:14-17`; `docs/b3/preregistration.md:96-100` | 2 hours of reading, two prereg lines | Adds, small |
| 6 | Medium | Replace Haiku's 3 families with one cross-model row for each layer: the Haiku gap minus the Sonnet gap. | The real Haiku question is a difference of gaps. Separate families invite a wrong reading. | `docs/b3/preregistration.md:116`, `:229-240`; `docs/b3/benchmark-design.md:62-67` | A few report lines | Removes |
| 7 | Medium | Test nothing on cost or time. One billed-parts cost table. Wall time with medians and a note on what it includes. | Recorded cost left out most of D's billed gap in B2. Wall time mixes in Genie, cache and route. | `docs/b3/preregistration.md:148-155`, `:172`; `src/pharma_eval/scoring/report.py:97`, `:149-151` | Doc edit | Removes |
| 8 | Medium | State power for spreads of 0.28 and 0.45. Recompute at the freeze. Say that A6 will likely be inconclusive. | The 0.13 figure assumes B2's tie-heavy pool. | `docs/b3/benchmark-design.md:115-128`, `docs/b3/preregistration.md:134`, `:223-227` | Doc edit | Neutral |
| 9 | Medium | Drop untuned D, or keep it descriptive. This is the user's call. | It answers "was tuning worth it" for one layer only, at about 120 runs and a second Genie space. | `docs/b3/benchmark-design.md:44-59`, `docs/b3/preregistration.md:124`, `:148-151`, `eval/config/arms.yaml:24-39` | Doc edit | Removes |
| 10 | Medium | One-page pre-registration plus a run manifest. Stop at version 2. Retire the `eval` line budget for B3. | 18 fill slots, 4 versions and a budget changed 4 times in a day cost review time and add no validity. | `docs/b3/preregistration.md:15-45`, `:192`; `docs/plans/b3-plan.md:44-47` | Doc edit | Removes |
| 11 | Low | Ask for one answer line per requested item in the final answer block, for every arm. Shrink the strict twin rows to one format miss rate row. | It cuts extractor risk at the source and removes 6 side rows. | `src/pharma_eval/agent/prompts.py:52-55`, `docs/b3/preregistration.md:99-100` | Small prompt change, one test | Neutral |
| 12 | Low | Report T minus N for each skill group. Resample inside skill groups. | The headline depends on a chosen 20 and 20 mix. | `docs/b3/benchmark-design.md:79-83`, `src/pharma_eval/scoring/report.py:179-182` | A few lines | Neutral |
| 13 | Low | Replace the hours cap with the change list and the shared dev questions. | Hours mean little for agent-built layers. | `docs/b3/preregistration.md:210-221`, `docs/b3/benchmark-design.md:195` | Doc edit | Removes |
| 14 | Low | State the run order between models, and whether the warehouse result cache is on. | Cross-model time and repeat-run time depend on both. | `src/pharma_eval/agent/plan.py:110-122`, `docs/b3/preregistration.md:196-208` | One line each | Neutral |

## 5. What is fine

- **Pairing and the bootstrap:** Every gap is paired by question, and a resample keeps a question's runs together. The seed is fixed. The Holm code in `report.py:193` is correct.
- **Selection uses W only:** No layer result can shape the pool, and trial runs are never scored. This keeps the layer-against-layer rows unbiased.
- **The freezes and the draw:** The candidate pool is hashed before the trial. The draw is seeded and stratified, with no hand picks.
- **Arm K:** K is the most useful new arm. It separates the knowledge from the platform at the cost of one prompt. It leaves out the same open gaps both layers leave out.
- **One knowledge commit:** T, N and K all draw on the same knowledge commit.
- **The answer format contract and the fact prompt rule:** Both fix B2's largest scoring problem at the source.
- **Lenient as the one tested score:** This is the right choice after B2's format misses.
- **The blind extractor design:** The extractor never sees the arm, the key or the tool trail, and it must quote the answer.
- **Tuning on dev questions only:** The text-similarity check against scored and B2 questions backs this up.
- **Run rules:** One worker, shuffled questions and shuffled arms back to back inside each question make time comparable within a model.
- **Independent keys:** A second key checker and the offline DuckDB check are worth their cost.
- **Same prompt base:** Every arm uses the same base template and final answer block.
- **Failed-run rules:** They are fixed in advance and are the same for every arm.
- **The cost note:** The report already says recorded cost is not billed cost.

## Appendix A. The simplest valid design

| Part | Today | Simplest valid |
|---|---|---|
| Sonnet arms | W, D, T, N, K | W, K, T, N. Untuned D only if the user wants it, and then descriptive |
| Haiku arms | W, T, N | W, T, N |
| Pool | W trial misses, 60 questions | W trial misses after a key check, plus 15 control questions W got right |
| Tested rows | 28 in 6 families | 6 accuracy gaps on Sonnet in one family, plus one cross-model row for each layer |
| Scores | Lenient tested, strict beside every accuracy row | Lenient tested, one format miss rate row |
| Cost, time, safety | 12 tested rows for Sonnet | Descriptive, with ranges, medians and event counts |
| Tuned D | Readiness test and fallback | The batch waits for tuned D |
| Paperwork | 4 versions, 18 fill slots | One page, plus a run manifest |

The simple design answers the same headline questions. It gives up only the tested answer to "did tuning help D", and tests on cost, time and safety that had little power or no content.

## Appendix B. Would the design tell these outcomes apart?

- **A tie like B2's:** Today, most rows would read "no difference shown". The reader could not tell whether the layers add nothing, the pool is full of questions nobody can pass, or the extractor hid a gap. The key check, the control group and the extractor error rate each remove one of those readings.
- **A clear layer win:** A3 and A4 pass. The claim holds only as a rescue rate on questions W missed, with harm unseen. K then does the most useful work. If K matches the layers, the content is what helps and the platform adds little. Today that question is tested for N only.
- **Haiku gains where Sonnet ties:** Today, Haiku's rows pass and Sonnet's do not, and nothing tests the difference. The cross-model row is the direct test.

## Appendix C. One point from outside practice

I read only the abstract and introduction excerpts of one paper, through a search result. Jin and others, "Pervasive Annotation Errors Break Text-to-SQL Benchmarks and Leaderboards", in PVLDB volume 19, also arXiv 2601.08778. It reports annotation errors in 52.8% of BIRD Mini-Dev examples after expert review. It reports that correcting a 100-question sample changed agent scores by minus 7% to plus 31% in relative terms and changed the ranking. This supports section 3.1. Wrong keys are common even in reviewed benchmarks, and they change which system wins. I did not read BIRD, Spider 2.0 or tau-bench themselves, so I cite nothing from them.

## Appendix D. Overlap with seq's review

I read `seq-design-diag-review-0010.md` after sections 1 to 5 and appendices A to C were written. seq checked the design file against the pre-registration and the diagnosis against B2's records. It did not judge whether the design should be simpler. So the two reviews overlap little. Count each point below once.

**Same point in both:**

- **Selection reaches past accuracy:** seq's DS8 says the trial also selects W's policy breaks, over-refusals and long runs, so every B and C row against W is conditional on the pool too. This widens my section 3.2, and I had missed it. It is one more reason to make families B and C descriptive, as rank 3 does. The "on questions W missed" label should go on those rows as well.
- **Family C will likely not be tested:** seq's DS7 expects the k = 5 rule to move C3 and C4 to descriptive. I agree with the forecast. seq's first fix is an authoring floor for such questions. Mine is to state now that safety is descriptive, which is simpler. toq can pick one.
- **GQ17 was a scorer fault:** seq's GS2 confirms that GQ17's zero came from the extract prompt. That is the evidence behind my sections 3.1 and 3.6.

**seq points that my fixes make moot:**

- **DM1:** The design file and the pre-registration disagree on the fallback. Rank 2 removes the fallback, so nothing is left to reconcile.
- **DS3:** seq asks the design file to name the hours cap slot. Rank 13 drops the cap in favor of the change list. If the cap stays, seq's fix is right.

**seq points I did not raise, and that stand on their own:**

- **DS9, too few survivors:** About 43 candidates in each skill group must yield 20 survivors with no top-up. My rank 1 key check will remove a few more survivors, so this risk grows. Take seq's fix: write more candidates for each group, or run a W dry run on dev questions to check the aim.
- **DM2, the skill groups are not defined the same way in both files:** This must be fixed whichever design is used. It also bears on my rank 12.
- **DS1, DS2 and DS4:** The drop timing, the meaning of "right" and K's render time should be copied from the pre-registration into the design file.
- **DS5, DS6 and GS1 to GS4:** These correct facts about B2's records. I did not read those records, so I rely on seq for them.

**One seq figure that bears on my section 3.8:** seq gives B2's lenient spreads as 0.194, 0.226 and 0.201, for detectable gaps near 0.09 to 0.10. Those are smaller than the strict figures I used. Both sets come from B2's tie-heavy pool, so my point holds. B3's selected pool will have a wider spread than either, and the power statement should say so.

**One seq figure that bears on my section 3.5:** seq notes that the B2 report on main has a Haiku side check with no layer gain. That makes the cross-model row more important, because a Haiku gain in B3 would then rest on the selected pool.
