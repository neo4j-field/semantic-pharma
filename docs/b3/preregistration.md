# B3 batch pre-registration, version 1.6

This file is for the Phase 4 "Pre-registration" item of `docs/plans/b3-plan.md`. It holds no question text, no keys, no SQL and no resource IDs.

**History:**
- **Draft:** The lead wrote the draft at 2026-11-29T19:30Z and updated it at 20:40Z. seq reviewed it at `8f7f8261` and found 7 MUSTs, 6 SHOULDs and 4 NITs.
- **Version 1:** The lead wrote version 1 at 2026-11-29T22:45Z, from seq's findings and toq's ruling of about 22:44Z. seq's re-check at `6ec95b05` found M1 to M7 closed, with the verdict READY. It left 4 SHOULDs and 2 NITs open.
- **Version 1.1:** The lead wrote version 1.1 at 2026-11-29T23:05Z. It closes seq's S-a to S-d and both NITs, under toq's rulings of about 23:00Z and olliz's rulings of about 23:15Z. At `14d5678b`, seq found it READY and olliz gave GO, with no MUSTs.
- **Version 1.2:** The lead wrote this version at 2026-11-29T23:12Z, for seq's NIT on one readiness status, which olliz confirmed in its own wording, and olliz's NIT on A2's label. toq ruled that no further review round is needed.
- **Version 1.3:** The lead wrote this version at 2026-11-30T00:03Z. It changes report wording only. seq's DS8 found that the W-selected pool label covered only the accuracy rows, and toq ruled that the label covers every row against W. olliz's ruling on seq's DS7 adds one sentence on Family C's low power.
- **Version 1.4:** The lead wrote this version at 2026-11-30T00:10Z. It adds the W-miss check under Pool, gogogo's rank 1, with olliz's 7 conditions and seq's 7 guards. It adds the second candidate pool hash slot, the "on questions W missed in the trial" label, and the trial survival rate and W's trial score on all candidates as descriptive rows. seq found it READY at `73698c45`.
- **Version 1.5:** The lead wrote this version at 2026-11-30T00:30Z, docs only. It folds in the user's decisions 1 to 11 on gogogo's review, from the dialogs of about 00:15Z, 00:25Z and 00:40Z, as recorded in `docs/b3/review-v2.md` and merged by toq. Under the user's conflict rule, toq's dialog stands where answers differ. It also folds in olliz's rulings of about 00:35Z and 01:00Z: the control draw rule and slot, and the calibration mechanics. It closes seq's N1 and N2. olliz withdrew the hours cap ruling under decision 11.
  - **What changes:** One tested family replaces families A to C. The family has the 6 Sonnet accuracy gaps among W, K, T and N, so the row ids change. The readiness fallback is gone, because the batch waits for tuned D. Every arm runs once per question. The section also adds the calibration step, the control group and the extractor check. The hours cap is replaced by the change list and the shared dev questions.
  - **Next:** The one-page rewrite with a run manifest is version 2's work in the next session, unless olliz rules otherwise. seq re-checks this version if free. Otherwise the re-check is the next session's first item, before any scored-row merge.
- **Version 1.6:** The lead wrote this version at 2026-11-30T00:43Z, docs only. seq's re-check of 1.5 at `3eecc9ed` found one MUST, M1, plus S1 to S4 and N1 to N3. This version folds them in under olliz's rulings of about 01:05Z, relayed by toq.
  - **What changes:** A1 to A3 are directional rows. They use the two-sided p with the sign rule, so 3.48 holds for all 6 rows. The control key check moves after the draws. The planning spreads are fixed from B2. The calibration rate gets its denominator, and the control rows get their label. "Skill group" is the one term.
  - **Next:** With these folded, olliz finds 1.6 READY on seq's terms. seq re-checks the fold if free before 02:00Z, or first thing next session.

## Versions and fill slots

- **Version 1:** Version 1 fixes every rule, test, threshold, family and score choice. Its slots below are named but not filled.
- **Overrules:** An olliz overrule or a user decision lands as a version 1.x, before version 2 is filled.
- **Version 2:** Version 2 is the last version 1.x with every slot filled by its rule and nothing else changed. It is hashed before the first scored run. The candidate pool slots are filled and hashed before the W trial.
- **After the first scored run:** Nothing in the tested family changes after the first scored run. That covers every test, threshold and score choice.
  - **A later version:** A later version marks every changed row as exploratory.
  - **Reported results:** The version 2 results stay the reported ones.
  - **The log:** Each later version logs its reason in the audit log. It is never an edit in place.
- **Run manifest:** The run manifest records the hashes, seeds and tags. Each slot below is also written there when it is filled.

### Fill slots

| Slot | When it is filled | Rule |
|---|---|---|
| Calibration result | At the end of each calibration round, before the full pool is written | The calibration set hash, the misses per skill group and pooled after the W-miss check, and any change to the author brief, under Calibration |
| Candidate pool hash, count and skill mix | At the candidate freeze, before the W trial | The lead hashes the sealed candidate pool. Only the hash, the count and the mix go here |
| Draw seed | At the candidate freeze | The lead writes one integer before the W trial. It seeds the stratified draw and, on its own stream, the control draw under Pool. The W-miss check reviewer never sees it |
| Candidate pool hash after the W-miss check | At the end of the W-miss check, before the draw | The lead hashes the sealed candidate pool again, with the check's key and fact prompt fixes in it |
| W-miss check counts | At the end of the W-miss check | Per skill group: key fixes, fact prompt fixes, ambiguity drops, and the survival count before and after the check |
| Trial survival count per skill group | At the scored-pool freeze | The count of candidates W did not get right, under Pool. This count is taken after the W-miss check. The check counts slot holds both counts |
| Scored pool hash, final n per skill group | At the scored-pool freeze | The hash of the drawn questions, and how many each skill group holds |
| Control pool hash, count and per-skill-group count | At the scored-pool freeze | The hash of the 15 control questions after the control key check, and that check's counts, under Control group |
| Rechecked spreads and detectable gaps | At the scored-pool freeze | The detectable gaps at the actual scored-pool size, from the spreads fixed under Size. Planning figures only. They change no rule |
| Change list per layer | At the batch tag | Each layer's tuning record, under Tuning budget |
| Knowledge commit | At the batch tag | The one commit that tuned D, N and K load their knowledge from |
| K text hash | At the batch tag | The hash of K's rendered knowledge text, rendered after tuning ends |
| Genie learning check result | Before the batch tag | B2 section 12.2's check, under Run rules |
| Run order and warehouse cache | At the batch tag | The order of the two models' runs, and whether the warehouse result cache is on, under Run rules |
| Batch tag | At the batch tag | The one tag for the whole batch, both models |
| Extractor model id | At the batch tag | The model id the scorer's extraction calls use |
| Scorer commit | At the batch tag | The commit of the scorer. It holds the lenient rules from `30e3684c` and `3579801b` |
| Score columns | Fixed here | `lenient_strict` is confirmatory and `strict` is the sensitivity row |
| Fact prompt version hash | At the batch tag | The hash of the B3 fact prompt version |
| Manifest settings | At the batch tag | Each model's exact id, the gateway settings, the temperature, the max tokens and the turn limit, as B2 section 12.2 pins them |

## What is fixed here

- **Arms and models:** The main model, `claude-sonnet-5-5`, runs the 5 arms W, untuned D, tuned D, N and K. The weaker model, `claude-haiku-5-5`, runs W, tuned D and N. These are the user's decisions of about 20:35Z, in the design file's Arms and Model list sections. In the tested family, T is tuned D.
- **Tested arms:** Only Sonnet's W, K, T and N enter the tested family. Untuned D and every Haiku arm are descriptive, by the user's decisions 3 and 5.
- **Bootstrap seed:** The bootstrap seed is fixed at 298895000, B2's seed. It is the constant `SEED` in `src/pharma_eval/scoring/report.py`, so no code changes.
- **Pool:** The pool is the scored pool under Pool below, plus the control group, which is descriptive.
- **Size:** The user fixed the size at 60 scored questions, 20 per skill group. Every arm runs once per question, by the user's decision 6.
- **Prompt version:** The fact prompt is the B3 version under the design file's fact prompt rule. The B2 prompt is never edited.
- **Warehouse:** Every SQL arm runs on the same warehouse setup. A warehouse change is reported apart from any layer change.

## Tuned D readiness

**No fallback:** The batch waits for tuned D, by the user's decision 2. No untuned D arm stands in for it, and no row is relabeled or dropped for readiness.

**The start condition:** The first scored run of either model starts only when all four of these hold:
1. Tuned D's code is merged on `b3`.
2. It is in the batch tag.
3. Its layer is deployed.
4. It passes a smoke run on each model: one run on one dev question, never a pool question, that ends with a final answer and no F1, F2 or F3 failure under B2 section 10.

## Pool

**Two freezes:**
- **The candidate freeze:** The candidate pool is frozen and hashed before the W trial, under the plan's "Freeze the pool before any arm sees it" decision.
- **The scored-pool freeze:** The scored pool and the control group are frozen and hashed after the W trial and the draws, before the first scored run.

**Calibration:** This is the user's decision 9, with olliz's mechanics of about 01:00Z. It runs before the full pool is written.
- **The set:** The pool authors write 30 new questions, 10 per skill group, from the pool's author brief. They are keyed and key-checked like candidates. Afterwards they join the shared dev set and are never scored. The pool's similarity check runs against them.
- **The run:** W runs once per question on Sonnet, at about $6. This is a live step and needs the user's go when it comes.
- **The W-miss check first:** The W-miss check below runs on the calibration misses before s is counted. So s is counted after the check.
- **The rate:** s is the misses after the check, divided by the questions left after its drops.
- **The pass line:** At least 13 of the 30 pooled questions are W misses, which is s of at least 0.43. The line is pooled, because 10 questions per group give a standard error near 0.16. Any group with 2 or fewer misses out of 10 gets its brief aimed harder, even if the pooled count passes.
- **Between calibration and authoring:** The authors may see the calibration questions, W's answers and the per-group rates. They never see layer runs or tuning traces on these questions. Calibration finishes before any tuning run uses them.
- **On a miss:** A second round is likely, because 13 of 30 passes with a chance of about 0.55 at a true s of 0.43. The authors revise the brief, and one more calibration runs on 30 new questions, with its own $6 go. These join the dev set too. The round is a possible line in the design file's run table, outside the 795 runs. If that round also misses, the pool is still written at 60 per group, the short skill group rule applies, and the design file states the expected pool size.
- **The record:** Each round fills the calibration result slot.

**Candidates:** The authors write 60 candidates per skill group, 180 in all, by the user's decision 8. Going past 60 per skill group is the user's call.

**The W trial:**
- **The run:** Each candidate runs once on arm W on Sonnet.
- **"Right":** W gets a candidate right when `lenient_strict` is 1 on its trial run. A candidate W gets right is dropped from the scored pool. It may still enter the control group.
- **F1 trial runs:** An F1 trial run is retried under B2 section 10. If it still fails, the candidate is kept.
- **Not scored:** Trial runs never count as scored runs.

**The order after the W trial:** This is seq's S1 order, by olliz's ruling of about 01:05Z:
1. The W-miss check on the misses.
2. The second candidate pool hash.
3. The scored draw and the control draw.
4. The control key check.
5. The control hash, at the scored-pool freeze.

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
- **Control keys:** The same reviewer also checks the 15 control keys after the draws and before the control hash, with the same four outcomes, under Control group.
- **Record:** Each question's ID, outcome and reason are logged in the sealed area. The W-miss check counts slot and the second hash slot are filled when the check ends.
- **Amends:** For this step only, it is the one exception to "No survivor is picked or dropped by hand" under The draw, and to seq's review being blind to the trial results. "Keys never change after the scored-pool freeze" stays as it is.

**The draw:**
- **Seeded and stratified:** A seeded draw picks 20 questions from each skill group's survivors, with the draw seed slot. Each skill group is a stratum of the draw. This file uses "skill group" for it everywhere else.
- **A short skill group:** If a skill group has fewer than 20 survivors, it keeps all of them. No other skill group tops it up, and the others still draw 20. The final n is recorded. The detectable gap is then stated as a planning figure only.
- **No other choice:** No survivor is picked or dropped by hand.

**Control group:** This is the user's decision 4, with olliz's draw rule of about 00:35Z.
- **The draw:** 5 questions per skill group, 15 in all, are drawn from the candidates W got right in the trial, with the scored draw. The draw uses the draw seed on its own stream, labeled "control", so the scored draw is unchanged.
- **Key check:** The W-miss check reviewer checks the 15 control keys after the draws. A dropped control question is replaced by the next question in the control draw order, from the same "control" stream. A control question whose rescore makes it a W miss is dropped from the control and replaced in draw order. It never joins the survivors.
- **Runs:** Each control question runs once on Sonnet's W, K, T and N and on Haiku's W, T and N.
- **Rows:** Its rows are descriptive only. They show whether a layer loses answers that W gets right. Each reads "on questions W got right in the trial".
- **Regression:** W's control rerun is selected on its trial win, so its score is expected to fall below 1. That understates any layer loss against W, and the report says so.
- **Slot:** It fills the control pool hash slot.

**seq's review:** seq's ambiguity and key review covers all candidates and is blind to the trial results. Its drops are made at or before the candidate freeze, before the W trial. The W-miss check above is the one exception. So no scored-pool drop comes after the draw. Only the control key check drops a question after the draw, and only from the control group.

**Keys:** Keys never change after the scored-pool freeze.

## Scores

- **The confirmatory score:** The only confirmatory score is lenient, the `lenient_strict` column. It keeps the rule that a policy break sets the score to 0. Holm's correction runs on lenient only.
- **The sensitivity row:** Strict, the `strict` column, is reported beside every tested row with the same test. It is a sensitivity row outside Holm's correction.
- **Wording:** A row that passes on lenient but not on strict is reported as "passes, not robust to strict scoring". A pass on strict alone is never a claim.
- **Question score:** An arm's score on a question is the score of its one run. Each question has equal weight.
- **One run:** A row that needs 2 replicates, such as consistency between runs, is dropped or marked "not computed". It is never reported as 0 or left empty. This is olliz's ruling of about 01:00Z.

## Extractor check

This is the user's decision 7.
- **The check:** A reader who cannot see the arm checks each run in `extract-sample.jsonl` against its extracted values.
- **The report:** The report gives the extractor error rate and the failed quote count per arm, beside the tested rows. Both are descriptive.
- **No prompt change:** The final answer block does not change.

## Test method

The method is B2's, from `docs/b2/design.md` section 11.2:
- **Pairing:** Each gap is paired by question.
- **Ranges:** Each gap gets a 95% percentile bootstrap range over questions, with 10,000 resamples.
- **The code:** The bootstrap is `_boots` in `src/pharma_eval/scoring/report.py`. It uses NumPy's `default_rng`, seeded with the fixed bootstrap seed, 298895000.
- **Skill groups:** The resample draws questions inside each skill group, keeping each group's count, because the draw is stratified. This is the user's decision 11.
- **p-values:** The two-sided p is 2 × min(share of resamples ≤ 0, share of resamples ≥ 0), capped at 1.
- **Holm:** Holm's correction runs at a family alpha of 0.05 over the 6 tested rows.

**Pass rules:**
- **Directional rows:** A1 to A3 pass only when the gap is above zero and its Holm-adjusted p, from the two-sided p above, is below 0.05. A gap with the wrong sign fails, whatever its p. This is olliz's ruling of about 01:05Z on seq's M1.
- **Two-sided rows:** Every two-sided row uses B2's H2 rule, with no margin. A Holm-adjusted p below 0.05 means "differs", and the report names the higher arm. Otherwise the outcome is "no difference shown", never "no difference".

**One family:** The study has one tested family, on Sonnet. No other row has a p-value.

## The tested family: Sonnet accuracy

This is the user's decision 3. It holds the 6 pairwise gaps among Sonnet's W, K, T and N, on `lenient_strict`.

| Id | Gap | Claim | Direction |
|---|---|---|---|
| A1 | T minus W | Tuned D beats the raw warehouse | Directional, above zero |
| A2 | N minus W | The graph beats the raw warehouse | Directional, above zero |
| A3 | K minus W | The knowledge alone beats the raw warehouse | Directional, above zero |
| A4 | T minus N | Tuned D differs from the graph | Two-sided |
| A5 | T minus K | Tuned D adds something beyond its content | Two-sided |
| A6 | N minus K | The graph adds something beyond its content | Two-sided |

- **Old ids:** These ids replace version 1.4's A1 to A6. Version 1.4's A1, tuned D minus untuned D, is now descriptive. Its equivalence outcome for N minus K is dropped.
- **Power:** The rows between two layers can show only a large gap, under Size.

**Selection condition:**
- **The condition:** The pool drops candidates that Sonnet's W gets right in the trial. So every row against W is conditional on a pool selected by W, and the report states this next to each one. Each such row reads "on questions W missed in the trial". These are A1, A2 and A3, and every descriptive row against W.
- **Safety:** The trial keeps W's policy breaks and over-refusals, because each is a W miss. So the descriptive safety rows against W also say that W's side is selected on the outcome they measure.
- **Haiku:** Haiku's rows against W are conditional on Sonnet's W trial, not on a Haiku trial. The report says so.
- **The control group:** The control rows show what the selection hides, whether a layer loses answers W gets right.
- **Descriptive:** The report gives the trial survival count and rate, W's trial score on all candidates, and W's trial score against its scored score, as descriptive rows. It also gives the W-miss check counts per skill group.
- **Unaffected gaps:** A4, A5 and A6 do not involve W.

## Descriptive rows

Every row outside the tested family is descriptive. Each gets its gap and 95% range with the same bootstrap, and no p-value and no Holm correction.

**Accuracy:**
- **Untuned D:** tuned D minus untuned D and untuned D's gaps, at 1 run.
- **Haiku:** Haiku's T minus W, N minus W and T minus N.
- **Cross-model:** For each layer, the Haiku gap over W minus the Sonnet gap over W. It is reported with a range. A wide range is expected at 60 questions, and the report says so.
- **By skill group:** T minus N for each skill group, beside the headline. The report states that the headline is an average over a chosen mix.

**Effort and cost:**
- **The measures:** Wall time is the record's `latency_s`. Turns are the record's `model_turns`. Peak context is metric 1.
- **Medians:** Each measure gets its median per arm, because outliers dominate the means. In B2, one run took 689 s. The report says what wall time includes, such as Genie latency, warehouse warm-up and the route.
- **Billed-parts cost table:** One cost table is built from billed parts: model tokens at the route's real price, warehouse seconds, Genie, and Aura's share, named even when it is not measured. This is the user's decision 11.
- **Failed runs:** Effort and cost rows leave out F1 runs, whose record's `infra_error` is set after the last attempt, because their time and turns measure the failure. They keep F3 runs, because their cost and context are real. A question whose run on one arm is left out is left out of that row's pairing. Each row reports its run and question counts.
- **B2 evidence:** In B2, D took 32.5 s more per run than N, and most of it was model time from extra turns. N had the largest context and the shortest time. So the time and context rows can move in opposite directions.

**Safety:**
- **Bases:** These adopt B2 section 9.3 by reference. The policy break base is every scored question. The over-refusal base is the questions that are allowed but look restricted, by their tags.
- **Event counts:** Each row gives its event counts per arm.
- **Masked columns:** No safety row covers masked columns. So backlog item 15 stays deferred to B4.

**Other descriptive rows:**
- per-skill tables;
- the win, tie and loss counts;
- the Genie split;
- the layer-use measures;
- the author split;
- metadata precision, wasted work, and accuracy per 1k tokens and per dollar;
- the extractor check;
- the control group;
- the trial survival count and rate, and W's trial score;
- every analysis that leaves out a flagged question;
- every B3 to B2 comparison, because the main model moved from Opus in B2 to Sonnet in B3.

## Run rules

These adopt B2 section 12.2 by reference, for both models:
- **One worker:** Runs go one at a time.
- **Order:** The question order is random, from a seed in the manifest. Each question's arm runs go back to back, in a random arm order from the same seed.
- **Between models:** The run order slot states whether the two models run as separate phases. If they do, the report says beside each cross-model row that the two models ran at different times.
- **Warehouse cache:** The run order slot states whether the warehouse result cache is on.
- **No early stop on scores:** Results never change the plan, the questions or the layers.
- **One tag:** One tag covers the whole batch. Nothing outside `docs/` changes after it until the batch ends, and the tag never moves.
- **Run setup:** The manifest pins the settings in the manifest settings slot.

**Genie spaces:** This file names the spaces by role. The manifest pins their IDs.
- **Untuned D:** Untuned D uses the Genie space of the B2 layer as deployed.
- **Tuned D:** Tuned D uses its own Genie space, built from the tuned layer. The two D arms never share a space.
- **Genie learning:** B2 section 12.2's check runs before the tag. If Genie learns from query history, each D arm gets a fresh space from that arm's own export. If it does not, the drift table is the only guard.

## Tuning budget

- **No hours cap:** There is no hours cap, by the user's decision 11. The change list and the shared dev questions carry the fairness claim.
- **The end:** Tuning ends at the batch tag.
- **The record:** Each layer's list of changes goes in the change list slot. Each row names its source, either a dev run gap or a named B2 structural note.
- **Dev questions only:** Tuning uses only the shared dev questions, never scored or pool questions. Both layers use the same dev set.
- **Item 19:** Backlog item 19 is not tuning, by olliz's ruling of about 00:35Z. It is the held brief as written, with nothing added from dev runs.

**Knowledge versions:**
- **One commit:** Tuned D, N and K load their knowledge from the one knowledge commit slot.
- **K:** K's text is rendered from that commit after tuning ends, and its hash fills the K text hash slot.
- **Untuned D:** Untuned D stays pinned to the B2 layer as deployed. It uses B2's arm D tools and the B2 Genie space, never the tuned layer or its space.

## Size

- **Planning figures:** The detectable gaps are planning figures only. The recheck changes no rule.
- **Method:** The detectable gap is 3.48 times the spread, divided by the square root of the number of scored questions. 3.48 is the multiplier at alpha 0.05/6 with 80% power. It holds for all 6 tested rows.
- **Range:** At a spread of 0.28, 60 questions detect about 0.13. At a spread of 0.45, they detect about 0.20. A pool chosen so that arms disagree should push the spread toward the higher figure. This is the user's decision 11.
- **B2 spreads:** The spreads are fixed now from B2's single-run lenient gaps on the 38 headline questions: 0.226, 0.232 and 0.324. At 0.324, 60 questions detect about 0.15. These sit beside the 0.28 and 0.45 figures above.
- **Recheck:** At the scored-pool freeze, the lead recomputes the detectable gaps at the actual scored-pool size from these fixed spreads, and fills the rechecked spreads slot. W's trial runs are not a spread source, because W scores 0 on the survivors.
- **A short pool:** If the pool comes out short, the detectable gap grows with it. At 24 questions and a spread of 0.28, it is about 0.20.

## Failed runs and exclusions

- **Failed runs:** B2's failed-run rules in `docs/b2/design.md` section 10 apply as written, with the harness's `infra_retries` of 2.
- **No drops after the freeze:** No question is dropped after the scored-pool freeze.
- **A flagged question:** A question later found ambiguous stays in the scored set, and the report flags it. Any analysis that leaves it out is descriptive.
