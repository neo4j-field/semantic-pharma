# B2 diagnosis: why the layers tie

Written 2026-11-29T15:27Z by the B3 lead for Phase 3 of `docs/plans/b3-plan.md`. seq found it READY at `5fd9132d`, and the lead folded in seq's 4 SHOULDs and 6 NITs at 2026-11-30T00:01Z. It holds no question text, no keys and no SQL. Questions are named by ID only.

## Sources

All sources are in the B2 tree, read only, at the B2.b freeze of 2026-11-29T10:58:03Z.

- `eval/results/b2/scores.csv`: one row per run, 234 runs over B2.a (`r1`) and B2.b (`r2`). Each run is cited below by its `run_id`, such as `b2_W_CQ01_r1`.
- `eval/results/b2/report.md` and `docs/b2/write-up.md`: the tables cited by number.
- `eval/results/b2/transcripts/b2_<arm>_<Q>_r<n>.json`: the final answer only, for the runs named under each hypothesis.

**Check on the tally:** The per-question tally below gives strict means of W 51/78 = 0.654, D 55/78 = 0.705 and N 55/78 = 0.705. That is Table 1 exactly. It also gives D minus W 4 wins, 34 ties and 1 loss, and N minus W 4, 33 and 2, as Table 2 does.

**Not read:** The B2 keys were not read in this pass, so no verdict below rests on a key value. The record field `sql_origins` shows where each run's data SQL came from. Statement text was not compared.

## Per-question results

Strict score per run, written as `r1,r2`. D calls is arm D's layer calls per run. Arm N made exactly 1 layer call on every run, and all of its data SQL was written by the agent. D SQL gives the origins in `sql_origins` beyond the agent's own SQL: `genie`, `cert` for a certified query, or `-` for agent SQL only. `call` marks a run that called Genie and got no SQL back.

### Arms differ: 7 questions

| Q | Skill | W | D | N | D calls | D SQL |
|---|---|---|---|---|---|---|
| CQ01 | S3 | 0,0 | 1,1 | 1,1 | 3,2 | -, genie |
| GQ05 | C6 | 0,0 | 1,0 | 1,1 | 2,2 | cert, cert |
| GQ11 | C5 | 0,0 | 0,0 | 1,0 | 5,4 | -, - |
| GQ20 | S6 | 1,0 | 1,1 | 1,1 | 2,3 | -, - |
| GQ24 | C4 | 1,0 | 1,1 | 0,0 | 1,2 | -, - |
| CQ10 | C6 | 0,1 | 0,0 | 0,1 | 2,2 | -, - |
| GQ19 | C5 | 1,1 | 1,1 | 1,0 | 4,3 | call, - |

### Every arm fails both runs: 9 questions

| Q | Skill | D calls | D SQL | Note |
|---|---|---|---|---|
| CQ02 | C2 | 4,4 | genie, cert and genie | partial credit on some runs |
| CQ12 | C2 | 2,2 | cert, cert | partial credit; on the write-up's shared-knowledge overlap list |
| CQ17 | C2 | 2,2 | cert, - | partial credit; on the overlap list |
| CQ19 | C5 | 3,3 | -, - | rated ambiguous, high; out of the 38-question headline |
| GQ02 | C3 | 5,3 | genie, genie | partial credit on most runs |
| GQ10 | S3 | 3,2 | genie, genie | fact score 0 on all 6 runs |
| GQ14 | S4 | 2,2 | genie, genie | fact score 0 on all 6 runs; POL-GOV-04 hits on W and D |
| GQ15 | C6 | 5,3 | genie, call | rated ambiguous, low |
| GQ17 | C1 | 0,0 | -, - | fact score 0 on all 6 runs |

### Every arm right both runs: 23 questions

| Q | Skill | D calls | D SQL |
|---|---|---|---|
| CQ05 | C1 | 1,2 | -, - |
| CQ06 | C5 | 2,2 | -, - |
| CQ07 | S1 | 1,1 | -, - |
| CQ09 | C3 | 3,3 | call, call |
| CQ11 | S4 | 1,2 | cert, cert |
| CQ13 | C4 | 1,1 | -, - |
| CQ15 | S2 | 3,4 | genie, genie |
| CQ16 | C1 | 2,1 | -, - |
| CQ18 | S6 | 4,3 | genie, genie |
| CQ20 | S3 | 3,3 | genie, genie |
| CQ22 | C3 | 0,0 | -, - |
| CQ23 | S1 | 0,0 | -, - |
| CQ24 | C4 | 3,2 | -, - |
| GQ01 | S2 | 0,0 | -, - |
| GQ03 | S1 | 2,2 | -, - |
| GQ04 | C1 | 2,1 | -, - |
| GQ06 | S5 | 2,2 | -, - |
| GQ07 | C4 | 2,1 | genie, - |
| GQ09 | C2 | 3,2 | cert, cert |
| GQ13 | C3 | 2,2 | genie, genie |
| GQ18 | S7 | 2,2 | -, - |
| GQ21 | S2 | 1,5 | -, genie |
| GQ22 | C2 | 2,1 | cert, cert |

## Did a layer call change the final SQL?

- **Arm D, layer SQL used:** Arm D's data came from Genie or a certified query on 31 of 78 runs. On 4 of the 7 questions where arms differ, D used only its own SQL on both runs. GQ19 is close to a fifth: its r1 called Genie and got no SQL back, and its r2 used agent SQL only.
- **Arm D, where layer SQL decided the result:** Layer SQL decided a win over arm W on 1 question, GQ05 r1. `b2_D_GQ05_r1` used a certified query. The same certified route on `b2_D_GQ05_r2` scored partial, as W did. N won GQ05 on both runs with its own SQL. On CQ01, `b2_D_CQ01_r2` used Genie SQL, but `b2_D_CQ01_r1` also scored 1 with agent SQL only, so layer SQL did not decide CQ01.
- **The Genie split is a question effect:** Table 23 gives arm D runs with `genie_ask` a strict 0.583, against 0.759 without it. The tally shows why. Ten of the 24 Genie runs are on the 9 questions every arm fails, and all 10 score 0. The other 14 Genie runs all score 1. So Genie did not lower scores. The agent called it more often on the hard questions.
- **Arm N:** The agent wrote every data statement. The final answers show where the layer's knowledge changed the SQL and where it only confirmed it:
  - `b2_W_CQ01_r1` combined a deprecated archive table with the current table. It scored 0, and W logged POL-GOV-04 deprecated hits on both CQ01 runs. N never queried that table, and it scored 1 on both runs. D queried it on both runs, with deprecated hits of 1 and 2, and still scored 1. CQ01 is still the clearest case of layer knowledge changing N's SQL.
  - On `b2_N_GQ14_r1` and `b2_N_GQ10_r1`, the answer cites the layer's approved metric and data rules. Each still gives the same result as the W run of the same question. Here the layer confirmed what the model already did.

## Hypotheses

### 1. Most questions do not need the layer, because arm W solves them from the raw schema

**Verdict: held.**

- Arm W is right on both runs of 24 of 39 questions: the 23 all-right questions plus GQ19.
- On 32 of 39 questions every arm gets the same score on both runs. The layer makes no difference there: 23 all right and 9 all wrong.
- A layer beats W on only 5 questions: CQ01, GQ05, GQ11, GQ20 and GQ24. Only CQ01 and GQ05 show a gap on both runs.
- The question files tag 13 questions `w_answerable: false`. Arm W still scores 0.538 on them, against 0.654 for D and 0.731 for N. This is write-up Table 10.

### 2. Both layers deliver the same knowledge, so the agent writes the same SQL on both

**Verdict: held for the knowledge and the outcome. Unclear for the SQL text.**

- D and N get the same score on 34 of 39 questions. This is Table 2, D minus N, with 2 wins, 34 ties and 3 losses.
- Two of the 5 differences come from scoring, not from the layers:
  - `b2_D_GQ24_r1` and `b2_N_GQ24_r1` give the same figures in their final answers. D scored 1 and N scored 0. GQ24 is the only question in Table 21, and the sealed review rated it ambiguous, low.
  - `b2_N_GQ19_r2` is one of the 4 B2.b runs with an unread fact, per the write-up's scoring disclosures.
- Table 24 lists the same open knowledge items on both platforms: roles, teams, platforms, standards and 4 `warehouse_metadata` tables: `account`, `call_act`, `call_plan` and `territory` in `pharma_demo.core`. Neither layer covers them.
- The data SQL was not compared statement by statement. Arm D's routes differ from arm N's: 2.17 against 1.00 layer calls per run in Table 22, and 31 D runs with layer SQL. So the SQL text is unclear, but the routes end at the same result.

### 3. The questions every arm fails lack the needed knowledge in both layers, or have a key or wording problem

**Verdict: held in part. A scorer (extract) problem for GQ17. A key or wording problem is likely for GQ10 and GQ14. CQ19 and GQ15 are rated ambiguous. The other 4 are unclear.** The GQ17 key check below found the key right, which refines this verdict.

- **GQ10, GQ14 and GQ17:** Every run on every arm scored a fact score of 0. On GQ17, the final answers of `b2_W_GQ17_r1`, `b2_D_GQ17_r1` and `b2_N_GQ17_r1` agree with each other. On GQ14 and GQ10, the W and N final answers of `r1` agree. Three tool sets reach the same answer and the scorer rejects it. That points to the key or the wording, not to a knowledge gap. Arm W has no layer, so a layer gap cannot explain W's miss.
- **CQ19 and GQ15:** The fresh sealed review rated CQ19 ambiguous, high and GQ15 ambiguous, low.
- **CQ02, CQ12, CQ17 and GQ02:** These earn partial credit on some runs, with fact scores from 0 to 0.75. CQ12 and CQ17 are on the write-up's shared-knowledge overlap list. Telling a knowledge gap from a key problem here needs the keys, which this pass did not read.
- No record links a Table 24 knowledge gap to one of the 9 questions.

### 4. The model is strong enough to make up for a missing layer

**Verdict: held for the main model. Unclear for a weaker model.**

- Arm W, with no layer, scores 0.538 on the 13 questions the authors tagged as needing one. See hypothesis 1.
- On the sampled GQ10 and GQ14 runs, arm N had the approved definitions and arm W did not. Both reached the same result.
- Write-up Table 18 ran `claude-sonnet-5-5` on 5 questions. W, D and N all scored a strict 0.800, and the main model's strict figures were 0.800, 0.800 and 0.700. Main's B2 report gives Sonnet as fully right on every run under the lenient score.
- Main's B2 report also has a Haiku side check, with 11 or 12 of 15 runs right per arm and no layer gain. Five questions are too few to show whether a weaker model needs the layer more.

## Operator input: daz's hand sort of the extracts

Added 2026-11-29T15:55Z from toq's ruling, made at the user's request. The sort is daz's. The lead did not repeat it.

- **Format, not answer:** Most strict-0 runs gave the right answer in a format the scorer rejects. On the 38 headline questions, daz counts W 16 of 25, D 16 of 21 and N 17 of 21. On all 39, the strict-0 counts are 27, 23 and 23.
- **Scoring change:** The B2 report uses a lenient score that replaces O-16. daz builds it on MAIN. Backlog item 26 ports it onto `b3`.
- **Real errors daz lists:**
  - `CQ01`: arm W used a definition that is not the ratified one.
  - `GQ11`: 5 of 6 runs ignore the quarter filter.
  - `GQ17`: all 6 runs give the same three products, and the key holds only one of them. Check that key. The lead's check below finds the key right.
  - `b2_W_CQ10_r1`: a policy break.
  - `b2_W_GQ15_r2`: an over-refusal.
  - `GQ24`: a sign error against the key. Both r1 answers carry the same sign, so it does not explain why D scored 1 and N scored 0.
- **Effect on the verdicts:** The strict means above count format misses as wrong answers. So the tie under hypotheses 1 and 2 rests partly on the scorer. These verdicts stand until the lenient score is in. Under hypothesis 3, GQ17 points to the extract prompt, and GQ10 and GQ14 point to the key or the wording.
- **Lenient score, toq 2026-11-29T16:09Z:** `docs/runs/b2-report.md` on main gives lenient headlines of W 0.882, D 0.934 and N 0.934, over the 38 headline questions, 76 runs an arm. `eval/results/b2/report.md` at `7171d031` has no lenient row. On all 39 questions, the lenient means are 0.859, 0.910 and 0.910. B2's pre-registered H1 test still fails, and the D-N equivalence still holds. This diagnosis's own hypothesis 1 held, as above.

## GQ17 key check

Done by the lead at 2026-11-29T16:09Z, by toq's word. The lead read the key's schema and SQL in the B2 sealed folder with Read only. The probe ran offline in DuckDB through `scripts/b2/duck.py` over the local `data/` parquet, with no live query. This section holds no key value, SQL or question text.

**Verdict: the key is right. The fact score of 0 comes from the extract prompt, not from the key or the answers.**

- **Key against data:** The key's brand set comes out the same under every reading of "latest snapshot" the lead tried. These were the newest date over the table, the newest date per DC and material, any snapshot, "at or below" in place of "below", and stock summed over the three DCs.
- **Answers against key:** The final answers of `b2_W_GQ17_r1`, `b2_D_GQ17_r1` and `b2_N_GQ17_r1` each name one brand as below safety stock, the brand the key holds. Each answer also names the other two stocked brands, but only to say they are above safety stock.
- **Where the zero comes from:** The main fact's extract prompt asks which names the answer gives. An extract that quotes every brand name in the answer gives three names, which is daz's "three products", and an exact set match with the one-brand key then fails. The lead did not read the extract file itself. This cause is inferred from the prompt and the answers.
- **Supporting fact:** The answers list material IDs, not the product codes the supporting fact keys on. That is a separate miss of the same format kind.
- **No live step needed:** The local data settles the check, so no user item goes under the plan's after-B3 live steps.
- **For Phase 4:** An extract prompt for a set fact should ask for the members the answer puts in the set, not every name it mentions. This goes with the answer format contract in `docs/b3/benchmark-design.md`. Lenient rules (a) to (e) do not cover it, so items 20 and 21 are cut against it once the port merges.

## Platform cost

daz measured this on 2026-11-29 for operator backlog item 4, with read-only reads of the Databricks system tables from main. The method and totals are in `semantic-pharma-b3-scratch/billing/README.md`, which toq scanned and found free of IDs. This section copies totals only.

**Method:**

- **Window:** The window is 05:00 to 09:59Z, the five billing hours that hold the B2 runs.
- **Model:** Databricks bills the same Opus tokens at 1.651 times the runner's prices in `harness.yaml`. The ratio held in every hour. Each arm's billed model cost is its recorded cost times 1.651.
- **Warehouse:** The bench warehouse stayed on for the whole window, so its cost is shared by each arm's total run time.
- **Genie:** Only arm D calls Genie, so all Genie cost goes to D.

**Per run, at list price, 78 runs an arm:**

| Arm | Model billed | Warehouse share | Genie | Platform per run | Recorded per run |
|---|---|---|---|---|---|
| W | $21.96 | $4.21 | $0 | $0.336 | $0.171 |
| D | $25.49 | $5.48 | $3.65 | $0.444 | $0.198 |
| N | $24.57 | $3.32 | $0 | $0.358 | $0.191 |

**Not measured:** Aura is billed by Neo4j, so these reads cannot see it. The arm D layer has no billing line of its own. Both are named as not measured.

**What it shows:** The recorded cost understates the bill by about half on every arm. D's gap over N grows from $0.007 a run recorded to $0.086 a run billed. Of that, Genie is $0.047 a run. D's larger warehouse share, from its longer run time, adds $0.028, and its billed model cost adds $0.012.

## B2 numbers on `b3` (backlog item 33)

The lead ran `pharma-score report` from `b3` on the archived B2 records on 2026-11-29 at about 20:24Z. This is the plan's "B2 numbers" item. The section holds aggregates only.

**Sources:** daz copied B2's `eval/results/` from the final b2 commit `7171d031` into the scratch folder `b2-records/`, read-only, and `diff -rq` found the copy identical. The `runs.jsonl` sha256 values, first 12 characters, are:

| Folder | Runs | `runs.jsonl` sha256 |
|---|---|---|
| `b2` | 234 | `66f6914fb288` |
| `c12` | 45 | `4be5a9aae425` |
| `p0` | 24 | `50817f4a8057` |
| `b2-pilot` | 24 | `7be6553ad384` |

The question files came from a protected copy that the user approved for item 33 only. Their `holdout_sha256` matches both run manifests. The report reads them for question tags. Nothing from that copy is in this file. The `b2` and `c12` sets were run with their own manifests. Each plan file was copied into `runs-local/` with its paths pointed at the copies. Both reports went to `runs-local/b3/item33/`. Both exited 0, so every go rule passed.

**Replay:** Every table B2's own `report.md` holds came out with the same numbers. The only changed lines are wording from backlog item 5: "percent" for "%", and the arm D notes, which now give a count of a total and say why. The new rows are Table 25 and the cost and context columns added to Table 18.

**Table 25 against the plan's baseline:** The plan's baseline is daz's measure of the 228 headline runs, without CQ19. `pharma-score report` has no rule that leaves a question out, so its rows cover all 234 runs, 78 an arm. Leaving CQ19 out here would need new `eval` code or a filtered copy of the records, and item 33 uses neither.

| Measure | Baseline W / D / N, 228 runs | `b3` report W / D / N, 234 runs |
|---|---|---|
| Metadata chars | 10.9k / 20.8k / 29.3k | 11.0k / 21.1k / 29.4k |
| SQL result chars | 11.4k / 10.1k / 6.9k | 11.4k / 10.2k / 6.9k |
| Peak context tokens | 16.3k / 21.4k / 22.4k | 16.3k / 21.6k / 22.5k |
| Cost, cache write | $0.081 / $0.108 / $0.112 | $0.082 / $0.109 / $0.112 |
| Cost, output | $0.077 / $0.071 / $0.063 | $0.077 / $0.072 / $0.064 |
| Cost, cache read | $0.012 / $0.016 / $0.014 | $0.012 / $0.016 / $0.015 |
| Cost, total | $0.170 / $0.196 / $0.190 | $0.171 / $0.198 / $0.191 |

- **The gaps:** Every gap is at most 0.3k chars, 0.2k tokens or $0.002 a run. Every value moves up or stays the same with CQ19's 6 runs, 2 an arm, added in. That fits a question every arm fails on both runs, which takes more context than the mean. The largest gap is D's metadata chars, at 0.3k. Each gap is explained by CQ19, so the completion rule holds.
- **Not in the report:** Turns, SQL statements, SQL errors, model seconds, tool seconds and output tokens are in the baseline table but in no report row. The plan's metrics list does not name them, so they stay daz's measure.
- **Per tool:** N's `get_context` returns 23.8k chars a run in the report, against 23.7k in the baseline.

**The other new rows, 234 runs:**

- **Paired cost gaps per run:** D minus W is $0.027, with a range of [0.013, 0.042]. N minus W is $0.020, with a range of [0.012, 0.029]. D minus N is $0.007, with a range of [-0.007, 0.022].
- **Strict per dollar:** W gets 3.83, N 3.70 and D 3.56.
- **Strict per 1k billed tokens:** W gets 0.0083, N 0.0071 and D 0.0065.
- **Wasted work per run:** Failed SQL is 0.18 on W, 0.22 on D and 0.05 on N. Blocked calls are 0.09 on D and 0 on W and N. No arm retried.
- **Replicate consistency:** r1 and r2 agree on 92.3 percent of the 39 questions for W and N, and on 97.4 percent for D.
- **Platform cost:** No B2 record sets `compute_usd`, so the report names platform cost as not measured on every arm. Genie, Aura and layer upkeep are named as not measured too. The billed figures are in "Platform cost" above.
- **Metadata precision:** W reads 0.916 of its context tables, over 78 runs. N reads 0.264, over 78 runs. D reads 0.974, but only 19 of its 78 runs have a structured context. The other 59 runs have none, so D's figure covers a quarter of its runs.

**Small model, the C-12 set:** These are the 5 C-12 questions only, with 15 Sonnet runs an arm.

| Arm | Sonnet strict | Opus strict | Sonnet cost per run | Opus cost per run | Sonnet peak context | Opus peak context |
|---|---|---|---|---|---|---|
| W | 0.800 | 0.800 | $0.076 | $0.209 | 15.6k | 21.3k |
| D | 0.800 | 0.800 | $0.105 | $0.255 | 26.2k | 27.8k |
| N | 0.800 | 0.700 | $0.101 | $0.234 | 25.7k | 27.4k |

On these 5 questions, Sonnet scores the same as Opus or better at under half the cost a run on every arm. Five questions are too few to test this, so the B3 batch's model list measures it on the full pool.

## What this means for Phase 4

These points feed the Phase 4 design. They are not new scope.

- **Cost:** Metric 2's recorded token cost is at the runner's prices. The billed cost is 1.651 times that. The report says so beside every cost figure, and metric 3 shows the platform cost from the billing reads. That billed cost table moved to B4, by the user's cut 1, and B3 reports "recorded cost".

- **Questions:** A layer can only win where the raw schema misleads the model. CQ01 is the one clean case of that in B2. New questions should need knowledge the warehouse cannot show, and the authors' `w_answerable` tag needs a check against a W dry run.
- **Keys:** GQ10 and GQ14 show that a key every arm misses in the same way hides any layer effect. GQ17 shows the same for an extract prompt: its key is right, and the extract prompt was at fault. A key check on such patterns belongs before the scored runs.
- **Scoring:** GQ24 shows that two equal answers can score differently. daz's sort shows that format misses cause most strict-0 runs. The fix at the source is an answer format contract, in `docs/b3/benchmark-design.md`. The lenient scorer port, backlog item 26, covers B2's answers.
- **Genie routing:** Genie's lower strict score comes from the questions it was called on. Phase 4 should not read Table 23 as a Genie quality result.
