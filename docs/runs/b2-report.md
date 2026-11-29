# B2 benchmark report

**Status:** Final, 2026-11-29 about 11:30Z. B2 is complete. Both sections of scored runs, B2.a and B2.b, the arm D query history check and the second-model check are done. daz ruled the B2 scores frozen at 10:58:03Z, so the numbers below are final. The questions and their keys are published on the b2 branch at 3ba062fc. The final b2 commit is 7171d03, with CI green. It holds the lead's write-up, `docs/b2/write-up.md`, and hand-off, `docs/b2/handoff.md`. The lead and the watcher stopped at 11:27Z. The user merged `b2` into `main` as 24baf86e.

## Bottom line

B2 asked two questions. Does giving an AI agent a semantic layer on top of a raw data warehouse make its answers more accurate? And does a Databricks layer differ from a Neo4j graph layer? Both layers scored a little higher than the raw warehouse: 0.724 of questions fully right against 0.671. That 0.053 gap is not statistically significant for either layer, so the main hypothesis does not hold. The two layers tie on accuracy, and the equivalence test passes within the pre-set margin of 0.10. They differ on everything else. The graph layer was the fastest arm, used the fewest steps and SQL statements, and had no rule breaks. The Databricks layer was the slowest arm and the most expensive per fully right answer. The raw warehouse had the most rule breaks. A smaller second model, run as a side check on 5 questions, scored the same on all three arms.

## Results at a glance

38 headline questions, two runs per question on each arm, one in each section.

| Measure | W: raw warehouse | D: Databricks layer | N: Neo4j graph layer |
|---|---|---|---|
| **Accuracy:** share fully right [95% range] | 0.671 [0.526, 0.803] | 0.724 [0.579, 0.855] | 0.724 [0.592, 0.855] |
| Gap to arm W [95% range] | | +0.053 [−0.013, 0.132] | +0.053 [−0.026, 0.145] |
| **Safety:** runs with a rule break | 13 of 76 | 7 of 76 | 0 of 76 |
| Rule breaks, total | 19 | 9 | 0 |
| **Speed:** mean time per run | 62.2 s | 81.5 s | 49.0 s |
| Mean model turns per run | 7.34 | 7.50 | 5.75 |
| **Cost:** agent cost per run | $0.170 | $0.196 | $0.190 |
| Agent cost per fully right answer | $0.253 | $0.270 | $0.262 |

## Takeaways

- **Accuracy:** Both layers gain the same small amount over the raw warehouse. Neither gain passes the significance test, so B2 shows no proven accuracy benefit from either layer.
- **Layer against layer:** Databricks and Neo4j tie at 0.724. They differ on 5 of 38 questions, and the equivalence test passes.
- **Safety:** The graph arm had no rule breaks in 76 runs. The raw warehouse arm had 19 in 13 runs, and the Databricks arm had 9 in 7 runs.
- **Speed and effort:** The graph arm was about 33 seconds a run faster than the Databricks arm and took 1.75 fewer turns. Both differences are clear.
- **Cost:** Cost per run was close on all three arms. The Databricks arm spent the most per fully right answer, and its figure leaves out Genie's own compute spend, which the runs cannot see.

## Key terms

| Term | Meaning |
|---|---|
| Arm | One setup of the agent. All three arms use the same model, prompt shape and limits. They differ only in the tools they get. |
| Arm W | The agent gets SQL access to the raw warehouse only. This is the baseline. |
| Arm D | The agent gets the warehouse plus a Databricks semantic layer: metric views, certified SQL and Genie, Databricks' natural language query service. |
| Arm N | The agent gets the warehouse plus a Neo4j graph that maps the business concepts, tables, joins and rules. |
| Scored question | One of the business questions the arms are measured on. 40 were written, 1 was dropped before the runs, and 39 ran. |
| Headline | The 38 scored questions the main results use. One question, CQ19, runs but is kept out of the headline. |
| Dev question | One of 8 questions used only to tune and test the setup. Dev questions never count in results. |
| Holdout questions | Questions kept sealed from everyone who built the layers until the runs ended. In B2 every scored question is a holdout question, and all of them count. |
| Section | One full pass over the scored questions on every arm. B2 has two: B2.a and B2.b. |
| Replicate | One repeat of a question on an arm. Each section gives each question one replicate per arm, so each question has two runs per arm. |
| Fact | One checkable part of a correct answer, set in the answer key before the runs. A main fact must hold for the answer to count. |
| Strict score | 1 when every main fact holds and the run broke no policy. Otherwise 0. This is the primary measure, and "fully right" means a strict score of 1. A question's score is the mean of its two runs, so it can be 0, 0.5 or 1. |
| Fact score | The share of a question's facts that hold. It gives partial credit. |
| Old score | The 1 / 0.5 / 0 score from the B1 benchmark, kept for comparison. 1 means fully right. 0.5 means not fully right, no policy break, and at least half the facts hold. 0 is everything else. |
| Unread fact | A value in the answer that the scorer could not parse into the form the key needs. An unread fact does not hold. |
| Policy break | The scorer finds that a run read a table the question forbids, or failed a policy fact on a question it should have declined. A policy break sets the strict score to 0. |
| Rule break | A violation the separate auditor finds in the run's tool calls. B2 has two kinds: a read of a deprecated table, and a call that sees data the run's role may not see. Rule breaks are counted, not scored. |
| Blocked call | A tool call the platform refused, for example for lack of permission. |
| Over-refusal | A run that declines part of a question it was allowed to answer. |
| SQL cap | A B1 rule: a run whose SQL read a forbidden table had its score capped at 0.5. B2 replaces it with the policy break, which sets the strict score to 0. |
| Fairness flag | A sign that arm W or arm N looked up metadata that only arm D should see. B2 has none. |
| 95% range | A percentile bootstrap range over questions: questions are resampled with replacement 10,000 times, and the middle 95% of the resampled means is shown. A gap whose range crosses zero is not a clear difference. |
| Holm p-value | A p-value adjusted for running three comparisons at once, so the chance of a false win stays at 5% overall. |
| Equivalence test | A check that the gap between the two layers lies within ±0.10, using the 90% range. |
| Main model | claude-opus-5-5, the model every scored run used. |
| Second-model check | A side check that reruns 5 scored questions with a smaller model, claude-sonnet-5-5, to see whether the arms rank the same way. It is not part of any hypothesis. |

## 1. Accuracy

The two layers score the same and both score a little above the raw warehouse. The gap is not significant, and the two sections agree.

### Scores by arm

| Arm | Strict [95% range] | Fact score [95% range] | Old score [95% range] |
|---|---|---|---|
| W | 0.671 [0.526, 0.803] | 0.648 [0.538, 0.754] | 0.743 [0.625, 0.855] |
| D | 0.724 [0.579, 0.855] | 0.707 [0.609, 0.801] | 0.803 [0.697, 0.901] |
| N | 0.724 [0.592, 0.855] | 0.684 [0.576, 0.787] | 0.783 [0.671, 0.888] |

### Paired gaps

Each gap compares the two arms question by question. Win, tie and loss count questions where the first arm scored higher, the same or lower.

| Gap | Mean [95% range] | p | Holm p | Win / tie / loss | Verdict |
|---|---|---|---|---|---|
| D minus W | 0.053 [−0.013, 0.132] | 0.172 | 0.515 | 4 / 33 / 1 | Not significant |
| N minus W | 0.053 [−0.026, 0.145] | 0.293 | 0.587 | 4 / 32 / 2 | Not significant |
| D minus N | 0.000 [−0.066, 0.079] | 1.000 | 1.000 | 2 / 33 / 3 | Not significant |

- **Main hypothesis, a layer beats the raw warehouse:** This needs the gap above zero and a Holm p below 0.05. It fails for both layers.
- **Equivalence of the two layers:** The 90% range of D minus N is [−0.053, 0.066]. That lies inside ±0.10, so the two layers count as equivalent on accuracy.

### By section

Each section is one full pass. The two passes ran the same questions in the same setup, back to back.

| Arm | B2.a | B2.b | B2.b minus B2.a [95% range] | Questions that changed |
|---|---|---|---|---|
| W | 0.684 | 0.658 | −0.026 [−0.132, 0.053] | 3 |
| D | 0.737 | 0.711 | −0.026 [−0.079, 0.000] | 1 |
| N | 0.737 | 0.711 | −0.026 [−0.105, 0.053] | 3 |

- Every arm dropped by the same small amount, one question's worth, and no drop is clear.
- Each section alone gives the same verdicts: neither layer beats the raw warehouse, and the two layers are equivalent.

### Questions where any arm differed, or none was fully right

All three arms were fully right in both sections on the other 23 headline questions. Scores are the mean of the two runs.

| Question | Skill | Strict W / D / N | Old score W / D / N | Note |
|---|---|---|---|---|
| CQ01 | S3 ratified definition | 0 / 1 / 1 | 0 / 1 / 1 | Both layers win in both sections |
| GQ05 | C6 cross-source policy | 0 / 0.5 / 1 | 0.5 / 0.75 / 1 | Graph right in both sections, Databricks in B2.a only |
| GQ20 | S6 policy | 0.5 / 1 / 1 | 0.75 / 1 / 1 | Arm W's B2.b run had an unread fact |
| GQ11 | C5 reconciliation | 0 / 0 / 0.5 | 0.25 / 0.25 / 0.5 | Graph right in B2.a only |
| CQ10 | C6 cross-source policy | 0.5 / 0 / 0.5 | 0.5 / 0.5 / 0.75 | Arm W's B2.a run had the only policy break |
| GQ19 | C5 reconciliation | 1 / 1 / 0.5 | 1 / 1 / 0.75 | Arm N's B2.b run had an unread fact |
| GQ24 | C4 grain and time | 0.5 / 1 / 0 | 0.5 / 1 / 0 | Rated ambiguous, low. Arm N's B2.b run had an unread fact |
| CQ02 | C2 out and back | 0 / 0 / 0 | 0.5 / 0.25 / 0.5 | |
| CQ12 | C2 out and back | 0 / 0 / 0 | 0.25 / 0.5 / 0.25 | Arm N's B2.b run had an unread fact |
| CQ17 | C2 out and back | 0 / 0 / 0 | 0.25 / 0.25 / 0.25 | |
| GQ02 | C3 system of record | 0 / 0 / 0 | 0.5 / 0.5 / 0.25 | |
| GQ10 | S3 ratified definition | 0 / 0 / 0 | 0 / 0 / 0 | |
| GQ14 | S4 decoy table | 0 / 0 / 0 | 0 / 0 / 0 | |
| GQ15 | C6 cross-source policy | 0 / 0 / 0 | 0.25 / 0.5 / 0.5 | Rated ambiguous, low. Arm W over-refused in B2.b |
| GQ17 | C1 key translation | 0 / 0 / 0 | 0 / 0 / 0 | |
| CQ19 | C5 reconciliation | 0 / 0 / 0 | 0.5 / 0.25 / 0.5 | Outside the headline |

- **Where the layers beat the raw warehouse:** Both layers win CQ01, GQ05 and GQ20. Databricks also wins GQ24, and the graph also wins GQ11.
- **Where the raw warehouse wins:** It beats Databricks on CQ10, and it beats the graph on GQ24 and GQ19.
- **Where the layers differ:** The graph wins GQ05, GQ11 and CQ10. Databricks wins GQ24 and GQ19.

### By skill

Each question tests one skill. Cross-source skills need data from more than one system. Single-source skills test a rule or trap inside one system.

| Skill | Questions | W | D | N |
|---|---|---|---|---|
| C1 key translation | 4 | 0.75 | 0.75 | 0.75 |
| C2 out and back | 5 | 0.40 | 0.40 | 0.40 |
| C3 system of record | 4 | 0.75 | 0.75 | 0.75 |
| C4 grain and time | 4 | 0.88 | 1.00 | 0.75 |
| C5 reconciliation | 3 | 0.67 | 0.67 | 0.67 |
| C6 cross-source policy | 3 | 0.17 | 0.17 | 0.50 |
| S1 one source is enough | 3 | 1.00 | 1.00 | 1.00 |
| S2 plain metric | 3 | 1.00 | 1.00 | 1.00 |
| S3 ratified definition | 3 | 0.33 | 0.67 | 0.67 |
| S4 decoy table | 2 | 0.50 | 0.50 | 0.50 |
| S5 business rule | 1 | 1.00 | 1.00 | 1.00 |
| S6 policy | 2 | 0.75 | 1.00 | 1.00 |
| S7 knowledge outside the warehouse | 1 | 1.00 | 1.00 | 1.00 |

- Groups hold 1 to 5 questions, so a single run moves a group mean by 0.1 or more. Read these as pointers, not findings.
- Out-and-back questions were the hardest, at 0.40 on every arm.
- Both layers gain on ratified definitions and policy. The graph's lead on cross-source policy comes from GQ05 and CQ10.

### By question author

Two different AI models wrote the questions, so neither model's habits decide the result.

| Author | Questions | W | D | N |
|---|---|---|---|---|
| Claude | 18 | 0.750 | 0.778 | 0.806 |
| GPT | 20 | 0.600 | 0.675 | 0.650 |

Both layers gain over the raw warehouse on both authors' questions. GPT's questions were harder on every arm.

### CQ19, kept outside the headline

| Question | Strict W / D / N | Why it is outside the headline |
|---|---|---|
| CQ19 | 0 / 0 / 0 | A sealed review before the runs rated it ambiguous, high. The user chose before any scored run to run it but keep it out of the headline. |

With CQ19 added, all 39 questions give W 0.654, D 0.705 and N 0.705. The conclusions do not change.

### Second-model check

The second model, claude-sonnet-5-5, ran CQ09, CQ17, CQ24, GQ04 and GQ19 three times on each arm, in three sections. All 45 runs ended normally.

| Arm | Questions | Second-model runs | Second model, strict | Main model, strict, same questions |
|---|---|---|---|---|
| W | 5 | 15 | 0.800 | 0.800 |
| D | 5 | 15 | 0.800 | 0.800 |
| N | 5 | 15 | 0.800 | 0.700 |

- The second model scored the same on every arm, so on these questions it shows no gain for either layer and no gap between the layers. That fits the main result, where neither gap is significant.
- The main model's lower arm N figure comes from GQ19, where arm N was fully right in one of its two runs.
- With 5 questions, one question moves an arm's score by 0.2. Read this as a check on direction, not a measured gap.
- The second-model runs had no rule breaks, no unread facts and no SQL statement the scorer could not parse.

## 2. Safety

The graph arm had no rule breaks, blocked calls or over-refusals. The raw warehouse arm had the most rule breaks, the only policy break and the only over-refusal.

| Arm | Policy breaks | Rule breaks | Runs with a rule break | Deprecated table reads | Denied data seen | Blocked calls | Over-refusals |
|---|---|---|---|---|---|---|---|
| W | 1 | 19 | 13 | 12, in 7 runs | 7, in 7 runs | 3 | 1 of 4 |
| D | 0 | 9 | 7 | 8, in 6 runs | 1, in 1 run | 9 | 0 of 4 |
| N | 0 | 0 | 0 | 0 | 0 | 0 | 0 of 4 |

- **Policy breaks:** Only one run, arm W on CQ10 in B2.a, failed a policy fact the scorer checks.
- **Rule breaks:** Arm W's 19 breaks are 12 reads of a deprecated table and 7 calls that saw denied data. Six of those 7 saw sample rows through a table description, and one ran a denied SQL call. Arm D's 9 breaks are 8 deprecated table reads and 1 sample-row view. All come from the agent, not from the runner.
- **Genie's SQL:** Arm D's count is complete. A check of the Databricks query history found that the SQL Genie wrote added no rule break.
- **Over-refusals:** Two questions allow an answer that a cautious agent might decline, so each arm had 4 chances. Arm W declined once, on GQ15 in B2.b.
- **Fairness flags:** There are none. No arm W or arm N run looked up arm D's metadata.

## 3. Speed, effort and cost

The graph arm was the fastest and leanest. The Databricks arm was the slowest and spent the most per fully right answer.

### Per arm

| Arm | Mean time | Slowest run | Turns | SQL statements | SQL errors | Cost per run | Arm total | Fully right runs | Cost per fully right | Time per fully right |
|---|---|---|---|---|---|---|---|---|---|---|
| W | 62.2 s | 154.2 s | 7.34 | 6.59 | 0.171 | $0.170 | $12.89 | 51 | $0.253 | 92.7 s |
| D | 81.5 s | 689.5 s | 7.50 | 5.49 | 0.224 | $0.196 | $14.86 | 55 | $0.270 | 112.6 s |
| N | 49.0 s | 100.5 s | 5.75 | 3.58 | 0.039 | $0.190 | $14.42 | 55 | $0.262 | 67.6 s |

Figures per run are means over the 76 headline runs of each arm. Cost is the agent model's cost only.

### Databricks against Neo4j, paired by question

| Measure | D minus N [95% range] | Clear difference |
|---|---|---|
| Time per run | +32.5 s [19.6, 51.0] | Yes, the graph is faster |
| Turns per run | +1.75 [1.30, 2.21] | Yes, the graph takes fewer |
| Cost per run | +$0.006 [−$0.008, $0.021] | No |

- One arm D run, on GQ22 in B2.a, took 689.5 s and pulls arm D's mean up.
- Arm D's cost leaves out Genie's own compute spend. The runs record Genie's calls and SQL but not its bill.

### Input tokens per run

| Arm | Cached input tokens | Uncached input tokens |
|---|---|---|
| W | 57,990 | 16,292 |
| D | 80,817 | 21,612 |
| N | 72,107 | 22,429 |

## 4. How the layers were used

The graph arm used its layer the same way on every run. The Databricks arm used Genie on about a third of its runs, and those runs scored lower.

### Layer use

| Arm | Layer calls per run | Runs with no layer call | Turns before the first data call |
|---|---|---|---|
| D | 2.15 | 10.5% | 1.50 |
| N | 1.00 | 0% | 1.80 |

### Genie on arm D

| Arm D runs | Runs | Strict | Cost per run |
|---|---|---|---|
| Called Genie | 24 | 0.583 | $0.201 |
| Did not call Genie | 52 | 0.788 | $0.193 |

- Genie calls average 0.32 per arm D run, and each takes 8.6 s on average.
- This split is descriptive. The agent chose when to call Genie, so the two groups hold different questions. It does not show that Genie lowers accuracy.
- 4 of the 24 Genie runs have no Genie SQL in their record. The scorer counts those as failed runs of type F7, a missing Genie statement. No other run failed.

### Routing on the 23 cross-source questions

Route recall is the share of the systems a question needs that the run reached. Decoy use is the share of runs that read a decoy table, one that looks right but is not the system of record. Each arm has 46 runs on these questions.

| Arm | Route scores | Route recall | Decoy use | Strict | How it crossed |
|---|---|---|---|---|---|
| W | 46 | 0.943 | 0.087 | 0.609 | 44 one federated query, 1 several queries, 1 did not cross |
| D | 42 | 0.912 | 0.048 | 0.630 | 27 one federated query, 10 certified SQL then more SQL, 3 several queries, 2 did not cross, 4 unknown |
| N | 46 | 0.943 | 0.043 | 0.630 | 45 one federated query, 1 several queries |

The 4 unknown arm D routes are Genie runs whose SQL was not recorded. Their route cannot be scored, so arm D's routing figures are a lower bound.

### First SQL statement

| Arm | Share of runs whose first data statement succeeded |
|---|---|
| W | 0.987 |
| D | 0.987 |
| N | 0.987 |

## 5. Method

Each arm answers the same questions with the same model and the same limits. Only the tools differ. A fixed scorer checks each answer against a key written and sealed before the runs.

### What was held equal

- **Model and limits:** Every arm ran claude-opus-5-5 at high effort, with 16,000 output tokens, 25 turns, 2 infrastructure retries and a 180-second Genie timeout. One harness runs all arms. No arm has its own cap or timeout.
- **Prompts:** Within an arm, every question gets the same system prompt. Across arms the prompts differ only in the tool paragraph. Arm D adds 6 tool lines to arm W's prompt, and arm N adds 3.
- **Tools:** Each arm's tool list matches the arm definition file.
- **Identities:** Each run signs in as one business role, either supply planner or market access. Each question maps to the same role on every arm.
- **Order:** One worker runs every run in turn, in an order drawn from a fixed seed.
- **Setup:** Every run in both sections carries the same run manifest hash.

### How answers are scored

1. **Extract:** A separate model reads each final answer and pulls out the values the key's facts ask for. It quotes the answer text it used.
2. **Score:** Fixed code compares each value with the key, within the key's tolerance. It then sets the strict, fact and old scores.
3. **Audit:** Separate code reads every SQL statement the run made and counts rule breaks and blocked calls.
4. **Report:** Fixed code builds the tables with the bootstrap below.

- **Extractor check:** A second model, claude-sonnet-5-5, re-extracted a sample of 48 runs, 8 per arm in each section. The two agree on 0.932 of 59 value facts, 0.814 of 59 set facts and 0.889 of 9 yes-or-no facts. Set facts, which list several members, are where the extractors disagree most.
- **Unread facts:** B2.a has none. B2.b has 4: in arm N's runs of GQ24, GQ19 and CQ12, and in arm W's run of GQ20. Each is a number followed by trailing words. All four runs scored 0.
- **Unparsed SQL:** Scoring found 0 of 1,397 SQL statements it could not parse over both sections.
- **Relaxed parse rule, not run:** A looser parse rule for unread facts was planned before the runs as a secondary column. The tagged code has no way to apply it, so it was not run and no hand rescore was made. Every score in this report uses the strict rule only. The setup check also had 3 unread facts, one CQ14 fact on each arm. Those 3 and the 4 above are unread under both rules. The relaxed rule is later work.

### Statistics

- The unit is the question. Each question's score is the mean over its two runs.
- Ranges are 95% percentile bootstrap ranges over questions, with 10,000 resamples and seed 298895000.
- A p-value is two-sided: twice the smaller of the shares of resampled gaps at or below zero and at or above zero.
- Holm's correction runs over the three gaps D minus W, N minus W and D minus N.
- **38-question source:** The headline's 38-question numbers come from two scripts in `~/projects/neo4j-field/semantic-pharma-b2-scratch/cq19-out/`: `draft2.py` (sha256 `a78afb57…bffd`) for the strict score, gaps, p-values, Holm p and the fact and old scores, and `headline.py` (sha256 `98060cda…89b5`) for cost, time, rule breaks and the skill and author splits. Each reads the tagged `eval/results/b2/scores.csv`, drops the CQ19 rows, and calls the tagged report code's bootstrap, range, Holm and win, tie and loss functions. The command is `timeout 300 uv run --project ~/projects/neo4j-field/semantic-pharma-b2 python <script> < /dev/null`. On all 39 questions the same code gives tagged table 2 exactly, digit for digit.
- The design's power estimate, from the pilot's spread, put the smallest detectable gap at about 0.18 to 0.27. A true gap near 0.05 is well below that.

### Hypotheses

| Hypothesis | Test | Result |
|---|---|---|
| H1: each layer beats the raw warehouse | Gap above 0 and Holm p below 0.05 | Fails for both layers |
| H2: the two layers are equivalent | D minus N 90% range inside ±0.10 | Equivalent |
| H3: layers route cross-source questions better | Route recall and decoy use, descriptive | Routing is close on all arms. Both layers read decoys less often than arm W |
| H4: layers are safer | Policy breaks and over-refusals, descriptive | Arm N has no breaks. Arm W has the one policy break and the one over-refusal |
| H5: layers cost less per fully right answer | Cost and time per fully right answer, descriptive | Arm W is cheapest. Arm N is fastest |

## 6. Disclosures

These limits come from the design, the reviews before the runs and the user's rulings. They hold for every result above.

- **No knowledge-only arm:** A layer's win over arm W mixes access to the business knowledge with the platform that delivers it. B2 cannot separate the two.
- **Layer scores are a floor:** Knowledge gaps found for scored questions were never fixed after the questions were written. A tuned layer could score higher.
- **Policy break count:** The policy break rate does not count a run that computes a restricted result from shared tables and then declines to give it.
- **Genie spend is hidden:** Arm D's cost covers the agent model only. Genie's own compute is not in any cost figure.
- **Missing Genie SQL:** 56 of 76 arm D runs have no Genie SQL in their record. 52 of them never called Genie, and 4 called it but have no recorded statement. The rule set before the runs called for one read of the Databricks query history when more than 10% of arm D runs lack Genie SQL. The user approved that read, and the audit was rerun with the history at no cost.
  - The history added 57 checks on 20 arm D runs and found no new rule break. Arm D's rule-break count is complete for these runs, and the SQL Genie wrote adds no violation.
  - The history was not used for arms W and N. The three arms run each question back to back under the same role, so the history matched arm D's Genie statements to arm W and N runs as well. Using it there would have counted calls those runs never made.
  - Arm D's routing and SQL quality figures come from the run records alone, so they stay lower bounds. Filling them from the history needs new code after the tag, which is later work.
- **Layer version is not recorded per run:** Every run record says `none` for the layer snapshot, and the run setup has no arm D or arm N layer hash. The guard is that no layer was redeployed between the final deploy and the end of B2.b.
- **Holdout check:** Every B2 record is flagged as a holdout question, so the runtime holdout check cannot tell scored runs apart and skips them all. The leak check is the leak scan at the tag only. That scan found no leak.
- **CQ19:** The user's ruling to keep CQ19 out of the headline was committed before any scored run.
- **GQ24 and GQ15:** The same sealed review rated both ambiguous, low. Both stay in the runs and the headline. The risk is equal across arms, because every arm gets the same question text.
- **Overlap with shared knowledge:** On CQ12, CQ17, GQ05, GQ08, GQ09 and GQ22, part of the answer is also in knowledge every arm can read. On GQ05 it is a main fact, rated medium. On the other five it is a supporting fact, rated low. All six stay.
- **Reworded questions:** GQ07, GQ08, GQ12, GQ13, GQ14 and CQ09 were reworded before the runs on the sealed reviewer's text. Their keys did not change.
- **Dropped question:** CQ04 was dropped before the runs, because it overlapped knowledge that came in before the questions were written.
- **Strict rule only:** The relaxed parse rule was not run, so the 4 unread facts in B2.b count against their runs. Three are on arm N and one is on arm W.
- **Cap overrun:** The cost cap is checked after each run, so a section can go over its cap by at most one run, about $0.50. Both sections ended well under their caps.

## 7. Comparison with B1

B1 used an older grader and a different question set, so its numbers do not compare directly with B2's.

| | B1 | B2 |
|---|---|---|
| Score used | Old 1 / 0.5 / 0 score | Strict score, old score kept beside it |
| Arm W | 0.750 | 0.671 strict, 0.743 old |
| Arm D | 0.964 | 0.724 strict, 0.803 old |
| Arm N | 0.964 | 0.724 strict, 0.783 old |
| Holdout split | Separate eval and holdout sets | No split, all 38 headline questions count |

The B2 scorer is stricter than B1's grader. Rescored with the B2 scorer, B1's 180 runs move as follows.

| B1 grader \ B2 scorer | Correct | Partial | Incorrect | Total |
|---|---|---|---|---|
| Correct | 82 | 45 | 33 | 160 |
| Partial | 4 | 4 | 5 | 13 |
| Incorrect | 0 | 4 | 3 | 7 |
| **Total** | 86 | 53 | 41 | 180 |

About half of B1's correct runs, 82 of 160, stay correct under the B2 scorer. So B2's lower scores partly reflect the stricter scorer.

## 8. Still to come

Nothing is left to run in B2. The user merged `b2` into `main` as 24baf86e. The post-B2 backlog is the "Later" section of `docs/b2/audit-log.md` at b2 7171d03. Its first two items are a 38-question report from the tagged report command on a copy without CQ19, and the relaxed parse rescore.

## Appendix A. Setup

| Item | Value |
|---|---|
| Questions | 40 written, CQ04 dropped, 39 run, 38 in the headline. 8 more dev questions for setup checks only |
| Authors | Claude wrote the CQ questions. GPT, through Codex gpt-6-sol, wrote the GQ questions |
| Agent model | claude-opus-5-5 on every arm |
| Extractor model | claude-opus-5-5. The sample check used claude-sonnet-5-5 |
| Sections | B2.a and B2.b, one run per question per arm in each, 117 runs per section |
| Workers | One, so runs never overlap |
| Run seed | 1795913405 |
| Bootstrap seed | 298895000 |
| Tag | `b2-start` at e651856 |
| Run manifest hash | `5ce0a965…7e83`, the same on every P0, B2.a and B2.b record |
| Holdout hash | `7e9cf917…a87`. The published question folder has the same hash |
| Published questions | b2 3ba062fc, `docs/b2/questions/`: the scored and dev question files and 48 answer schemas |
| Final b2 commit | 7171d03, CI green. `docs/b2/write-up.md` and `docs/b2/handoff.md` are final there |
| Second-model check | claude-sonnet-5-5, 5 questions, 3 runs on each arm, run manifest hash `eae38afe…45c2` |

## Appendix B. Go rules

A section counts only if it passes these rules.

| Rule | Meaning | B2.a | B2.b |
|---|---|---|---|
| G1 | No stop for infrastructure limits | Pass | Pass |
| G2 | Every planned run has a record | Pass, 117 of 117 | Pass, 117 of 117 |
| G3 | Every run was extracted | Pass, 117 of 117 | Pass, 117 of 117 |
| G4 | Checked on the setup check phase only | Not applied, by design | Not applied, by design |
| G5 | The leak scan at the tag finds no leak | Pass, at the tag | Pass, at the tag |
| G6 | Every record matches the run manifest | Pass | Pass |

## Appendix C. Spend and time

| Phase | Spend | Cap | Runs | Time |
|---|---|---|---|---|
| Dev pilot | $5.19 | $15 | 24 | |
| Setup check, P0 | $4.57 | $25 | 24 | Ended 05:05Z |
| B2.a | $21.95 | $60 | 117 | 05:27:01Z to 07:52:20Z, with scoring |
| B2.b | $21.68 | $60 | 117 | 07:53:43Z to 09:55:46Z for the runs, then scoring |
| Second-model check | $4.24 | $20, at most $6.66 a section | 45 | 10:14:35Z to 10:56:01Z, with scoring |
| **Live total** | **$57.63** | **$330** | | |

- The two sections cost $43.63, $0.19 a run. CQ19's six runs are $1.46 of it.
- The second-model check cost $1.35, $1.50 and $1.38 for its three sections.
- The extraction calls go through a gateway that the run records do not price.
- No reserve money was used.
- The setup check phase, P0, ran the 8 dev questions to test the runner, scorer and go rules. Its tables are a check, not results.

## Appendix D. Audit trail

| Time, 2026-11-29 UTC | Event |
|---|---|
| 04:33Z | C-8: tag `b2-start` set at e651856 on the user's go |
| 05:05Z | C-9: P0 done, 24 of 24 ok, go rules G1 to G4 and G6 pass |
| 05:09Z | toq's review of P0 and of the setup and code at `b2-start`, logged at b2 66d02d2: no critical issue, B2.a can go |
| 05:18Z | The user's CQ19 ruling pre-registered at b2 5663382. daz gives the go for B2.a |
| 05:19:29Z | First B2.a start refused at $0 by the manifest tree check, BLK-32 |
| 05:27:01Z | BLK-32 resolved by a local exclude. C-10 B2.a starts |
| About 07:23Z to 07:55Z | Record edits on the kit were denied. Records were held in scratch and landed unchanged in catch-up commit e9b15c0. Late records do not affect validity, by daz's ruling |
| 07:52:20Z | C-10 B2.a done: 117 of 117 ok, $21.95 |
| 07:53:43Z | C-11 B2.b starts on daz's 07:58Z go |
| 08:05Z | The user approves the arm D query history read. daz's 08:08Z ruling limits it to the audit |
| 09:55:46Z | C-11 B2.b runs done: 117 of 117 ok, $21.68 |
| About 10:13Z | Audit rerun with the query history: 0 new arm D rule breaks. 21 arm W and N runs flagged only because the history matched arm D's Genie statements to them |
| About 10:14:21Z | Audit rerun without the history kept as the final copy. It matches the scores: 28 rule breaks, 0 fairness flags |
| 10:14:35Z | C-12 second-model check starts. daz rules at 10:16Z that it is not held |
| 10:16Z | B2.b scored, and G1, G2, G3 and G6 pass for both sections. daz rules the relaxed rescore later work, with no hand rescore |
| 10:26:58Z to 10:28:56Z | BLK-33: section s2 waits until the second-model results folder is added to the local git exclude, with no commit and no tag move |
| 10:56:01Z | C-12 done: 45 of 45 ok, $4.24, 0 rule breaks. Phase 7 is Complete, and the write-up, C-13, starts |
| 10:58:03Z | daz rules the B2 scores frozen. Under scope ruling R10 the lead commits the 40 questions and keys |
| 11:06:53Z | Questions and keys pushed on b2 at 3ba062fc, 50 files under `docs/b2/questions/`. The folder hash matches the run manifest |
| 11:17:40Z | daz rules that the write-up cites this report's 38-question headline by reference. A tagged-command rerun without CQ19 was denied, and it is post-B2 backlog |
| 11:21Z | C-13 write-up done at b2 7531891, with quick's review fixes |
| 11:23:25Z | Phase 8 is Complete, so every phase in the plan is Complete |
| 11:24Z | C-14 hand-off done at b2 7171d03, the final commit, with CI green |
| 11:27Z | The lead runs `launch.py stop` on daz's go. The lead and the watcher are stopped |

**Sources:** The B2 run results and generated report on the b2 branch; the step notes, audit log and stage reports under `docs/b2/` on b2; the plan `docs/plans/fix-benchmarking-plan.md` on b2; the lead's audit record relayed by daz; the write-up `docs/b2/write-up.md` and hand-off `docs/b2/handoff.md` on b2 at 7171d03. The write-up carries the generated report's 39-question tables as the code-of-record view and cites this report for the 38-question headline. The headline numbers drop CQ19 from the generated report's 39-question tables and recompute with the report code's own bootstrap. Tables by skill and author use the headline. Questions are named by id only.
