# B3 benchmark design

This is the design file for Phase 4 of `docs/plans/b3-plan.md`. It holds no question text, no keys and no SQL.

- **How it started:** It began with the answer format contract, by toq's ruling of 2026-11-29T15:55Z, made at the user's request. The tuned arm D plan joined it at 16:22Z, by plan rev 7.
- **What was added:** At 2026-11-29T19:28Z the lead added the arms, the model list, the question pool, power and size, and the tuned layer plan.
- **The user's decisions, rev 10:** At about 20:35Z, in a dialog, the user set the main model to Sonnet and the weaker model to Haiku. The user also cut the arms to 5 and fixed the size at 60 questions. toq relayed the decisions, and the lead updated the Arms, Model list, Size and Cost sections at 20:36Z.
- **Review status:** seq reviewed this file and the diagnosis at `5fd9132d`. The lead folded in seq's findings at 2026-11-30T00:01Z, with toq's ruling on DS8 and olliz's rulings on DS7 to DS9 of about 00:00Z. The pre-registration is fixed at version 1.4, which adds the W-miss check by olliz's GO of about 00:10Z. It settles the three questions this file once left open for seq.
- **Pre-registration 1.5 governs:** At 2026-11-30T00:35Z the lead folded olliz's 5(a) into the Question pool, Power and size, and Cost sections, under the user's decisions of 2026-11-30 in `docs/b3/review-v2.md`. Elsewhere, this file still names the old families A to C, the readiness fallback and the k = 5 rule. Where it differs from pre-registration 1.5, the pre-registration wins: one tested family of 6 Sonnet gaps, no fallback, and every other row descriptive. The one-page rewrite in the next session replaces those lines.
- **Pre-registration 1.7 governs:** At 2026-11-30T00:52Z the lead wrote pre-registration 1.7, from the user's three cuts and olliz's rulings of about 00:50Z and 01:10Z. Tuning moves to B4, Haiku leaves the benchmark, and the W screen is gone. Sonnet runs W, K, D and N once each on 90 scored questions, with D as B2's layer as deployed. That is 360 runs plus 30 calibration runs, about $84. Calibration guards against a ceiling, with a pass line of 12 of 30 after a key check on the misses, by olliz's acceptance of gogogo's C1 to C5 at about 01:20Z. A second calibration miss goes to the user. Every section below that names tuned D, untuned D, Haiku, the W trial, the draws, the control group, 60 questions or 180 candidates is superseded by 1.7. Its "What goes" section lists the removed rules. The one-page rewrite in the next session replaces those lines.

## Answer format contract

**Decision:** The next benchmark fixes the answer format at the source. Either the answer contract or each question states the format it wants:

- **Rates:** Rates are given to 4 decimals.
- **Dates:** Dates are given as ISO dates.
- **Signs:** The sign convention is stated.
- **Entities:** The question says whether it wants the name or the code.

**B2 evidence:**

- daz hand-sorted the B2 extracts on the 38 headline questions. Most strict-0 runs gave a right answer in a format the scorer rejects: W 16 of 25, D 16 of 21 and N 17 of 21.
- `b2_D_GQ24_r1` and `b2_N_GQ24_r1` carry the same figures with the same sign, and they scored differently. daz lists GQ24 as a sign error against the key. Both answers carry that sign, so it does not explain why D scored 1 and N scored 0. See `docs/b3/b2-diagnosis.md`.
- For B2's answers, the B2 report uses daz's lenient score, which replaces O-16. Backlog item 26 ports it onto `b3`. Its rules cover code-to-name aliases, digits-only keys, a fixed list of date formats, a rate tolerance of half a unit of the last stated digit, capped at 0.05 pp, and the first number after a digit-free lead-in. For example, against a key of 12.38%, the answer "12.3%" fails, because its gap of 0.08 pp is over the 0.05 pp cap. This line follows the code, by olliz's triage of audit SHOULD 9, of about 00:45Z on 2026-11-30.

**Both scores pre-registered:** By toq's ruling of 2026-11-29T16:01Z, the Phase 4 pre-registration fixes both the strict and the lenient score for every hypothesis. Lenient is strict OR lenient, so it never turns a pass into a fail. On B2, it flipped 48 runs from 0 to 1. On the 38 headline questions, the headline moved to W 0.882, D 0.934 and N 0.934.

**Why at the source:** Each scorer rule accepts one more format after the fact. A stated format removes the miss before the run, so a format miss stops looking like a wrong answer.

## Fact prompts

**Rule:** A fact's extract prompt asks for the claim the answer makes, never for every name it mentions. A good example is "Which brands does the answer say are below safety stock? Quote them." A bad example is "Which names does the answer give? Quote them." This comes from the user's go, relayed by toq at about 17:12Z.

**B2 evidence:** On GQ17 the key was right, and all 6 runs named only the key's brand as short. The bad prompt also picked up the brands each answer named as not short, so the extract failed the set. See `docs/b3/b2-diagnosis.md`.

**Versioning, by olliz:**

- **B3 version:** The new fact prompt rule is a B3 prompt version. The B2 prompt is never edited in place.
- **B2 replay:** The B2 scoring replay keeps the B2 prompt or the recorded extracts.
- **Pre-registration:** The pre-registration names the prompt version.
- **Rescore label:** Any B2 rescore with the new prompt is labelled a rescore.

**Where it goes:** The rule is in all three Part 2 copies, word for word. toq added it at the user's request to `.claude/agents/question-author.md` in `6a3546da`, then to `.claude/agents/key-checker.md` and `docs/plans/codex-questions.md` in `33485cd6`. Author briefs no longer copy it by hand. The operator item is closed.

## Arms

The main model runs on 5 arms, and the weaker model on 3, as the Model list says. Every arm uses the same harness settings, prompt base and answer contract as B2.

| Arm | Tools | What it tests |
|---|---|---|
| W | B2's arm W tools: raw schema and `run_sql` | The baseline |
| D, untuned | B2's arm D tools, with the B2 layer as deployed | B2's Databricks layer on the new pool |
| D, tuned | `TUNED_D_TOOLS`, with `uc_get_context` from `uc-context`, plus the tuning in the tuned layer plan | What tuning buys on D |
| N | B2's arm N tools, with the tuned graph layer | The graph layer |
| K, knowledge only | W's tools, plus the shared business knowledge as plain text in the prompt | The content without a platform |

**K, knowledge only:**
- **What it gets:** The text is rendered from the knowledge both layers load, the files that `load_knowledge()` reads. It is rendered from the one knowledge commit after tuning ends, as pre-registration L38 and L220 say, so K carries the same tuned knowledge as D and N. It has no platform and no tool beyond W's. The rendered text is hashed, and the hash fills the pre-registration's K text hash slot.
- **B2 evidence:** Hypothesis 2 held. D and N tie on 34 of 39 questions, and Table 24 lists the same open knowledge items on both platforms. If the content does the work, K should match D and N. CQ01 is the one B2 case where the knowledge changed the SQL. W combined a deprecated archive table with the current one. N never queried it. D queried it on both runs and still scored 1.

**Dropped arms:** The user dropped G, Genie only, and R, graph only, at about 20:35Z. No B3 arm takes away the agent's own SQL.

## Model list

- **Main model:** The main model is `claude-sonnet-5-5`, on all 5 arms. B2's Table 18 and the C-12 second model both used it. It is not the B2 model, so B2's Opus numbers are descriptive context only.
- **Weaker model:** The weaker model is `claude-haiku-5-5`, on W, tuned D and N. If tuned D fails the pre-registration's readiness test, which is one status for both models, both models run untuned D in its place. A1 and B1 to B4 then drop.
- **Haiku prices:** `eval/config/haiku/harness.yaml` comes from main `34c012f5`. A prompt over 100K tokens is priced at Haiku's higher rates, $0.50 in and $2.50 out per million tokens, so the records stop undercounting those calls. That is one small branch, `haiku-harness`.
- **B2 evidence:** Hypothesis 4 held for Opus. On B2's 5 C-12 questions, Sonnet scored 0.800 on W, D and N alike, against Opus's 0.800, 0.800 and 0.700, at under half the cost per run. Five questions are too few to show whether a weaker model needs the layer more.
- **Live check:** Whether the AI Gateway serves each model is a live check for "After B3".

## Question pool

**Discriminating questions:**
- **The rule:** Each candidate runs once on arm W in a trial on the main model, Sonnet. A candidate W gets right is dropped. W gets it right when `lenient_strict` is 1 on its trial run, as pre-registration L83-84 says. An F1 trial run is retried under B2 section 10, and the candidate is kept if it still fails. Only W's trial result is used, so the layer arms never shape the pool. The trial is a live step for "After B3".
- **Selection bias:** Dropping W's trial wins lowers W's scored mean on the kept questions, partly by chance. So every row against W is conditional on a pool selected by W, and the report labels each one "on questions W missed in the trial". That covers A3, A4 and A5, B6, B7 and B8, and C1 to C4. It also covers B5, C1 and C3 when untuned D stands in for tuned D. The trial keeps W's policy breaks and over-refusals, because each is a W miss. So the C1 to C4 label says that W's side of those rows is selected on the outcome they measure. The gaps that do not involve W are not affected: tuned D minus untuned D, tuned D minus N and N minus K.
- **B2 evidence:** W was right on both runs of 24 of 39 questions, and every arm got the same score on 32 of 39. A layer beat W on only 5. The authors' `w_answerable: false` tag did not predict a W miss, because W scored 0.538 on those 13.

**Skill strata:** The three parts below are the pre-registration's skill strata. Each question belongs to one stratum, and the draw takes 20 scored questions from each, 60 in all. The candidate count per stratum fills the pre-registration's "Candidate pool hash, count and skill mix" slot at the candidate freeze.

| Stratum | Scored | Targets |
|---|---|---|
| Raw schema misleads | 20 | Knowledge the warehouse cannot show, such as a deprecated table, an unratified definition or a filter rule. CQ01 is the B2 model |
| Graph | 20 | Multi-step paths, lineage and impact across 4 or more systems |
| Databricks | 20 | Complex governed metrics and time grains in metric views |

**Skill tags:** Each question also carries one skill tag, such as B2's C1 to C6 and S1 to S7. Tags are not strata. Per-tag and per-stratum results are descriptive only, because about 20 questions cannot show a 0.13 gap.

**Allowed but restricted-looking questions:** No share is set for questions that are allowed but look restricted. C3 and C4 are expected to move to descriptive under the k = 5 rule, or to be inconclusive if tested. B2 had one over-refusal, and the W trial keeps W's over-refusals in the pool. Authors still tag every such question. If 5 or more reach the scored pool, C3 and C4 are tested as written, with the event counts and the selection label beside them. This is olliz's ruling on seq's DS7, of about 00:00Z.

**Format:** Every question states its answer format under the answer format contract above. Every set fact uses the fact prompt rule.

**Authors and keys:**
- **Authors:** Question author subagents write candidates from the author view only, apart from the layer builders, under the plan's frozen pool rules.
- **Key checks:** A key checker keys each candidate independently.
- **Disagreements:** A disagreement goes to seq. So does a key that an offline DuckDB check against the data rejects.
- **B2 evidence:** GQ10, GQ14 and GQ17 show that a key every arm misses in the same way hides any layer effect. On GQ17, the cause was the extract prompt, not the key.

**Candidates:** Each skill stratum holds 60 candidates at the candidate freeze, 180 in all, by the user's decision 8 of 2026-11-30. Going past 60 per stratum is the user's call.
- **s from B2:** s is W's per-run miss rate under `lenient_strict`. On B2's records it is 0.10, 7 of 70 W runs, by seq's re-check of about 00:21Z. At s = 0.10, 60 candidates give about 6 survivors per stratum, so the scored pool would come out near 18.
- **The aim:** ceil(25 / s) is at most 60 only when s is about 0.42 or more. So the authors aim the pool at questions W misses.
- **Calibration:** Before the full pool is written, W runs once on Sonnet on 30 new keyed dev questions, 10 per skill group, at about $6, by the user's decision 9. It needs the user's go when it comes. s is the misses after the W-miss check, divided by the questions left after its drops. The pass line is at least 13 misses of 30 pooled, s of at least 0.43, by olliz's mechanics of about 01:00Z. A group with 2 or fewer misses gets its brief aimed harder. On a miss, the authors revise the brief and one more round runs, with its own go. The pre-registration's Calibration section holds the full rule.
- **The expected short pool:** If the aim is missed after the second round, the pool is still written at 60 per stratum. The expected scored pool is then about 60 × s per stratum, capped at 20, and the pre-registration's short-stratum rule records the final n. A short stratum costs power only, never validity.
- **No extra margin:** The W-miss check's drops get no extra margin factor, by olliz's follow-up GO of about 00:10Z.
- **Survival guess:** A run is a miss when `lenient_strict` is not 1, the trial's own rule.
- **Other drops:** seq's ambiguity and key review covers all candidates, blind to the trial, and its drops are made at or before the candidate freeze, as the pre-registration's "seq's review" rule says, at L133 in version 1.6. The text-similarity drops, against B2's questions and the dev questions, are made at or before the candidate freeze too. The one drop after the trial is the pre-registration's W-miss check, from version 1.4. It sees only W's misses and the 15 control keys, and has four closed outcomes. Its check on W's misses runs before the seeded draw, and its control key check runs after the draws. Any other later drop would be a choice made after results are seen. Authors write enough that the count still holds after these drops.
- **Slot note:** s, the formula and each stratum's count are a planning note beside the pre-registration's candidate pool slot. They change no pre-registration rule.

**Tonight:** The pool waits for the next session, by the lead's call of 19:28Z. It cannot be whole before 02:00Z, for three reasons:
- The Codex half waits for "After B3" and its own go.
- The full pool waits on the calibration run, a live step that needs the user's go.
- The W trial is a live step.

## Power and size

**Method:** The method is B2's, from `docs/b2/design.md` section 11.3. It is a paired normal test with 80% power, at alpha 0.05 divided by the number of tested gaps, the first Holm step. The detectable gap is the multiplier times the spread, divided by the square root of the number of scored questions. The spread is the standard deviation of the per-question gaps, with a question's score the mean of its runs on an arm.

**Tested gaps:** The one tested family is the 6 pairwise gaps among Sonnet's W, K, T and N, by the user's decision 3: T minus W, N minus W and K minus W, directional, and T minus N, T minus K and N minus K, two-sided. The directional rows use the two-sided p with the sign rule, by olliz's ruling of about 01:05Z on seq's M1. Every Haiku row and untuned D are descriptive.
- **Multiplier:** At alpha 0.05/6, the multiplier is 2.64 plus 0.84, which is 3.48. It holds for all 6 rows.
- **One run:** A question's score is its one run's score, by the user's decision 6.

**B2 spreads:** These come from the lead's per-question strict tally in `docs/b3/b2-diagnosis.md`. They cover the 38 headline questions, with 2 runs per arm, on Opus.

| Gap | Spread | Detectable gap at 60 questions, Sonnet |
|---|---|---|
| D minus W | 0.226 | 0.10 |
| N minus W | 0.280 | 0.13 |
| D minus N | 0.232 | 0.10 |

**Size:** The user fixed the size at 60 scored questions, at 1 run per arm. At a spread of 0.28, Sonnet's detectable gap is 3.48 × 0.28 / √60, about 0.13. At 0.45, it is about 0.20, by the user's decision 11. One run per question widens the spread over B2's 2-run figures, and a pool aimed at W misses should too, so the higher figure is the likelier one.
- **Fixed spreads:** The spreads are fixed now from B2's single-run lenient gaps on the 38 headline questions: 0.226, 0.232 and 0.324, beside the 0.28 and 0.45 figures. At 0.324, 60 questions detect about 0.15.
- **Recheck:** At the scored-pool freeze, the lead recomputes the detectable gaps at the actual scored-pool size from the fixed spreads. The pre-registration's rechecked spreads slot records them, as planning figures only. W's trial runs are not a spread source, because W scores 0 on the survivors. The size stays at 60.
- **A short pool:** At s = 0.10 the pool comes out near 18, and the detectable gap at a spread of 0.28 is about 0.23.
- **B2 lenient spreads:** seq computed them on the 38 headline questions at `5fd9132d`, on 2-run means: D minus W 0.194, N minus W 0.226 and D minus N 0.201.

**Runs:** These come from toq's run plan of about 00:50Z, at 1 run everywhere and 180 candidates.

| Section | Runs | Estimate |
|---|---|---|
| Calibration, W on 30 dev questions | 30 | $6 |
| W trial, Sonnet, 180 candidates | 180 | $35 |
| Sonnet W, K, T and N, 60 questions | 240 | $53 |
| Sonnet untuned D, 60 questions | 60 | $17 |
| Haiku W, T and N, 60 questions | 180 | $14 |
| Control group, 15 questions on 7 arm-model pairs | 105 | $17 |
| **Total** | **795** | **about $142** |
| Possible: a second calibration round, on a miss | 30 | $6 |

The possible line is outside the total. A second round is likely, because 13 of 30 passes with a chance of about 0.55 at a true s of 0.43. Each round needs its own go.

**Cost:** These are list-price estimates built from the platform cost per run that daz measured for B2. B2's runs were at Opus prices, so each row scales B2's model share by its own model's prices, as the Sonnet and Haiku notes below say. The model share comes from the billing reads, which bill at 1.651 times the runner's prices.

| Arm and model | Per run |
|---|---|
| Sonnet, W and K | $0.195 |
| Sonnet, untuned D and tuned D | $0.280 |
| Sonnet, N | $0.200 |
| Haiku, W | $0.061 |
| Haiku, tuned D | $0.125 |
| Haiku, N | $0.051 |

- **Totals:** The run table under Power and size gives the totals, about 795 runs and $142.
- **Billed parts:** The report's cost table is built from billed parts, by the user's decision 11, under pre-registration 1.5.

- **Sonnet:** Its rows halve B2's Opus model share, at Sonnet's $2 and $10 against Opus's $4 and $20 per million tokens. They keep B2's warehouse and Genie share.
- **Haiku:** Its rows take one 40th of B2's Opus model share, at $0.10 and $0.50 per million tokens. They keep the same warehouse and Genie share, so the warehouse and Genie make up most of each Haiku run's cost. Calls over 100K tokens cost more, but B2's peak context per run was 16k to 28k tokens, so the estimate leaves that tier out.
- **Upper bounds:** Tuned D is priced as untuned D. That is an upper bound if tuning cuts turns.
- **K:** K's knowledge text adds input tokens. This is not estimated yet, and prompt caching should keep it small.
- **Not counted:** Aura is not counted, because Neo4j bills it. Scoring extract spend falls under the S-10 extract cap.

## Tuned layer plan

**Gaps from B2:** Table 24 lists the same open knowledge items on both platforms. These are roles, teams, platforms, standards and 4 `warehouse_metadata` tables, and neither layer covers them. These items go to the shared knowledge, so both layers get them in the same change.

**Rules:**
- **Dev questions only:** Gaps are found on the dev questions only, never on scored or pool questions. The file records each gap, the fix for each layer, and the hours each fix took.
- **One cap:** D and N each get the same hours cap, the pre-registration's hours cap slot. olliz sets it before any tuning starts, as pre-registration L35 and L212 say.
- **Item 19:** Backlog item 19, whether a change to both layers' YAML counts as tuning, is ruled on before tuning starts, as pre-registration L216 says.
- **Deploys:** The redeploy and every live call wait for "After B3".

**Fix 1:** Fix 1, the `uc_get_context` tool, is the first D fix. It is offline code on `op/b3-uc-context`. Its hours are in the board's fix 1 lines.

## Closed questions for seq

The pre-registration settles the three questions this file left open for seq:
- **The tested gaps:** Holm runs per model, with the family tables at pre-registration L110-116.
- **Spread:** The spread is a planning figure only, at pre-registration L225-227.
- **W bias:** The W-selected pool is a stated condition, at pre-registration L137, widened in version 1.3 to every row against W.

## Tuned arm D plan

**Status:** Planning only, by plan rev 7 (`5ea03d39`, toq, olliz's go). The user chose "Send as a B3 proposal" in daz's dialog at about 16:35Z. Each of these needs the user's go, asked through daz: fix 1's tool code, the layer changes, every live call and the redeploy. No builder is briefed for this item until then.

**B2 evidence:** In B2's 228 headline runs, arm D took 32.5 s more per run than arm N. daz split the gap from the raw logs, per tool against N's matching tools:

| Part | D | N | Note |
|---|---|---|---|
| Model time | 50.3 s | 34.1 s | 7.5 turns at 6.7 s against 5.8 turns at 5.9 s |
| Genie | 8.6 s | none | 0.32 calls a run at 27 s each, slowest 62 s. 14 of the 24 runs with a Genie call were fully right. The 10 misses are all on the 9 all-fail questions |
| `describe_table` | 6.5 s | 3.4 s | 4.2 calls against 2.8 |
| `uc_*` functions | 5.6 s | 0.4 s | `uc_check_policy` 2.7 s a call against 0.56 s for `check_policy`. `uc_trace_supply_exposure` 13 s a call |
| `run_sql` | 10.4 s | 9.4 s | D is faster per call, 1.9 s against 2.6 s, so the SQL is not the cause |

The parts sum to about 34 s, because N's own `get_context` and `check_policy` time offsets them. The biggest part is model time from extra turns, so fewer turns is the main lever. The lead reruns daz's timing script, `semantic-pharma-b3-scratch/tool_time.py`, on the archived B2 records to confirm these numbers before tuning starts.

**Candidate fixes, in order of the time each can save:**

1. **UC context tool:** An arm D tool like N's `get_context`. It returns comments, tags, metric views and join paths in one call, to cut turns and `describe_table` calls. The tool code is an offline build. Its brief and size estimate go to the user through daz first.
2. **Genie tuning:** Instructions, example SQL and trusted assets. The other option is metric views in place of Genie for simple metrics.
3. **Precomputed tables:** Policy and lineage tables in place of the slow `uc_*` functions.
4. **The GQ22 outlier:** A look at the GQ22 run of 689.5 s, where no single tool call took over 62 s. The lead does this offline from the B2 raw log, and the result goes in `docs/b3/b2-diagnosis.md`.

**Warehouse:** A serverless or warmed warehouse is an infrastructure change, not layer tuning. If the design uses one, every SQL arm runs on the same warehouse setup. The report shows the warehouse change apart from the layer change. It is a live step after B3, with its own cost estimate.

**Fairness:** D and N get the same hours cap, the pre-registration's hours cap slot, which olliz sets before any tuning starts. Each layer's hours and list of changes fill the hours used slot at the batch tag. Tuning uses only the dev questions, never scored or pool questions. Fixes 2 and 3 build example SQL and precomputed tables, which can encode answers. So the pool's text-similarity check runs against the dev questions too, and seq reviews each fix's example SQL and tables for overlap with the pool.

**Arms and comparisons:** The B3 batch adds an untuned D arm on the same B3 pool, with the B2 layer as deployed. The pre-registered paired gaps are tuned D against untuned D, N and W, all within the B3 batch. B2's D numbers appear only as descriptive context, because B2 ran other questions. Context and cost metrics 1, 2 and 7 apply to tuned D as well, so a turn saving that costs tokens shows up.

**Power and size:** The untuned D arm is one more arm in the run count. With the knowledge-only arm, tuned D and untuned D, Sonnet runs on 5 arms. Haiku runs on W, tuned D and N. If tuned D fails the readiness test, which is one status for both models, both models run untuned D, and A1 and B1 to B4 drop. The size is fixed at 60 questions, as Power and size above says.
