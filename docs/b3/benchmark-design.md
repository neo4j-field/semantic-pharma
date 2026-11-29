# B3 benchmark design

This is the design file for Phase 4 of `docs/plans/b3-plan.md`. It holds no question text, no keys and no SQL.

- **How it started:** It began with the answer format contract, by toq's ruling of 2026-11-29T15:55Z, made at the user's request. The tuned arm D plan joined it at 16:22Z, by plan rev 7.
- **What was added:** At 2026-11-29T19:28Z the lead added the arms, the model list, the question pool, power and size, and the tuned layer plan.
- **Draft status:** Every number below stays a draft until seq reviews this file and the diagnosis. The pool does not freeze, and the pre-registration is not fixed, before that review.

## Answer format contract

**Decision:** The next benchmark fixes the answer format at the source. Either the answer contract or each question states the format it wants:

- **Rates:** Rates are given to 4 decimals.
- **Dates:** Dates are given as ISO dates.
- **Signs:** The sign convention is stated.
- **Entities:** The question says whether it wants the name or the code.

**B2 evidence:**

- daz hand-sorted the B2 extracts. Most strict-0 runs gave a right answer in a format the scorer rejects: W 16 of 25, D 16 of 21 and N 17 of 21.
- `GQ24` is a sign error, and `b2_D_GQ24_r1` and `b2_N_GQ24_r1` scored differently with the same figures. See `docs/b3/b2-diagnosis.md`.
- For B2's answers, the B2 report uses daz's lenient score, which replaces O-16. Backlog item 26 ports it onto `b3`. Its rules cover code-to-name aliases, digits-only keys, a fixed list of date formats, a rate tolerance of half a unit of the last stated digit with a 0.1 pp floor, and the first number after a digit-free lead-in.

**Both scores pre-registered:** By toq's ruling of 2026-11-29T16:01Z, the Phase 4 pre-registration fixes both the strict and the lenient score for every hypothesis. Lenient is strict OR lenient, so it never turns a pass into a fail. On B2, it flipped 48 runs from 0 to 1, and the headline moved to W 0.882, D 0.934 and N 0.934.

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

Each model runs on 7 arms. All 7 use the same harness settings, prompt base and answer contract as B2.

| Arm | Tools | What it tests |
|---|---|---|
| W | B2's arm W tools: raw schema and `run_sql` | The baseline |
| D, untuned | B2's arm D tools, with the B2 layer as deployed | B2's Databricks layer on the new pool |
| D, tuned | `TUNED_D_TOOLS`, with `uc_get_context` from `uc-context`, plus the tuning in the tuned layer plan | What tuning buys on D |
| N | B2's arm N tools, with the tuned graph layer | The graph layer |
| K, knowledge only | W's tools, plus the shared business knowledge as plain text in the prompt | The content without a platform |
| G, Genie only | `genie_ask` only, with no `run_sql` | The Databricks layer by itself |
| R, graph only | N's three graph tools only, with no `run_sql` | The graph layer by itself |

**K, knowledge only:**
- **What it gets:** The text is rendered once from the knowledge both layers load, the files that `load_knowledge()` reads. It has no platform and no tool beyond W's. The rendered text is hashed, and the pre-registration names the hash.
- **B2 evidence:** Hypothesis 2 held. D and N tie on 34 of 39 questions, and Table 24 lists the same open knowledge items on both platforms. If the content does the work, K should match D and N. CQ01 is the one B2 case where the knowledge changed the SQL. There, both layer arms left out a deprecated table that W used.

**G and R, layer only:**
- **What they test:** These arms take away the agent's own SQL. G answers through Genie alone.
- **R's limit:** R has only `get_context`, `get_reference` and `check_policy`. They return the graph's knowledge, not warehouse rows. So R can answer only the questions the graph's own content covers, such as lineage, paths and impact. On a data question, a right R answer is a refusal or a "cannot tell". The report shows R by skill tag.
- **No new tool:** A graph query tool would be new tool code that the plan does not name, so it goes to "Later".
- **B2 evidence:** Arm D's data came from Genie or a certified query on 31 of 78 runs. A layer SQL run beat W on only 2 questions, CQ01 and GQ05. So B2 cannot say how good the layers are without the agent's SQL.

## Model list

- **Main model:** `claude-opus-5-5`, the B2 model.
- **Weaker model:** `claude-sonnet-5-5`, on all 7 arms. B2's Table 18 and the C-12 second model both used it, so it has two points of reference. Haiku is left out: `eval/config/haiku/harness.yaml` undercounts calls over 100K tokens.
- **B2 evidence:** Hypothesis 4 held for the main model and was unclear for a weaker one. On 5 questions, Sonnet scored 0.800 on W, D and N alike, which is too few to show whether a weaker model needs the layer more.
- **Live check:** Whether the AI Gateway serves each model is a live check for "After B3".

## Question pool

**Discriminating questions:**
- **The rule:** Each candidate runs once on arm W in a trial on the main model. A candidate W gets right is dropped. Only W's trial result is used, so the layer arms never shape the pool. The trial is a live step for "After B3".
- **Selection bias:** Dropping W's trial wins lowers W's scored mean on the kept questions, partly by chance. So the W gaps, tuned D, N and K each minus W, are conditional on a pool selected by W. The pre-registration says so. The gaps that do not involve W are not affected: tuned D minus untuned D, tuned D minus N, N minus K, G minus untuned D and R minus N.
- **B2 evidence:** W was right on both runs of 24 of 39 questions, and every arm got the same score on 32 of 39. A layer beat W on only 5. The authors' `w_answerable: false` tag did not predict a W miss, because W scored 0.538 on those 13.

**Platform-specific questions:** The mix is fixed before the pool freezes. Each question carries one skill tag. Per-skill results are descriptive only, because about 33 questions cannot show a 0.10 gap.

| Part | Share | Targets |
|---|---|---|
| Raw schema misleads | 34 | Knowledge the warehouse cannot show, such as a deprecated table, an unratified definition or a filter rule. CQ01 is the B2 model |
| Graph | 33 | Multi-step paths, lineage and impact across 4 or more systems |
| Databricks | 33 | Complex governed metrics and time grains in metric views |

**Format:** Every question states its answer format under the answer format contract above. Every set fact uses the fact prompt rule.

**Authors and keys:**
- **Authors:** Question author subagents write candidates from the author view only, apart from the layer builders, under the plan's frozen pool rules.
- **Key checks:** A key checker keys each candidate independently.
- **Disagreements:** A disagreement goes to seq. So does a key that an offline DuckDB check against the data rejects.
- **B2 evidence:** GQ10, GQ14 and GQ17 show that a key every arm misses in the same way hides any layer effect. On GQ17, the cause was the extract prompt, not the key.

**Candidates:** About 220 candidates make a scored pool of 100.
- **Survival:** If the authors aim at W misses, about half should survive the trial. In B2, without aiming, W missed at least one run on 15 of 39 questions, about 38%.
- **Other drops:** seq's ambiguity and key review drops a few more. So does the text-similarity check against B2's questions and the dev questions.

**Tonight:** The pool waits for the next session, by the lead's call of 19:28Z. It cannot be whole before 02:00Z, for three reasons:
- The Codex half waits for "After B3" and its own go.
- The count and the mix are drafts until seq reviews them.
- The W trial is a live step.

## Power and size

**Method:** The method is B2's, from `docs/b2/design.md` section 11.3. It is a paired normal test with 80% power, at alpha 0.05 divided by the number of tested gaps, the first Holm step. The detectable gap is the multiplier times the spread, divided by the square root of the number of scored questions. The spread is the standard deviation of the per-question gaps, with a question's score the mean of its runs on an arm.

**Tested gaps:**
- **The 8 gaps:** The draft family has 8 gaps for each model:
  - tuned D minus untuned D;
  - tuned D minus N;
  - tuned D minus W;
  - N minus W;
  - K minus W;
  - N minus K;
  - G minus untuned D;
  - R minus N.
- **Multiplier:** At alpha 0.05/8, the multiplier is 2.73 plus 0.84, which is 3.58.
- **Holm families:** Each model is its own Holm family, so the weaker model's 8 gaps add no correction to the main model's.

**B2 spreads:** These come from the lead's per-question strict tally in `docs/b3/b2-diagnosis.md`. They cover the 38 headline questions, with 2 runs per arm.

| Gap | Spread | Questions for a 0.10 gap |
|---|---|---|
| D minus W | 0.226 | 66 |
| N minus W | 0.280 | 101 |
| D minus N | 0.232 | 70 |

**Size:** The size is 100 scored questions with 2 replicates. At B2's largest spread of 0.280, the detectable gap is 3.58 × 0.280 / √100, about 0.10.
- **Larger spread:** A pool aimed at W misses should widen the spread. At B2's pilot spread of 0.35, 100 questions detect about 0.125. A gap of 0.10 would need about 157 questions.
- **More replicates:** More replicates shrink only the within-question part of the spread, so the design adds questions, not replicates.
- **Recheck:** The lead recomputes the spreads from the lenient scores in `scores.csv` before the pre-registration fixes the size.

**Runs:** 100 questions × 2 replicates × 7 arms × 2 models is 2,800 scored runs. The W trial adds about 220 runs.

**Cost:** These are list-price estimates at the platform cost per run that daz measured for B2. The model share comes from the billing reads, which bill at 1.651 times the runner's prices.

| Section | Runs | Per run | Estimate |
|---|---|---|---|
| Main model, W and K | 400 | $0.336 | $134 |
| Main model, untuned D, tuned D and G | 600 | $0.444 | $266 |
| Main model, N and R | 400 | $0.358 | $143 |
| Weaker model, W and K | 400 | $0.195 | $78 |
| Weaker model, untuned D, tuned D and G | 600 | $0.280 | $168 |
| Weaker model, N and R | 400 | $0.200 | $80 |
| W trial, main model | 220 | $0.336 | $74 |
| **Total** | **3,020** | | **about $943** |

- **Weaker model:** Its rows halve the model share, at Sonnet's $2 and $10 against Opus's $4 and $20 per million tokens. They keep the same warehouse and Genie share.
- **Upper bounds:** Tuned D is priced as untuned D, and G as D. Each is an upper bound if tuning cuts turns.
- **K:** K's knowledge text adds input tokens. This is not estimated yet, and prompt caching should keep it small.
- **Not counted:** Aura is not counted, because Neo4j bills it. Scoring extract spend falls under the S-10 extract cap.
- **At 157 questions:** The total is about $1,440.

**Fallback:** If the user's cap is below the estimate, the design runs a fixed budget B.
- **Scored questions:** B covers the scored runs only. The number of questions is B divided by about $8.70, the cost of 2 replicates on 7 arms and 2 models.
- **The record:** The file records the smallest gap that number detects. At B = $500, that is 57 questions and a detectable gap of about 0.13 at the 0.280 spread.
- **What is kept:** Tuned D against untuned D and against N keep the most runs, as the tuned arm D plan says.

## Tuned layer plan

**Gaps from B2:** Table 24 lists the same open knowledge items on both platforms. These are roles, teams, platforms, standards and 4 `warehouse_metadata` tables, and neither layer covers them. These items go to the shared knowledge, so both layers get them in the same change.

**Rules:**
- **Dev questions only:** Gaps are found on the dev questions only, never on scored or pool questions. The file records each gap, the fix for each layer, and the hours each fix took.
- **One budget:** D and N get the same tuning budget, as the fairness rule in the tuned arm D plan says.
- **Item 19:** Backlog item 19 waits for toq's ruling on whether a change to both layers' YAML counts as tuning.
- **Deploys:** The redeploy and every live call wait for "After B3".

**Fix 1:** Fix 1, the `uc_get_context` tool, is the first D fix. It is offline code on `op/b3-uc-context`. Its hours are in the board's fix 1 lines.

## Open for seq

- **The 8 tested gaps:** Are the family and the per-model Holm split right?
- **Spread and size:** Is 0.280 the right planning spread, or should the size use the pilot's 0.35?
- **W bias:** Is the W-selected pool's bias on the W gaps acceptable as a stated condition?
- **R arm:** Should R be scored on the whole pool, or only on the graph part?

## Tuned arm D plan

**Status:** Planning only, by plan rev 7 (`5ea03d39`, toq, olliz's go). The user chose "Send as a B3 proposal" in daz's dialog at about 16:35Z. Each of these needs the user's go, asked through daz: fix 1's tool code, the layer changes, every live call and the redeploy. No builder is briefed for this item until then.

**B2 evidence:** In B2's 228 headline runs, arm D took 32.5 s more per run than arm N. daz split the gap from the raw logs, per tool against N's matching tools:

| Part | D | N | Note |
|---|---|---|---|
| Model time | 50.3 s | 34.1 s | 7.5 turns at 6.7 s against 5.8 turns at 5.9 s |
| Genie | 8.6 s | none | 0.32 calls a run at 27 s each, slowest 62 s. All 24 runs with a Genie call were fully right |
| `describe_table` | 6.5 s | 3.4 s | 4.2 calls against 2.8 |
| `uc_*` functions | 5.6 s | 0.4 s | `uc_check_policy` 2.7 s a call against 0.56 s for `check_policy`. `uc_trace_supply_exposure` 13 s a call |
| `run_sql` | 10.4 s | 9.4 s | D is faster per call, 1.9 s against 2.6 s, so the SQL is not the cause |

The parts sum to about 34 s, because N's own `get_context` and `check_policy` time offsets them. The biggest part is model time from extra turns, so fewer turns is the main lever. The lead reruns daz's timing script, `semantic-pharma-b3-scratch/tool_time.py`, on the archived B2 records to confirm these numbers before the pre-registration fixes them.

**Candidate fixes, in order of the time each can save:**

1. **UC context tool:** An arm D tool like N's `get_context`. It returns comments, tags, metric views and join paths in one call, to cut turns and `describe_table` calls. The tool code is an offline build. Its brief and size estimate go to the user through daz first.
2. **Genie tuning:** Instructions, example SQL and trusted assets. The other option is metric views in place of Genie for simple metrics.
3. **Precomputed tables:** Policy and lineage tables in place of the slow `uc_*` functions.
4. **The GQ22 outlier:** A look at the GQ22 run of 689.5 s, where no single tool call took over 62 s. The lead does this offline from the B2 raw log, and the result goes in `docs/b3/b2-diagnosis.md`.

**Warehouse:** A serverless or warmed warehouse is an infrastructure change, not layer tuning. If the design uses one, every SQL arm runs on the same warehouse setup. The report shows the warehouse change apart from the layer change. It is a live step after B3, with its own cost estimate.

**Fairness:** D and N get the same tuning budget, recorded as hours plus a list of changes, as the tuned layer plan item says. The pre-registration fixes this before any scored run. Tuning uses only the dev questions, never scored or pool questions. Fixes 2 and 3 build example SQL and precomputed tables, which can encode answers. So the pool's text-similarity check runs against the dev questions too, and seq reviews each fix's example SQL and tables for overlap with the pool.

**Arms and comparisons:** The B3 batch adds an untuned D arm on the same B3 pool, with the B2 layer as deployed. The pre-registered paired gaps are tuned D against untuned D, N and W, all within the B3 batch. B2's D numbers appear only as descriptive context, because B2 ran other questions. Context and cost metrics 1, 2 and 7 apply to tuned D as well, so a turn saving that costs tokens shows up.

**Power and size:** The untuned D arm is one more arm in the run count. With the knowledge-only arm, the two layer-only arms, tuned D and untuned D, each model runs on 7 arms. The power estimate counts all 7 for each model. If the cost passes the user's cap, the fixed-budget fallback keeps tuned D against untuned D and tuned D against N as the comparisons with the most runs, because they are what this plan tests.
