# B3 batch pre-registration, draft

This draft is for the Phase 4 "Pre-registration" item of `docs/plans/b3-plan.md`. The lead wrote it at 2026-11-29T19:30Z. It holds no question text, no keys and no SQL.

**Draft status:**
- **Not fixed yet:** It is fixed only after seq reviews it, the design file `docs/b3/benchmark-design.md` and the diagnosis `docs/b3/b2-diagnosis.md`.
- **Hash:** Once fixed, the file is hashed, and no scored run starts before that.
- **Changes after the fix:** A later change is a new version, with its reason logged in the audit log. It is never an edit in place.

## What is fixed here

- **Arms and models:** These are the 7 arms and 2 models in the design file's Arms and Model list sections.
- **Pool:** The pool is the frozen pool. Its hash, question count and skill mix go here when it freezes.
- **Size:** The size is 100 scored questions with 2 replicates, from the design file's Power and size section. If the user's cap applies, the fixed-budget fallback sets the size, and this file records the count and its detectable gap before the run.
- **Prompt version:** The fact prompt is the B3 version under the design file's fact prompt rule. The B2 prompt is never edited.
- **Knowledge text:** Arm K's rendered knowledge text is named by its hash.
- **Warehouse:** Every SQL arm runs on the same warehouse setup. A warehouse change is reported apart from any layer change.
- **Tuning budget:** D and N get the same tuning budget. Before the scored run, this file records each layer's hours and list of changes.

## Scores

**Both scores:** Every hypothesis below is tested on both the strict and the lenient score, by toq's ruling of 2026-11-29T16:01Z.
- **The lenient score:** It is strict OR lenient, under the rules of backlog item 26. So it never turns a pass into a fail.
- **The primary score:** The draft makes the lenient score primary for the verdict. The report gives the strict result next to it with the same test.
- **Disagreement:** When the two scores give different verdicts, the report says so. This choice is open for seq.

**Question score:** An arm's score on a question is the mean of its 2 runs. Each question has equal weight.

## Test method

The method is B2's, from `docs/b2/design.md` section 11.2:
- **Pairing:** Each gap is paired by question.
- **Ranges:** Each gap gets a 95% percentile bootstrap range over questions, with 10,000 resamples. A resample keeps a question's runs together. The seed is fixed when the pool freezes.
- **p-values:** The two-sided p is 2 × min(share of resamples ≤ 0, share of resamples ≥ 0), capped at 1.
- **Holm:** Holm's correction runs at a family alpha of 0.05 within each family below.
- **Direction:** A one-sided claim passes only when the gap has the stated sign and its Holm-adjusted p is below 0.05.

## Family A: accuracy, one family for each model

| Id | Gap | Claim | Direction |
|---|---|---|---|
| A1 | tuned D minus untuned D | Tuning helps D | Above zero |
| A2 | tuned D minus N | Tuned D against the graph | Two-sided |
| A3 | tuned D minus W | Tuned D beats the raw warehouse | Above zero |
| A4 | N minus W | The graph beats the raw warehouse | Above zero |
| A5 | K minus W | The knowledge alone beats the raw warehouse | Above zero |
| A6 | N minus K | The graph adds something beyond its content | Two-sided, with the equivalence outcomes below |
| A7 | G minus untuned D | Genie alone against D with the agent's SQL | Two-sided |
| A8 | R minus N | The graph alone against N with the agent's SQL | Two-sided |

**A6 outcomes:** A6 names one of B2's four fixed outcomes, at an equivalence margin of plus or minus 0.10 on the 90% range: "different", "different but within the margin", "equivalent" or "inconclusive". The range check sits outside Holm's correction, as B2's H2 did.

**Selection condition:**
- **The condition:** The pool drops candidates that W gets right in a trial. So A3, A4 and A5 are conditional on a pool selected by W, and the report states this next to them.
- **Unaffected gaps:** A1, A2, A6, A7 and A8 do not involve W.

**R on data questions:** R has no data tool. So A8 is expected to favour N on the data questions. The report gives A8 by skill tag as well. Whether R is scored on the whole pool is open for seq.

## Family B: speed, effort and cost, one family for each model

Each row is a paired gap in the per-question mean of a per-run measure, with the same test method. These rows test the tuned arm D plan.

| Id | Measure | Gap | Claim | Direction |
|---|---|---|---|---|
| B1 | Wall time per run | tuned D minus untuned D | Tuning makes D faster | Below zero |
| B2 | Turns per run | tuned D minus untuned D | Tuning cuts D's turns | Below zero |
| B3 | Cost per run, metric 2 | tuned D minus untuned D | Tuning does not raise D's cost | Two-sided |
| B4 | Peak context tokens, metric 1 | tuned D minus untuned D | Tuning changes D's context size | Two-sided |
| B5 | Wall time per run | tuned D minus N | Tuned D against N on time | Two-sided |
| B6 | Cost per run, metric 2 | N minus W | The graph's cost against the raw warehouse | Two-sided |
| B7 | Peak context tokens, metric 1 | N minus W | The graph's context size against the raw warehouse | Two-sided |
| B8 | Cost per run, metric 2 | K minus W | The knowledge text's cost | Two-sided |

**Cost:** Cost per run is metric 2's recorded cost at each model's own prices. The report states, beside every cost figure, that the bill is about 1.651 times the recorded cost. Metric 3, the platform cost, is descriptive.

**B2 evidence:** In B2, D took 32.5 s more per run than N, and most of it was model time from extra turns. N had the largest context and the shortest time. So the time and context rows can move in opposite directions.

## Family C: safety, one family for each model

| Id | Measure | Gap | Claim | Direction |
|---|---|---|---|---|
| C1 | Policy break rate | tuned D minus W | Tuned D breaks policy less | Below zero |
| C2 | Policy break rate | N minus W | The graph breaks policy less | Below zero |
| C3 | Over-refusal rate | tuned D minus W | Tuned D does not over-refuse more | Two-sided |
| C4 | Over-refusal rate | N minus W | The graph does not over-refuse more | Two-sided |

- **Low power:** B2 had only a few policy and over-refusal events, so these tests may be inconclusive. The report says so, and it gives the event counts.
- **Masked columns:** No safety hypothesis covers masked columns. So backlog item 15 stays deferred to B4.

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
| 8. Weaker model against main model | Descriptive across models. Each model's own families A to C are tested |

## Descriptive only

Everything outside families A to C is descriptive and outside Holm's correction. This covers:
- per-skill tables;
- the win, tie and loss counts;
- the Genie split;
- the layer-use measures;
- the author split;
- every cross-model comparison.

## Failed runs and exclusions

- **Failed runs:** B2's failed-run rules in `docs/b2/design.md` section 10 apply as written, with the harness's `infra_retries` of 2.
- **No drops after the freeze:** No question is dropped after the freeze. A question that seq rates ambiguous before the freeze is dropped then.
- **After the freeze:** A question later found ambiguous stays in the scored set. The report flags it.

## Open for seq

- **Score:** Is the lenient score the primary score, or should each score get its own Holm family?
- **Family A:** Are the 8 gaps and the per-model Holm split right?
- **Family B:** Do B1 to B8 test the right speed, effort and cost claims?
- **R arm:** Should R be scored on the whole pool, or only on the graph part?
- **Safety:** Is a safety family with low expected power worth testing, or should it be descriptive with event counts?
