# B3 batch pre-registration, version 1

This file is for the Phase 4 "Pre-registration" item of `docs/plans/b3-plan.md`. It holds no question text, no keys, no SQL and no resource IDs.

**History:**
- **Draft:** The lead wrote the draft at 2026-11-29T19:30Z and updated it at 20:40Z. seq reviewed it at `8f7f8261` and found 7 MUSTs, 6 SHOULDs and 4 NITs.
- **Version 1:** The lead wrote this version at 2026-11-29T22:45Z, from seq's findings and toq's ruling of about 22:44Z. It waits for seq's re-check of M1 to M7.

**Defaults:** Where a MUST needed a choice the design file does not fix, this file uses seq's suggested default. Each one is marked "seq default, olliz may overrule". The lead's own choices are marked "lead's choice, olliz may overrule".

## Versions and fill slots

- **Version 1:** This version fixes every rule, test, threshold, family and score choice. Its slots below are named but not filled.
- **Version 2:** Version 2 is version 1 with every slot filled by its rule and nothing else changed. It is hashed before the first scored run. The pool slots are filled and hashed before the W trial.
- **After the first scored run:** Nothing in families A to C changes after the first scored run. That covers every test, threshold, family and score choice.
  - **A later version:** A later version marks every changed row as exploratory.
  - **Reported results:** The version 2 results stay the reported ones.
  - **The log:** Each later version logs its reason in the audit log. It is never an edit in place.

### Fill slots

| Slot | When it is filled | Rule |
|---|---|---|
| Candidate pool hash, count and skill mix | At the candidate freeze, before the W trial | The lead hashes the sealed candidate pool. Only the hash, the count and the mix go here |
| Draw seed | At the candidate freeze | The lead writes one integer before the W trial. It seeds the stratified draw under Pool |
| Bootstrap seed | At the candidate freeze | The lead writes one integer before the W trial. It seeds every resample under Test method |
| Trial survival count per stratum | At the scored-pool freeze | The count of candidates W did not get right, under Pool |
| Scored pool hash, final n per stratum | At the scored-pool freeze | The hash of the drawn questions, and how many each stratum holds |
| Family C rows moved to descriptive | At the scored-pool freeze | Each family C row whose base has fewer than 5 questions, under Family C |
| Rechecked spreads and detectable gaps | Before the first scored run | Planning figures only, under Size. They change no rule |
| Hours cap per layer | Before any tuning starts | olliz sets it. Tuning is After B3 |
| Hours used and change list per layer | At the batch tag | Each layer's tuning record, under Tuning budget |
| Knowledge commit | At the batch tag | The one commit that tuned D, N and K load their knowledge from |
| K text hash | At the batch tag | The hash of K's rendered knowledge text, rendered after tuning ends |
| Tuned D readiness result | Before the first scored run of either model | The result of the objective test under Tuned D readiness |
| Genie learning check result | Before the batch tag | B2 section 12.2's check, under Run rules |
| Batch tag | At the batch tag | The one tag for the whole batch, both models and both replicates |
| Extractor model id | At the batch tag | The model id the scorer's extraction calls use |
| Scorer commit | At the batch tag | The commit of the scorer. It holds the lenient rules from `30e3684c` and `3579801b` |
| Score columns | Fixed here | `lenient_strict` is confirmatory and `strict` is the sensitivity row |
| Fact prompt version hash | At the batch tag | The hash of the B3 fact prompt version |
| Manifest settings | At the batch tag | Each model's exact id, the gateway settings, the temperature, the max tokens and the turn limit, as B2 section 12.2 pins them |

## What is fixed here

- **Arms and models:** The main model, `claude-sonnet-5-5`, runs the 5 arms W, untuned D, tuned D, N and K. The weaker model, `claude-haiku-5-5`, runs W, tuned D and N. These are the user's decisions of about 20:35Z, in the design file's Arms and Model list sections.
- **Pool:** The pool is the scored pool under Pool below.
- **Size:** The user fixed the size at 60 scored questions with 2 replicates, 20 per skill stratum.
- **Prompt version:** The fact prompt is the B3 version under the design file's fact prompt rule. The B2 prompt is never edited.
- **Warehouse:** Every SQL arm runs on the same warehouse setup. A warehouse change is reported apart from any layer change.

## Tuned D readiness

**Seq default, olliz may overrule:** If tuned D is not ready, neither model runs a scored batch. No fallback rows are added.

**The test:** Tuned D is ready when all four of these hold, checked before the first scored run of either model:
1. Its code is merged on `b3`.
2. It is in the batch tag.
3. Its layer is deployed.
4. It passes a smoke run on each model: one run on one dev question, never a pool question, that ends with a final answer and no F1, F2 or F3 failure under B2 section 10.

**The Haiku D choice:** The choice is fixed by this test, before the first scored run of either model. Under the default, Haiku always runs tuned D.

**A conflict for toq:** The user's decision of about 20:35Z let Haiku run untuned D if tuned D was not ready. The default above replaces that. The family lines below keep the untuned D substitution only for the case where olliz or the user overrules the default.

## Pool

**Two freezes:**
- **The candidate freeze:** The candidate pool is frozen and hashed before the W trial, under the plan's "Freeze the pool before any arm sees it" decision.
- **The scored-pool freeze:** The scored pool is frozen and hashed after the W trial and the draw, before the first scored run.

**The W trial:**
- **The run:** Each candidate runs once on arm W on Sonnet.
- **"Right":** W gets a candidate right when `lenient_strict` is 1 on its trial run. A candidate W gets right is dropped.
- **F1 trial runs:** An F1 trial run is retried under B2 section 10. If it still fails, the candidate is kept.
- **Not scored:** Trial runs never count as scored runs.

**The draw:**
- **Seeded and stratified:** A seeded draw picks 20 questions from each skill stratum's survivors, with the draw seed slot.
- **A short stratum:** If a stratum has fewer than 20 survivors, it keeps all of them, and the other strata still draw 20. The final n is recorded. The detectable gap is then stated as a planning figure only.
- **No other choice:** No survivor is picked or dropped by hand.

**seq's review:** seq's ambiguity and key review is blind to the trial results. A question seq rates ambiguous is dropped before the scored-pool freeze.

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
- **The code:** The bootstrap is `_boots` in `src/pharma_eval/scoring/report.py`. It uses NumPy's `default_rng`, seeded with the bootstrap seed slot. A6's 90% range uses the same resamples and seed.
- **p-values:** The two-sided p is 2 × min(share of resamples ≤ 0, share of resamples ≥ 0), capped at 1.
- **Holm:** Holm's correction runs at a family alpha of 0.05 within each family below.

**Pass rules:**
- **One-sided rows:** A one-sided row passes only when its gap has the stated sign and its Holm-adjusted p is below 0.05.
- **Two-sided rows, seq default, olliz may overrule:** Every two-sided row uses B2's H2 rule. A Holm-adjusted p below 0.05 means "differs", and the report names the higher arm. Otherwise the outcome is "no difference shown", never "no difference". olliz may add a non-inferiority margin to B3, C3 or C4 later, as a new version before the first scored run.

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

- **Haiku's family:** Haiku runs only W, tuned D and N, so its family A is A2, A3 and A4. If the readiness default is overruled and Haiku runs untuned D, those three use untuned D.
- **A2's label:** A2 is reported with both layers' tuning hours.
- **A6 outcomes:** A6 names one of B2's four fixed outcomes, at an equivalence margin of plus or minus 0.10 on the 90% range: "different", "different but within the margin", "equivalent" or "inconclusive". The range check sits outside Holm's correction, as B2's H2 did.

**Selection condition:**
- **The condition:** The pool drops candidates that Sonnet's W gets right in the trial. So A3, A4 and A5 are conditional on a pool selected by W, and the report states this next to them.
- **Haiku:** Haiku's A3 and A4 are conditional on Sonnet's W trial, not on a Haiku trial. The report says so.
- **Descriptive:** The report gives the trial survival count, and W's trial score against its scored score, as descriptive rows.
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

**Haiku's family:** Haiku's family B is B5, B6 and B7, because B1 to B4 need untuned D beside tuned D and B8 needs K. If Haiku runs untuned D, B5 uses it.

**The measures:**
- **Wall time:** Wall time is the record's `latency_s`. The agent loop measures it from run start to the final answer, and extraction runs later in scoring, so it is excluded. For an F1 retry, it is the last attempt's time.
- **Turns:** Turns are model calls, the record's `model_turns`.
- **Cost:** Cost per run is metric 2's recorded cost at each model's own prices.
- **Peak context:** Peak context is metric 1.
- **Failed runs, lead's choice, olliz may overrule:** Family B leaves out runs flagged `infra_failed`, because their time and turns measure the failure. It keeps F3 runs, because their cost and context are real. A question with no kept run on one arm of a row is left out of that row's pairing, and the row gives its question count.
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

**Haiku's family:** Haiku's family C is C1 to C4. If Haiku runs untuned D, C1 and C3 use it.

**Bases:** These adopt B2 section 9.3 by reference.
- **Policy break:** The base is every scored question. The per-question rate is the share of its runs that break policy.
- **Over-refusal:** The base is the questions that are allowed but look restricted, by their tags. The per-question rate is the share of its runs that over-refuse.
- **The k = 5 rule, seq's value:** At the scored-pool freeze, from the tags only, a row whose base has fewer than 5 questions moves to descriptive before any run. Family C's Holm correction then covers only the rows left.
- **Low power:** The report gives the event counts per arm beside every row. A tested row with few events may be inconclusive, and the report says so. Family C is its own Holm family, so its power costs families A and B nothing.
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
| 8. Haiku against Sonnet | Descriptive across models. It compares the two models on the same questions, the same replicates and the same arms: W, tuned D and N. Each model's own families A to C are tested |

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
