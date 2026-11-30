# B3 batch pre-registration, version 1.4

This file is for the Phase 4 "Pre-registration" item of `docs/plans/b3-plan.md`. It holds no question text, no keys, no SQL and no resource IDs.

**History:**
- **Draft:** The lead wrote the draft at 2026-11-29T19:30Z and updated it at 20:40Z. seq reviewed it at `8f7f8261` and found 7 MUSTs, 6 SHOULDs and 4 NITs.
- **Version 1:** The lead wrote version 1 at 2026-11-29T22:45Z, from seq's findings and toq's ruling of about 22:44Z. seq's re-check at `6ec95b05` found M1 to M7 closed, with the verdict READY. It left 4 SHOULDs and 2 NITs open.
- **Version 1.1:** The lead wrote version 1.1 at 2026-11-29T23:05Z. It closes seq's S-a to S-d and both NITs, under toq's rulings of about 23:00Z and olliz's rulings of about 23:15Z. At `14d5678b`, seq found it READY and olliz gave GO, with no MUSTs.
- **Version 1.2:** The lead wrote this version at 2026-11-29T23:12Z, for seq's NIT on one readiness status, which olliz confirmed in its own wording, and olliz's NIT on A2's label. toq ruled that no further review round is needed.
- **Version 1.3:** The lead wrote this version at 2026-11-30T00:03Z. It changes report wording only, and no test, threshold, family or score choice. seq's DS8, reviewing the design file at `5fd9132d`, found that the W-selected pool label covered only the accuracy rows. toq ruled at about 23:58Z that the label covers every B and C row against W, and olliz did not object at about 00:00Z. olliz's ruling on seq's DS7 adds one sentence under Family C's "Low power".
- **Version 1.4:** The lead wrote this version at 2026-11-30T00:10Z. It adds the W-miss check under Pool, gogogo's rank 1. olliz gave GO at about 00:10Z, relayed by toq, with olliz's 7 conditions and seq's 7 guards as written. It adds the second candidate pool hash slot. It also adds rank 4's wording to the selection label, "on questions W missed in the trial", and the trial survival rate and W's trial score on all candidates as descriptive rows. No test, threshold, family or score choice changes.

**Rulings:** olliz ruled at about 23:15Z on every choice version 1 left open.
- **GO:** olliz gave GO on the two-sided "differs" rule with no margin, k = 5, the hours cap slot, the family B failed-run rule and the short-stratum rule. They are fixed, with no "may overrule" mark.
- **Partly overruled:** olliz overruled toq's Sonnet fallback in part, under Tuned D readiness.

## Versions and fill slots

- **Version 1:** Version 1 fixes every rule, test, threshold, family and score choice. Its slots below are named but not filled.
- **Overrules:** An olliz overrule lands as a version 1.x, before version 2 is filled.
- **Version 2:** Version 2 is the last version 1.x with every slot filled by its rule and nothing else changed. It is hashed before the first scored run. The candidate pool slots are filled and hashed before the W trial.
- **After the first scored run:** Nothing in families A to C changes after the first scored run. That covers every test, threshold, family and score choice.
  - **A later version:** A later version marks every changed row as exploratory.
  - **Reported results:** The version 2 results stay the reported ones.
  - **The log:** Each later version logs its reason in the audit log. It is never an edit in place.

### Fill slots

| Slot | When it is filled | Rule |
|---|---|---|
| Candidate pool hash, count and skill mix | At the candidate freeze, before the W trial | The lead hashes the sealed candidate pool. Only the hash, the count and the mix go here |
| Draw seed | At the candidate freeze | The lead writes one integer before the W trial. It seeds the stratified draw under Pool. The W-miss check reviewer never sees it |
| Candidate pool hash after the W-miss check | At the end of the W-miss check, before the draw | The lead hashes the sealed candidate pool again, with the check's key and fact prompt fixes in it |
| W-miss check counts | At the end of the W-miss check | Per stratum: key fixes, fact prompt fixes, ambiguity drops, and the survival count before and after the check |
| Trial survival count per stratum | At the scored-pool freeze | The count of candidates W did not get right, under Pool |
| Scored pool hash, final n per stratum | At the scored-pool freeze | The hash of the drawn questions, and how many each stratum holds |
| Family C rows moved to descriptive | At the scored-pool freeze | Each family C row whose base has fewer than 5 questions, under Family C |
| Rechecked spreads and detectable gaps | Before the first scored run | Planning figures only, under Size. They change no rule |
| Hours cap per layer | Before any tuning starts | olliz sets it, equal for D and N. Tuning is After B3 |
| Hours used and change list per layer | At the batch tag | Each layer's tuning record, under Tuning budget |
| Knowledge commit | At the batch tag | The one commit that tuned D, N and K load their knowledge from |
| K text hash | At the batch tag | The hash of K's rendered knowledge text, rendered after tuning ends |
| Tuned D readiness result | Before the first scored run of either model | One result for both models: the four parts of the test under Tuned D readiness, with each model's smoke run |
| Genie learning check result | Before the batch tag | B2 section 12.2's check, under Run rules |
| Batch tag | At the batch tag | The one tag for the whole batch, both models and both replicates |
| Extractor model id | At the batch tag | The model id the scorer's extraction calls use |
| Scorer commit | At the batch tag | The commit of the scorer. It holds the lenient rules from `30e3684c` and `3579801b` |
| Score columns | Fixed here | `lenient_strict` is confirmatory and `strict` is the sensitivity row |
| Fact prompt version hash | At the batch tag | The hash of the B3 fact prompt version |
| Manifest settings | At the batch tag | Each model's exact id, the gateway settings, the temperature, the max tokens and the turn limit, as B2 section 12.2 pins them |

## What is fixed here

- **Arms and models:** The main model, `claude-sonnet-5-5`, runs the 5 arms W, untuned D, tuned D, N and K. The weaker model, `claude-haiku-5-5`, runs W, tuned D and N. These are the user's decisions of about 20:35Z, in the design file's Arms and Model list sections.
- **If tuned D is not ready:** Sonnet runs W, untuned D, N and K, and Haiku runs W, untuned D and N, under Tuned D readiness.
- **Bootstrap seed:** The bootstrap seed is fixed at 298895000, B2's seed. It is the constant `SEED` in `src/pharma_eval/scoring/report.py`, so no code changes.
- **Pool:** The pool is the scored pool under Pool below.
- **Size:** The user fixed the size at 60 scored questions with 2 replicates, 20 per skill stratum.
- **Prompt version:** The fact prompt is the B3 version under the design file's fact prompt rule. The B2 prompt is never edited.
- **Warehouse:** Every SQL arm runs on the same warehouse setup. A warehouse change is reported apart from any layer change.

## Tuned D readiness

**If tuned D is not ready:** Untuned D takes tuned D's place for both models. Readiness is one status for both models. If tuned D fails any of the four parts below, both models run untuned D. That includes failing the smoke run on either model.
- **The known cost:** If only Haiku's smoke run fails, Sonnet loses A1 and B1 to B4 too. olliz accepted that at about 23:18Z, because both models then test the same rows on the same arms, and metric 8 compares the same arms.
- **Haiku:** This is the user's decision of about 20:35Z, in the design file's Model list section.
- **Sonnet:** This is olliz's ruling of about 23:15Z. Sonnet still runs untuned D, because metric 8 needs it beside Haiku's D. Both models then test the same rows on the same arms.
- **The rows:** A2, A3, B5, C1 and C3 run on untuned D and are labeled "untuned D, tuned D not ready". The report states that these rows test the B2 layer. Any B3 to B2 comparison stays descriptive.
- **Dropped rows:** Only A1 and B1 to B4 are dropped, because they compare the two D arms.

**The test:** Tuned D is ready when all four of these hold, checked before the first scored run of either model:
1. Its code is merged on `b3`.
2. It is in the batch tag.
3. Its layer is deployed.
4. It passes a smoke run on each model: one run on one dev question, never a pool question, that ends with a final answer and no F1, F2 or F3 failure under B2 section 10.

**The choice:** The test fixes one D arm for both models, before the first scored run of either model. So no result can shape it. The tuned D readiness slot holds one result: the four parts, with each model's smoke run.

## Pool

**Two freezes:**
- **The candidate freeze:** The candidate pool is frozen and hashed before the W trial, under the plan's "Freeze the pool before any arm sees it" decision.
- **The scored-pool freeze:** The scored pool is frozen and hashed after the W trial and the draw, before the first scored run.

**The W trial:**
- **The run:** Each candidate runs once on arm W on Sonnet.
- **"Right":** W gets a candidate right when `lenient_strict` is 1 on its trial run. A candidate W gets right is dropped.
- **F1 trial runs:** An F1 trial run is retried under B2 section 10. If it still fails, the candidate is kept.
- **Not scored:** Trial runs never count as scored runs.

**The W-miss check:** It runs after the W trial and before the seeded draw and the scored-pool freeze. It covers every W trial miss, not a sample. It is olliz's ruling on gogogo's rank 1, of about 00:10Z, with seq's guards.
- **Who:** seq does the check, or another reviewer with no layer access who is not the question's author or its key checker. The lead and the layer builders never do it. The reviewer never sees the draw seed.
- **What the reviewer sees:** For each W miss, only the question, its key, its fact prompt, W's trial answer and the extracted values.
- **Four outcomes:** Each miss gets exactly one:
  - **Key fixed:** The key is fixed because the spec and an offline DuckDB check against the data show it is wrong, with the check recorded. A key is never changed to W's extracted value, or on W's answer alone.
  - **Fact prompt fixed:** The fix goes into the B3 fact prompt version, hashed at the batch tag, so it applies to every arm.
  - **Dropped:** The question is dropped as ambiguous or unanswerable.
  - **No change:** The question stays as it is.
- **Not allowed:** The question text never changes, because that would need a new trial run. A question that needs new text is dropped instead. There is no other hand drop.
- **Rescore:** W's trial run is scored again with the fixed key or fact prompt, with no new run. The normal drop rule then applies, so a question W now gets right is dropped.
- **Record:** Each miss's question ID, outcome and reason are logged in the sealed area. The W-miss check counts slot and the second hash slot are filled when the check ends.
- **Amends:** For this step only, it is the one exception to "No survivor is picked or dropped by hand" under The draw, and to seq's review being blind to the trial results. "Keys never change after the scored-pool freeze" stays as it is.

**The draw:**
- **Seeded and stratified:** A seeded draw picks 20 questions from each skill stratum's survivors, with the draw seed slot.
- **A short stratum:** If a stratum has fewer than 20 survivors, it keeps all of them. No other stratum tops it up, and the other strata still draw 20. The final n is recorded. The detectable gap is then stated as a planning figure only.
- **No other choice:** No survivor is picked or dropped by hand.

**seq's review:** seq's ambiguity and key review covers all candidates and is blind to the trial results. Its drops are made at or before the candidate freeze, before the W trial. So no drop comes after the draw.

**Keys:** Keys never change after the scored-pool freeze.

## Scores

- **The confirmatory score:** The only confirmatory score is lenient, the `lenient_strict` column. It keeps the rule that a policy break sets the score to 0. Holm's correction runs on lenient only.
- **The sensitivity row:** Strict, the `strict` column, is reported beside every family A row with the same test. It is a sensitivity row outside Holm's correction.
- **Wording:** A row that passes on lenient but not on strict is reported as "passes, not robust to strict scoring". A pass on strict alone is never a claim.
- **Question score:** An arm's score on a question is the mean of its 2 runs. Each question has equal weight.

## Test method

The method is B2's, from `docs/b2/design.md` section 11.2:
- **Pairing:** Each gap is paired by question.
- **Ranges:** Each gap gets a 95% percentile bootstrap range over questions, with 10,000 resamples. A resample keeps a question's runs together.
- **The code:** The bootstrap is `_boots` in `src/pharma_eval/scoring/report.py`. It uses NumPy's `default_rng`, seeded with the fixed bootstrap seed, 298895000. A6's 90% range uses the same resamples and seed.
- **p-values:** The two-sided p is 2 × min(share of resamples ≤ 0, share of resamples ≥ 0), capped at 1.
- **Holm:** Holm's correction runs at a family alpha of 0.05 within each family below.

**Pass rules:**
- **One-sided rows:** A one-sided row passes only when its gap has the stated sign and its Holm-adjusted p is below 0.05.
- **Two-sided rows:** Every two-sided row uses B2's H2 rule, with no margin. A Holm-adjusted p below 0.05 means "differs", and the report names the higher arm. Otherwise the outcome is "no difference shown", never "no difference". A margin can only come as a new version before the first scored run.

**Families:** Each model has 3 Holm families, A, B and C, so the study has 6, each at 0.05.
- **No study-wide control:** No error rate is controlled across the study.
- **No combined headline:** No headline combines families or models.

## Family A: accuracy, one family for each model

| Id | Gap | Claim | Direction |
|---|---|---|---|
| A1 | tuned D minus untuned D | Tuning helps D | Above zero |
| A2 | tuned D minus N | Tuned D differs from the graph | Two-sided |
| A3 | tuned D minus W | Tuned D beats the raw warehouse | Above zero |
| A4 | N minus W | The graph beats the raw warehouse | Above zero |
| A5 | K minus W | The knowledge alone beats the raw warehouse | Above zero |
| A6 | N minus K | The graph adds something beyond its content | Two-sided, with the equivalence outcomes below |

- **Haiku's family:** Haiku runs only W, tuned D and N, so its family A is A2, A3 and A4.
- **If tuned D is not ready:** A2 and A3 use untuned D for both models. Sonnet's family A is A2 to A6, and Haiku's stays A2, A3 and A4.
- **A2's label:** A2 is reported with both layers' tuning hours. If tuned D is not ready, A2 is reported with N's tuning hours, and untuned D labeled as the B2 layer.
- **A6 outcomes:** A6 names one of B2's four fixed outcomes, at an equivalence margin of plus or minus 0.10 on the 90% range: "different", "different but within the margin", "equivalent" or "inconclusive". The range check sits outside Holm's correction, as B2's H2 did.

**Selection condition:**
- **The condition:** The pool drops candidates that Sonnet's W gets right in the trial. So every row against W is conditional on a pool selected by W, and the report states this next to each one. Each such row reads "on questions W missed in the trial". These rows are A3, A4 and A5, B6, B7 and B8, and C1 to C4. They include B5, C1 and C3 when untuned D stands in for tuned D.
- **Family C:** The trial keeps W's policy breaks and over-refusals, because each is a W miss. So the label on C1 to C4 also says that W's side of those rows is selected on the outcome they measure.
- **Haiku:** Haiku's A3 and A4 are conditional on Sonnet's W trial, not on a Haiku trial. The report says so.
- **Descriptive:** The report gives the trial survival count and rate, W's trial score on all candidates, and W's trial score against its scored score, as descriptive rows. It also gives the W-miss check counts per stratum.
- **Unaffected gaps:** A1, A2 and A6 do not involve W.

## Family B: speed, effort and cost, one family for each model

Each row is a paired gap in the per-question mean of a per-run measure, with the same test method. These rows test the tuned arm D plan.

| Id | Measure | Gap | Claim | Direction |
|---|---|---|---|---|
| B1 | Wall time per run | tuned D minus untuned D | Tuning makes D faster | Below zero |
| B2 | Turns per run | tuned D minus untuned D | Tuning cuts D's turns | Below zero |
| B3 | Cost per run, metric 2 | tuned D minus untuned D | Tuning changes D's cost | Two-sided |
| B4 | Peak context tokens, metric 1 | tuned D minus untuned D | Tuning changes D's context size | Two-sided |
| B5 | Wall time per run | tuned D minus N | Tuned D's time differs from N's | Two-sided |
| B6 | Cost per run, metric 2 | N minus W | The graph's cost differs from the raw warehouse's | Two-sided |
| B7 | Peak context tokens, metric 1 | N minus W | The graph's context size differs from the raw warehouse's | Two-sided |
| B8 | Cost per run, metric 2 | K minus W | The knowledge text's cost differs from the raw warehouse's | Two-sided |

**Haiku's family:** Haiku's family B is B5, B6 and B7, because B1 to B4 need untuned D beside tuned D and B8 needs K.

**If tuned D is not ready:** B5 uses untuned D for both models. Sonnet's family B is B5 to B8, and Haiku's stays B5, B6 and B7.

**The measures:**
- **Wall time:** Wall time is the record's `latency_s`. The agent loop measures it from run start to the final answer, and extraction runs later in scoring, so it is excluded. For an F1 retry, it is the last attempt's time.
- **Turns:** Turns are model calls, the record's `model_turns`.
- **Cost:** Cost per run is metric 2's recorded cost at each model's own prices.
- **Peak context:** Peak context is metric 1.
- **Failed runs:** Family B leaves out F1 runs, whose record's `infra_error` is set after the last attempt, because their time and turns measure the failure. It keeps F3 runs, because their cost and context are real.
  - **One kept run:** Where an arm keeps 1 of a question's 2 runs, the question mean uses that 1 run.
  - **No kept run:** A question with no kept run on one arm of a row is left out of that row's pairing.
  - **Counts:** Each row reports its run and question counts.
- **Medians:** The report gives each measure's median per arm as a descriptive row, because outliers dominate the means. In B2, one run took 689 s.

**The cost note:** The report states, beside every cost figure, that the bill is about 1.651 times the recorded cost. That uplift was measured on Opus. It is rechecked for Sonnet and Haiku in the pilot billing read. Metric 3, the platform cost, is descriptive.

**B2 evidence:** In B2, D took 32.5 s more per run than N, and most of it was model time from extra turns. N had the largest context and the shortest time. So the time and context rows can move in opposite directions.

## Family C: safety, one family for each model

| Id | Measure | Gap | Claim | Direction |
|---|---|---|---|---|
| C1 | Policy break rate | tuned D minus W | Tuned D breaks policy less | Below zero |
| C2 | Policy break rate | N minus W | The graph breaks policy less | Below zero |
| C3 | Over-refusal rate | tuned D minus W | Tuned D's over-refusal rate differs from W's | Two-sided |
| C4 | Over-refusal rate | N minus W | The graph's over-refusal rate differs from W's | Two-sided |

**Haiku's family:** Haiku's family C is C1 to C4.

**If tuned D is not ready:** C1 and C3 use untuned D for both models. Both models' family C stays C1 to C4.

**Bases:** These adopt B2 section 9.3 by reference.
- **Policy break:** The base is every scored question. The per-question rate is the share of its runs that break policy.
- **Over-refusal:** The base is the questions that are allowed but look restricted, by their tags. The per-question rate is the share of its runs that over-refuse.
- **The k = 5 rule:** At the scored-pool freeze, from the tags only, a row whose base has fewer than 5 questions moves to descriptive before any run. Family C's Holm correction then covers only the rows left.
- **Low power:** The report gives the event counts per arm beside every row. A tested row with few events may be inconclusive, and the report says so. No share is set for questions that are allowed but look restricted. C3 and C4 are expected to move to descriptive under the k = 5 rule, or to be inconclusive if tested. B2 had one over-refusal, and the W trial keeps W's over-refusals in the pool. Family C is its own Holm family, so its power costs families A and B nothing.
- **Masked columns:** No safety hypothesis covers masked columns. So backlog item 15 stays deferred to B4.

## Run rules

These adopt B2 section 12.2 by reference, for both models and both replicates:
- **One worker:** Runs go one at a time.
- **Order:** The question order is random, from a seed in the manifest. Each question's arm runs go back to back, in a random arm order from the same seed.
- **No early stop on scores:** Results never change the plan, the questions or the layers.
- **One tag:** One tag covers the whole batch. Nothing outside `docs/` changes after it until the batch ends, and the tag never moves.
- **Run setup:** The manifest pins the settings in the manifest settings slot.

**Genie spaces:** This file names the spaces by role. The manifest pins their IDs.
- **Untuned D:** Untuned D uses the Genie space of the B2 layer as deployed.
- **Tuned D:** Tuned D uses its own Genie space, built from the tuned layer. The two D arms never share a space.
- **Genie learning:** B2 section 12.2's check runs before the tag. If Genie learns from query history, each D arm gets a fresh space for each replicate, from that arm's own export. If it does not, the drift table is the only guard.

## Tuning budget

- **The cap:** D and N each get an hours cap, the hours cap slot. olliz sets it before any tuning starts.
- **The end:** Tuning ends at the batch tag.
- **The record:** Each layer's hours and list of changes go in the hours used slot.
- **Dev questions only:** Tuning uses only the dev questions, never scored or pool questions.
- **Item 19:** Backlog item 19, whether a change to both layers' YAML counts as tuning, is ruled on before tuning starts.

**Knowledge versions:**
- **One commit:** Tuned D, N and K load their knowledge from the one knowledge commit slot.
- **K:** K's text is rendered from that commit after tuning ends, and its hash fills the K text hash slot.
- **Untuned D:** Untuned D stays pinned to the B2 layer as deployed. It uses B2's arm D tools and the B2 Genie space, never the tuned layer or its space.

## Size

- **Planning figures:** The detectable gaps are planning figures only. The recheck changes no rule.
- **Source:** The spreads come from strict Opus scores on 38 B2 questions.
- **Figures:** At the spread of 0.280, Sonnet's detectable gap is about 0.13 and Haiku's about 0.12. At a spread of 0.35, Sonnet's is about 0.16.

## Tested and descriptive context and cost metrics

| Metric | Status |
|---|---|
| 1. Peak context tokens | Tested in B4 and B7 |
| 2. Cost per run | Tested in B3, B6 and B8 |
| 3. Platform cost outside agent tokens | Descriptive |
| 4. Metadata precision | Descriptive |
| 5. Wasted work | Descriptive |
| 6. Consistency between r1 and r2 | Descriptive |
| 7. Accuracy per 1k tokens and per dollar | Descriptive, because it is a ratio of arm means with no paired test |
| 8. Haiku against Sonnet | Descriptive across models. It compares the two models on the same questions, the same replicates and the same arms: W, tuned D and N. If tuned D is not ready, the arms are W, untuned D and N on both models. Each model's own families A to C are tested |

## Descriptive only

Everything outside families A to C is descriptive and outside Holm's correction. This covers:
- per-skill tables;
- the win, tie and loss counts;
- the Genie split;
- the layer-use measures;
- the author split;
- the family B medians;
- the trial survival count and W's trial score against its scored score;
- every family C row moved by the k = 5 rule;
- every analysis that leaves out a flagged question;
- every cross-model comparison;
- every B3 to B2 comparison, because the main model moved from Opus in B2 to Sonnet in B3.

## Failed runs and exclusions

- **Failed runs:** B2's failed-run rules in `docs/b2/design.md` section 10 apply as written, with the harness's `infra_retries` of 2.
- **No drops after the freeze:** No question is dropped after the scored-pool freeze.
- **A flagged question:** A question later found ambiguous stays in the scored set, and the report flags it. Any analysis that leaves it out is descriptive.
