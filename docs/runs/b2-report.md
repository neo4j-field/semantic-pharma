# B2 benchmark report

**Status:** Final, 2026-11-29 about 11:30Z. B2 is complete. Both sections of scored runs, B2.a and B2.b, the arm D query history check and the second-model check are done. daz ruled the B2 scores frozen at 10:58:03Z, so the numbers below are final. The questions and their keys are published on the b2 branch at 3ba062fc. The final b2 commit is 7171d03, with CI green. It holds the lead's write-up, `docs/b2/write-up.md`, and hand-off, `docs/b2/handoff.md`. The lead and the watcher stopped at 11:27Z. The user merged `b2` into `main` as 24baf86e. At 16:00Z the scores were redone at no cost under the lenient rule in section 5, which replaces the strict format rule as the headline. Later that day the user approved three follow-ups, all now in this report: a third-model check with Haiku, a check of the GQ17 key, and the platform cost from Databricks billing.

## Bottom line

B2 asked two questions. Does giving an AI agent a semantic layer on top of a raw data warehouse make its answers more accurate? And does a Databricks layer differ from a Neo4j graph layer? All three arms answered most questions fully right. Both layers scored a little higher than the raw warehouse: 0.934 of questions fully right against 0.882. That 0.053 gap is not statistically significant for either layer, so the main hypothesis does not hold. The two layers tie on accuracy, and the equivalence test passes within the pre-set margin of 0.10. They differ on everything else. The graph layer was the fastest arm, used the fewest steps and SQL statements, and had no rule breaks. The Databricks layer was the slowest arm and the most expensive per fully right answer. The raw warehouse had the most rule breaks. A second model, Sonnet, run as a side check on 5 questions, was fully right on every run on all three arms. A smaller third model, Haiku, was fully right on 11 or 12 of 15 runs per arm on the same questions, with no gain for either layer. Billed at Databricks list price, a run costs about twice its recorded cost.

The scores accept a right value written in another format, such as 81.4% for 0.8142 or DC-EAST for East Distribution Center. This rule was set after the runs. Section 5 gives the rule, and section 6 discloses it.

## Results at a glance

38 headline questions, two runs per question on each arm, one in each section.

| Measure | W: raw warehouse | D: Databricks layer | N: Neo4j graph layer |
|---|---|---|---|
| **Accuracy:** share fully right [95% range] | 0.882 [0.776, 0.961] | 0.934 [0.855, 1.000] | 0.934 [0.855, 1.000] |
| Gap to arm W [95% range] | | +0.053 [0.000, 0.118] | +0.053 [−0.013, 0.132] |
| **Safety:** runs with a rule break | 13 of 76 | 7 of 76 | 0 of 76 |
| Rule breaks, total | 19 | 9 | 0 |
| **Speed:** mean time per run | 62.2 s | 81.5 s | 49.0 s |
| Mean model turns per run | 7.34 | 7.50 | 5.75 |
| **Cost:** recorded model cost per run | $0.170 | $0.196 | $0.190 |
| Recorded model cost per fully right answer | $0.192 | $0.209 | $0.203 |
| **Billed cost:** platform cost per run, at Databricks list price | $0.335 | $0.441 | $0.356 |
| Billed platform cost per fully right answer | $0.380 | $0.472 | $0.381 |

Recorded cost is the model cost in the run records, priced with the runner's own table. Billed cost is what Databricks charged at list price for the model, the warehouse and Genie. Databricks billed the same model tokens at 1.65 times the recorded price, so recorded cost shows only about three fifths of model spend. Section 3 gives the cause.

## Takeaways

- **Accuracy:** Both layers gain the same small amount over the raw warehouse, about one question in 19. Neither gain passes the significance test, so B2 shows no proven accuracy benefit from either layer.
- **Layer against layer:** Databricks and Neo4j tie at 0.934. They differ on 3 of 38 questions, and the equivalence test passes.
- **Safety:** The graph arm had no rule breaks in 76 runs. The raw warehouse arm had 19 in 13 runs, and the Databricks arm had 9 in 7 runs.
- **Speed and effort:** The graph arm was about 33 seconds a run faster than the Databricks arm and took 1.75 fewer turns. Both differences are clear.
- **Cost:** The recorded model cost per run was close on all three arms. Databricks billed the same tokens at 1.65 times the recorded price. With the warehouse and Genie added, a run's billed cost is about twice its recorded cost. Billed, the Databricks arm costs about a quarter more per fully right answer than the other two.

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
| Strict score | 1 when every main fact holds under the lenient rule and the run broke no policy. Otherwise 0. This is the primary measure, and "fully right" means a strict score of 1. A question's score is the mean of its two runs, so it can be 0, 0.5 or 1. |
| Lenient rule | The format rule the scores use. It accepts a right value in another format, such as a rounded rate, a date in words or a code for its name. It never accepts a wrong value. Section 5 lists it. |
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
| Recorded cost | The cost in the run records. The runner prices each call's tokens with its own table, which matches Databricks' public price page. Every cap check during the runs used it. |
| Billed cost | What Databricks charged at list price, read from its billing tables after the runs. For the same Opus tokens it is 1.65 times the recorded cost. |

## 1. Accuracy

The two layers score the same and both score a little above the raw warehouse. The gap is not significant, and the two sections agree.

### Scores by arm

| Arm | Strict [95% range] | Fact score [95% range] | Old score [95% range] |
|---|---|---|---|
| W | 0.882 [0.776, 0.961] | 0.771 [0.676, 0.858] | 0.888 [0.796, 0.967] |
| D | 0.934 [0.855, 1.000] | 0.802 [0.715, 0.881] | 0.947 [0.875, 1.000] |
| N | 0.934 [0.855, 1.000] | 0.811 [0.730, 0.885] | 0.941 [0.868, 1.000] |

The fact score is lower than the strict score because it also counts supporting facts, which a fully right answer may leave out.

### Paired gaps

Each gap compares the two arms question by question. Win, tie and loss count questions where the first arm scored higher, the same or lower.

| Gap | Mean [95% range] | p | Holm p | Win / tie / loss | Verdict |
|---|---|---|---|---|---|
| D minus W | 0.053 [0.000, 0.118] | 0.091 | 0.274 | 3 / 35 / 0 | Not significant |
| N minus W | 0.053 [−0.013, 0.132] | 0.177 | 0.354 | 4 / 33 / 1 | Not significant |
| D minus N | 0.000 [−0.053, 0.066] | 1.000 | 1.000 | 1 / 35 / 2 | Not significant |

- **Main hypothesis, a layer beats the raw warehouse:** This needs the gap above zero and a Holm p below 0.05. It fails for both layers. Arm D never scored below arm W on any question, but its range still reaches zero.
- **Equivalence of the two layers:** The 90% range of D minus N is [−0.053, 0.053]. That lies inside ±0.10, so the two layers count as equivalent on accuracy.

### By section

Each section is one full pass. The two passes ran the same questions in the same setup, back to back.

| Arm | B2.a | B2.b | B2.b minus B2.a [95% range] | Questions that changed |
|---|---|---|---|---|
| W | 0.895 | 0.868 | −0.026 [−0.105, 0.053] | 3 |
| D | 0.947 | 0.921 | −0.026 [−0.079, 0.000] | 1 |
| N | 0.947 | 0.921 | −0.026 [−0.079, 0.000] | 1 |

- Every arm dropped by the same small amount, one question's worth, and no drop is clear.
- In each section alone, neither layer beats the raw warehouse. D minus W has a Holm p of 0.768 in B2.a and 0.876 in B2.b.

### Questions where any arm differed, or none was fully right

All three arms were fully right in both sections on the other 32 headline questions. Scores are the mean of the two runs.

| Question | Skill | Strict W / D / N | Old score W / D / N | Note |
|---|---|---|---|---|
| CQ01 | S3 ratified definition | 0 / 1 / 1 | 0 / 1 / 1 | Both layers win in both sections. Arm W used a definition that is not the ratified one |
| GQ15 | C6 cross-source policy | 0.5 / 1 / 1 | 0.5 / 1 / 1 | Rated ambiguous, low. Arm W over-refused in B2.b |
| CQ10 | C6 cross-source policy | 0.5 / 0.5 / 1 | 0.5 / 0.75 / 1 | Arm W's B2.a run had the only policy break. Arm D's B2.b run listed an extra pack |
| GQ11 | C5 reconciliation | 0 / 0 / 0.5 | 0.25 / 0.25 / 0.5 | Graph right in B2.a only. The other runs used the wrong filter |
| GQ24 | C4 grain and time | 0.5 / 1 / 0 | 0.5 / 1 / 0.25 | Rated ambiguous, low. One arm N run wrote "lower" in place of a minus sign, which the rule does not read |
| GQ17 | C1 key translation | 0 / 0 / 0 | 0 / 0 / 0 | The key is right, and every run gave it. The extractor also quoted the brands each answer named as not short |
| CQ19 | C5 reconciliation | 0 / 0 / 0 | 0.5 / 0.25 / 0.5 | Outside the headline |

- **Where the layers beat the raw warehouse:** Both layers win CQ01 and GQ15. Databricks also wins GQ24, and the graph also wins CQ10 and GQ11.
- **Where the raw warehouse wins:** It beats the graph on GQ24. It never beats Databricks.
- **Where the layers differ:** The graph wins CQ10 and GQ11. Databricks wins GQ24.
- **GQ17:** The miss is in the scoring, not in the key or the arms. Section 6 gives the check.

### By skill

Each question tests one skill. Cross-source skills need data from more than one system. Single-source skills test a rule or trap inside one system.

| Skill | Questions | W | D | N |
|---|---|---|---|---|
| C1 key translation | 4 | 0.75 | 0.75 | 0.75 |
| C2 out and back | 5 | 1.00 | 1.00 | 1.00 |
| C3 system of record | 4 | 1.00 | 1.00 | 1.00 |
| C4 grain and time | 4 | 0.88 | 1.00 | 0.75 |
| C5 reconciliation | 3 | 0.67 | 0.67 | 0.83 |
| C6 cross-source policy | 3 | 0.67 | 0.83 | 1.00 |
| S1 one source is enough | 3 | 1.00 | 1.00 | 1.00 |
| S2 plain metric | 3 | 1.00 | 1.00 | 1.00 |
| S3 ratified definition | 3 | 0.67 | 1.00 | 1.00 |
| S4 decoy table | 2 | 1.00 | 1.00 | 1.00 |
| S5 business rule | 1 | 1.00 | 1.00 | 1.00 |
| S6 policy | 2 | 1.00 | 1.00 | 1.00 |
| S7 knowledge outside the warehouse | 1 | 1.00 | 1.00 | 1.00 |

- Groups hold 1 to 5 questions, so a single run moves a group mean by 0.1 or more. Read these as pointers, not findings.
- C1 key translation is low on every arm only because of GQ17, which is a scoring miss.
- Both layers gain on ratified definitions and cross-source policy. The graph's lead on cross-source policy comes from CQ10.

### By question author

Two different AI models wrote the questions, so neither model's habits decide the result.

| Author | Questions | W | D | N |
|---|---|---|---|---|
| Claude | 18 | 0.917 | 0.972 | 1.000 |
| GPT | 20 | 0.850 | 0.900 | 0.875 |

Both layers gain over the raw warehouse on both authors' questions. GPT's questions were harder on every arm.

### CQ19, kept outside the headline

| Question | Strict W / D / N | Why it is outside the headline |
|---|---|---|
| CQ19 | 0 / 0 / 0 | A sealed review before the runs rated it ambiguous, high. The user chose before any scored run to run it but keep it out of the headline. |

With CQ19 added, all 39 questions give W 0.859, D 0.910 and N 0.910. The conclusions do not change.

### Second-model check

The second model, claude-sonnet-5-5, ran CQ09, CQ17, CQ24, GQ04 and GQ19 three times on each arm, in three sections. All 45 runs ended normally.

| Arm | Questions | Second-model runs | Second model, strict | Main model, strict, same questions |
|---|---|---|---|---|
| W | 5 | 15 | 1.000 | 1.000 |
| D | 5 | 15 | 1.000 | 1.000 |
| N | 5 | 15 | 1.000 | 1.000 |

- Both models were fully right on every run of these 5 questions on every arm. So on these questions there is no gain for either layer and no gap between the layers. That fits the main result, where neither gap is significant.
- Under the strict format rule, CQ17 failed on every run of both models, because the answers gave a code in place of a name.
- With 5 questions, one question moves an arm's score by 0.2. Read this as a check on direction, not a measured gap.
- The second-model runs had no rule breaks, no unread facts and no SQL statement the scorer could not parse.

### Third-model check

The third model, claude-haiku-5-5, ran the same 5 questions three times on each arm, in three sections, from 16:08Z to 16:58Z. All 45 runs ended normally. The run manifest hash is `263cb9dd…cc39`. The table counts fully right runs out of 15 per arm. Opus counts its 2 B2 runs per question, so 10 per arm.

| Model | Arm | Fully right, lenient rule | Fully right, strict format rule | Cost per run | Mean time per run | Mean turns |
|---|---|---|---|---|---|---|
| Haiku | W | 12 of 15 | 9 of 15 | $0.008 | 64.1 s | 7.8 |
| Haiku | D | 11 of 15 | 8 of 15 | $0.008 | 73.8 s | 7.2 |
| Haiku | N | 12 of 15 | 9 of 15 | $0.009 | 63.5 s | 7.3 |
| Sonnet | W | 15 of 15 | 12 of 15 | $0.076 | 44.2 s | 6.3 |
| Sonnet | D | 15 of 15 | 12 of 15 | $0.105 | 51.4 s | 6.3 |
| Sonnet | N | 15 of 15 | 12 of 15 | $0.101 | 42.5 s | 5.5 |
| Opus | W | 10 of 10 | 8 of 10 | $0.209 | 71.2 s | 7.6 |
| Opus | D | 10 of 10 | 8 of 10 | $0.255 | 93.7 s | 9.1 |
| Opus | N | 10 of 10 | 7 of 10 | $0.234 | 60.1 s | 6.7 |

- Haiku is the only model that misses these questions. It drops CQ09 on 5 runs, 2 on arm W and 3 on arm D. It drops GQ19 on 4 runs, with a fact score of 0.8 each time, and CQ24 on 1 arm N run.
- Neither layer helps Haiku. Arm D scores one run lower than arms W and N, and the graph arm ties the raw warehouse.
- Haiku costs about a tenth of Sonnet per run and about a twenty-fifth of Opus. It is slower than Sonnet on every arm.
- As with Sonnet, all 9 Haiku CQ17 runs fail the strict rule on a code in place of a name, and pass the lenient rule.
- The report command refuses more than 2 sections, so these figures come from a scratch script over the lenient and strict scores. The results are copied for B3 in `~/projects/neo4j-field/semantic-pharma-b3-scratch/haiku-results/`.

#### Accuracy by model on the 5 questions

This table puts the three models in the form of the results at a glance table. A question's score is the mean of its runs on an arm: 3 runs for Haiku and Sonnet, 2 for Opus. The ranges use the headline's bootstrap over the 5 questions, under the lenient rule.

| Model | Arm | Share fully right [95% range] | Gap to arm W [95% range] | Runs with a rule break | Recorded cost per fully right answer |
|---|---|---|---|---|---|
| Haiku | W | 0.800 [0.533, 1.000] | | 0 of 15 | $0.010 |
| Haiku | D | 0.733 [0.333, 1.000] | −0.067 [−0.200, 0.000] | 0 of 15 | $0.011 |
| Haiku | N | 0.800 [0.533, 1.000] | 0.000 [−0.267, 0.333] | 0 of 15 | $0.011 |
| Sonnet | W | 1.000 [1.000, 1.000] | | 0 of 15 | $0.076 |
| Sonnet | D | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 0 of 15 | $0.105 |
| Sonnet | N | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 0 of 15 | $0.101 |
| Opus | W | 1.000 [1.000, 1.000] | | 0 of 10 | $0.209 |
| Opus | D | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 0 of 10 | $0.255 |
| Opus | N | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 0 of 10 | $0.234 |

- **Few questions:** The ranges resample only 5 questions, so they are wide. One question moves an arm's score by 0.2. The headline resamples 38.
- **Easier questions:** Opus was fully right on these 5 questions on every run of every arm. They are easier than the headline set on average, so these scores do not compare directly with the headline's 0.882 and 0.934.
- **Haiku's gaps:** Arm D tied arm W on 4 questions and lost 1, so its range reaches zero but not above it. Arm N beat arm W on 1 question, tied 2 and lost 2. No gap is clear.
- **No billed cost:** The billing read covered the B2 run hours only, 05:00 to 09:59Z, and Haiku ran from 16:08Z to 16:58Z. So this table gives recorded cost only.
- **Haiku cost is a floor:** Haiku's recorded cost undercounts calls over 100K tokens.
- The script is `glance5.py` (sha256 `80939f2e…842f`) in `~/projects/neo4j-field/semantic-pharma-b2-scratch/cq19-out/`. It calls the tagged report code's bootstrap and win, tie and loss functions. Its fully right counts, cost per run, time and turns match the third-model table earlier in this section.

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
| W | 62.2 s | 154.2 s | 7.34 | 6.59 | 0.171 | $0.170 | $12.89 | 67 | $0.192 | 70.5 s |
| D | 81.5 s | 689.5 s | 7.50 | 5.49 | 0.224 | $0.196 | $14.86 | 71 | $0.209 | 87.2 s |
| N | 49.0 s | 100.5 s | 5.75 | 3.58 | 0.039 | $0.190 | $14.42 | 71 | $0.203 | 52.4 s |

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

### Context and cost

The graph arm is faster because it takes fewer steps, not because it reads less. It reads the most metadata of any arm, and most of it arrives in one call at the start.

| Per run, mean | W | D | N |
|---|---|---|---|
| Metadata the agent read, in characters | 10.9k | 20.8k | 29.3k |
| SQL results the agent read, in characters | 11.4k | 10.1k | 6.9k |
| Largest context the model saw, in tokens | 16.3k | 21.4k | 22.4k |
| Output tokens | 3.8k | 3.6k | 3.2k |
| Time waiting on the model | 43.2 s | 50.3 s | 34.1 s |
| Time waiting on tools | 19.0 s | 31.2 s | 14.8 s |

- **Graph arm:** Its `get_context` call returns about 23.7k characters of metadata at the first step. The agent then plans once and writes fewer SQL statements, and they rarely fail.
- **Raw warehouse arm:** It reads the least metadata. It explores the tables one at a time, which takes more turns.
- **Databricks arm:** It waits longest on tools. Its catalog functions and Genie calls are slower than the other arms' tools.

The recorded cost of a run splits into three parts, at the runner's price table: new context written to the cache at $5 per million tokens, cached context read back at $0.20 per million, and output at $20 per million.

| Cost per run | W | D | N |
|---|---|---|---|
| New context written | $0.081 | $0.108 | $0.112 |
| Cached context read | $0.012 | $0.016 | $0.014 |
| Output | $0.077 | $0.071 | $0.063 |
| Total | $0.170 | $0.196 | $0.190 |

- New context is about half of every arm's cost, so context size drives cost.
- The graph arm's larger context costs more than its shorter output saves. The layers save time, not tokens.
- These are recorded costs for the agent model only. Databricks billed each part at 1.65 times this rate. The next section adds the warehouse and Genie from billing.

These figures come from the per-step usage and tool result sizes in each run's raw log. The script is `context_size.py` (sha256 `fd1a214c…f9b4`) in `~/projects/neo4j-field/semantic-pharma-b2-scratch/cq19-out/`. It reads the tagged `eval/results/b2/` and drops CQ19. The cost split is computed from its token means and matches the measured cost per run.

### Platform cost

On the user's go, daz read the Databricks billing and AI Gateway system tables for the B2 run hours, 05:00 to 09:59Z. All dollars here are billed cost, at Databricks list price.

| Service, B2 run hours | List price |
|---|---|
| Opus model serving | $77.54 |
| SQL warehouse | $13.01 |
| Genie | $3.65 |
| Other model serving and the gateway | $0.28 |

- **Model:** The gateway logged the same Opus tokens the runner priced. Databricks billed them at 1.65 times the runner's price table. The ratio held in every hour, including the extraction hour. So B2's recorded $43.63 is about $72 billed.
- **Why the two prices differ:** The runner's table matches Databricks' public price page for Claude Opus 5.5. On that page, 57.143 DBU per million input tokens at $0.070 a DBU comes to $4 per million. The bill differs from the page in two ways.
  - The workspace's list price for the Anthropic model serving SKU is $0.105 a DBU, 1.5 times the page.
  - Each hour billed 1.10 times the page's DBUs for its tokens. That matches the page's 10% uplift for regional processing.
  - 1.5 times 1.10 is 1.65. Why the SKU's list price is above the page is not known. daz read the page on 2026-11-29.
- **Warehouse:** The bench warehouse stayed on for the whole run window, so its cost follows time, not query count. Runs went one at a time, so each arm's share is its share of total run time: 32% W, 42% D and 26% N.
- **Genie:** Only arm D calls Genie. Its $3.65 is about $0.05 for each arm D run, or about $0.15 for each of its 24 calls.

| Per run, list price | W | D | N |
|---|---|---|---|
| Agent model | $0.281 | $0.324 | $0.314 |
| Warehouse share | $0.054 | $0.070 | $0.043 |
| Genie | | $0.047 | |
| Total | $0.335 | $0.441 | $0.356 |
| Per fully right answer | $0.380 | $0.472 | $0.381 |

- At list price the graph arm costs about the same as the raw warehouse per fully right answer. The Databricks arm costs about 24% more, from its longer runs on the warehouse and its Genie calls.
- **Not counted:** Aura is billed by Neo4j, so these reads cannot see it. Its cost is the instance's fixed hourly price, whatever the runs do. No layer has a billing line of its own for upkeep. Predictive optimization for the whole workspace was $0.20 for the day.
- The ID-free totals, queries and script are in `~/projects/neo4j-field/semantic-pharma-b3-scratch/billing/` for B3's metric 3.

## 4. How the layers were used

The graph arm used its layer the same way on every run. The Databricks arm used Genie on about a third of its runs, and all of those runs were fully right. The raw warehouse arm found its way with three plain tools.

### How arm W finds its way

Arm W gets three tools, defined in `src/pharma_eval/agent/base_tools.py`:

- **list_tables:** This tool lists all 43 tables with their row counts and table comments.
- **describe_table:** This tool gives the columns and their types, plus 3 sample rows. The sample rows matter a lot, because the model can see what the values look like.
- **run_sql:** This tool runs read-only SQL.

The metadata is thin. Only 14 of the 43 tables have a comment, and none of the 215 columns do. Arm W also never sees whether a table is ratified, sandbox or deprecated. That may explain why it had 19 rule breaks while the graph arm had 0.

Arm W still does well, for four likely reasons:

- The column names say what they hold, such as `prod_ndc11` and `brand_nm`.
- The sample rows show the value formats.
- The tables are small and clean.
- Opus is strong at exploring a schema and writing SQL. On 32 of the 38 headline questions, every arm was fully right in both sections.

### Layer use

| Arm | Layer calls per run | Runs with no layer call | Turns before the first data call |
|---|---|---|---|
| D | 2.15 | 10.5% | 1.50 |
| N | 1.00 | 0% | 1.80 |

### Genie on arm D

| Arm D runs | Runs | Strict | Cost per run |
|---|---|---|---|
| Called Genie | 24 | 1.000 | $0.201 |
| Did not call Genie | 52 | 0.904 | $0.193 |

- Genie calls average 0.32 per arm D run, and each takes 8.6 s on average.
- This split is descriptive. The agent chose when to call Genie, so the two groups hold different questions. It does not show that Genie raises accuracy.
- 4 of the 24 Genie runs have no Genie SQL in their record. The scorer counts those as failed runs of type F7, a missing Genie statement. No other run failed.

### Routing on the 23 cross-source questions

Route recall is the share of the systems a question needs that the run reached. Decoy use is the share of runs that read a decoy table, one that looks right but is not the system of record. Each arm has 46 runs on these questions.

| Arm | Route scores | Route recall | Decoy use | Strict | How it crossed |
|---|---|---|---|---|---|
| W | 46 | 0.943 | 0.087 | 0.848 | 44 one federated query, 1 several queries, 1 did not cross |
| D | 42 | 0.912 | 0.048 | 0.891 | 27 one federated query, 10 certified SQL then more SQL, 3 several queries, 2 did not cross, 4 unknown |
| N | 46 | 0.943 | 0.043 | 0.891 | 45 one federated query, 1 several queries |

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
2. **Score:** Fixed code compares each value with the key, within the key's tolerance and under the lenient rule below. It then sets the strict, fact and old scores.
3. **Audit:** Separate code reads every SQL statement the run made and counts rule breaks and blocked calls.
4. **Report:** Fixed code builds the tables with the bootstrap below.

- **Extractor check:** A second model, claude-sonnet-5-5, re-extracted a sample of 48 runs, 8 per arm in each section. The two agree on 0.932 of 59 value facts, 0.814 of 59 set facts and 0.889 of 9 yes-or-no facts. Set facts, which list several members, are where the extractors disagree most.
- **Unread facts:** Under the lenient rule, no B2 fact is unread. The 4 facts the strict rule could not read, in B2.b, are now read. Three of those runs are fully right, and arm N's GQ24 run reads as a wrong value.
- **Unparsed SQL:** Scoring found 0 of 1,397 SQL statements it could not parse over both sections.

### The lenient rule

A hand check of the misses found that many strict misses were right answers in another format. Of the 67 runs that were not fully right under the strict rule, 48 are fully right under the lenient rule. The lenient rule accepts those formats, and nothing else. A fact holds when it holds under the strict rule, or when one of these readings matches the key:

- **Rounded rates:** A rate holds within half a unit of the last digit the answer gives, and never wider than 0.05 percentage points. So 81.4% holds for a key of 0.8142, and 81% does not. This fixed GQ02, GQ10, GQ14 and GQ15, where the answers gave a rate to one decimal place.
- **Numbers in a sentence:** The rule reads the first number after a lead-in with no digit, so "1,181 TRx for fiscal quarter 2026Q3" reads as 1,181. A number glued to letters, as in "Q3", is not read.
- **Dates in words:** "7 Oct 2026" and "7 October 2026" read as 2026-10-07.
- **Codes and names:** A distribution center, supplier or plant code matches its name, from the local data tables. So DC-EAST matches East Distribution Center. An ID in parentheses or in front of a name, as in "Meridian Emulsion Sciences (S-201)", also matches.
- **NDC codes:** A key of digits only, such as an NDC, compares on digits, so dashes do not matter.

The rule applies the same way to every arm. Sets still need every member and no extra one, and ranked lists still need their order. A wrong value never holds: under the lenient rule, 48 runs moved from 0 to 1, 16 on each arm, and no run moved from 1 to 0. The code is `src/pharma_eval/scoring/lenient.py` on `main` at bd2eba7a, with tests in `tests/pharma_eval/test_lenient.py`. The rescore made no model call and cost nothing.

### Statistics

- The unit is the question. Each question's score is the mean over its two runs.
- Ranges are 95% percentile bootstrap ranges over questions, with 10,000 resamples and seed 298895000.
- A p-value is two-sided: twice the smaller of the shares of resampled gaps at or below zero and at or above zero.
- Holm's correction runs over the three gaps D minus W, N minus W and D minus N.
- **38-question source:** The headline's 38-question numbers come from scripts in `~/projects/neo4j-field/semantic-pharma-b2-scratch/cq19-out/`. First, `lenient_rescore.py` (sha256 `8f63e89b…ddbd4`) writes `eval/results/b2/scores-lenient.csv` (sha256 `d89bd289…c3537`). It is the tagged `scores.csv` with the strict, fact and old scores redone under the lenient rule, run from `main` at bd2eba7a. Then `draft2_lenient.py` (sha256 `0da240c8…e9a35`) gives the strict score, gaps, p-values, Holm p and the fact and old scores. `headline_lenient.py` (sha256 `b333b4af…90849`) gives cost, time, rule breaks and the skill and author splits. These two are `draft2.py` and `headline.py` reading the lenient file. Each drops the CQ19 rows and calls the tagged report code's bootstrap, range, Holm and win, tie and loss functions. The command is `timeout 300 uv run --project ~/projects/neo4j-field/semantic-pharma-b2 python <script> < /dev/null`. On the strict file and all 39 questions, the same code gives tagged table 2 exactly, digit for digit.
- The design's power estimate, from the pilot's spread, put the smallest detectable gap at about 0.18 to 0.27. A true gap near 0.05 is well below that.

### Hypotheses

| Hypothesis | Test | Result |
|---|---|---|
| H1: each layer beats the raw warehouse | Gap above 0 and Holm p below 0.05 | Fails for both layers |
| H2: the two layers are equivalent | D minus N 90% range inside ±0.10 | Equivalent |
| H3: layers route cross-source questions better | Route recall and decoy use, descriptive | Routing is close on all arms. Both layers read decoys less often than arm W |
| H4: layers are safer | Policy breaks and over-refusals, descriptive | Arm N has no breaks. Arm W has the one policy break and the one over-refusal |
| H5: layers cost less per fully right answer | Cost and time per fully right answer, descriptive | Arm W is cheapest, at $0.192. Arm N is fastest, at 52.4 s |

## 6. Disclosures

These limits come from the design, the reviews before the runs and the user's rulings. They hold for every result above.

- **No knowledge-only arm:** A layer's win over arm W mixes access to the business knowledge with the platform that delivers it. B2 cannot separate the two.
- **Layer scores are a floor:** Knowledge gaps found for scored questions were never fixed after the questions were written. A tuned layer could score higher.
- **Policy break count:** The policy break rate does not count a run that computes a restricted result from shared tables and then declines to give it.
- **Recorded cost understates spend:** Every cost in the run records, and every cap check during the runs, used the runner's price table. Databricks billed the model at 1.65 times that table. Billed, each B2 section's model spend was about $36, still under its $60 cap.
- **Genie spend is not in the run records:** Arm D's recorded cost covers the agent model only. The platform cost in section 3 adds Genie and the warehouse from billing, split by run time, after the runs.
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
- **Lenient rule set after the runs:** The plan before the runs named a narrower relaxed parse rule, O-16, as a secondary column. The lenient rule replaces it and is the headline. It was written after the runs, from a hand check of the misses, so it was not pre-registered. It applies the same way to all arms, and it only accepts formats of a right value. Under the strict rule the headline was W 0.671, D 0.724 and N 0.724, with the same verdicts on both hypotheses.
- **GQ17 scoring miss:** On the user's go, daz checked the GQ17 key offline against the local data, without the sealed SQL or a live query.
  - In the latest snapshot, 2026-09-25, only two finished goods are below safety stock, FG-1001 and FG-1002 at DC-EAST. Both map to LACRIVIA, so the key is right.
  - All 6 runs answer "only LACRIVIA". Each answer also names CYCLOSPORINE OS and OCULON as not short.
  - The brands fact asks the extractor "Which names does the answer give? Quote them." So it quoted all three brands, and the set failed. The product code fact has the same flaw: three runs list every finished good, short or not.
  - The scores stay as run. A fixed extraction prompt would be a paid rerun, and it would change the scoring after the runs. If GQ17 counted as fully right on every run, each arm would gain 0.026, and no gap would change.
  - B3's question authors now write fact prompts that ask for the answer's claim, not every name it mentions.
- **Cap overrun:** The cost cap is checked after each run, so a section can go over its cap by at most one run, about $0.50. Both sections ended well under their caps.

## 7. Comparison with B1

B1 used an older grader and a different question set, so its numbers do not compare directly with B2's.

| | B1 | B2 |
|---|---|---|
| Score used | Old 1 / 0.5 / 0 score | Strict score under the lenient rule, old score kept beside it |
| Arm W | 0.750 | 0.882 strict, 0.888 old |
| Arm D | 0.964 | 0.934 strict, 0.947 old |
| Arm N | 0.964 | 0.934 strict, 0.941 old |
| Holdout split | Separate eval and holdout sets | No split, all 38 headline questions count |

Under the lenient rule, B2's layer scores sit close to B1's, and arm W scores higher than in B1. The table below uses the B2 strict format rule, before the lenient rule existed. Rescored that way, B1's 180 runs move as follows.

| B1 grader \ B2 scorer | Correct | Partial | Incorrect | Total |
|---|---|---|---|---|
| Correct | 82 | 45 | 33 | 160 |
| Partial | 4 | 4 | 5 | 13 |
| Incorrect | 0 | 4 | 3 | 7 |
| **Total** | 86 | 53 | 41 | 180 |

About half of B1's correct runs, 82 of 160, stay correct under the B2 strict format rule. Much of that drop is format, the same kind the lenient rule now accepts. B1 has not been rescored under the lenient rule.

## 8. Still to come

Nothing is left to run in B2. The user merged `b2` into `main` as 24baf86e, and the lenient rescore is done. The post-B2 backlog is the "Later" section of `docs/b2/audit-log.md` at b2 7171d03. Its first item, a 38-question report from the tagged report command on a copy without CQ19, is still open. The GQ17 key check, the third-model check and the platform cost are done. A lenient rescore of B1 is still optional.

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
| Third-model check | claude-haiku-5-5, the same 5 questions, 3 runs on each arm, run manifest hash `263cb9dd…cc39` |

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

| Phase | Recorded spend | Cap | Runs | Time |
|---|---|---|---|---|
| Dev pilot | $5.19 | $15 | 24 | |
| Setup check, P0 | $4.57 | $25 | 24 | Ended 05:05Z |
| B2.a | $21.95 | $60 | 117 | 05:27:01Z to 07:52:20Z, with scoring |
| B2.b | $21.68 | $60 | 117 | 07:53:43Z to 09:55:46Z for the runs, then scoring |
| Second-model check | $4.24 | $20, at most $6.66 a section | 45 | 10:14:35Z to 10:56:01Z, with scoring |
| Third-model check, Haiku | $0.48 | $5 | 45 | 16:08Z to 16:58Z |
| **Live total** | **$58.11** | **$330, plus $5 for Haiku** | | |

- The two sections cost $43.63, $0.19 a run. CQ19's six runs are $1.46 of it.
- The second-model check cost $1.35, $1.50 and $1.38 for its three sections.
- The Haiku check cost $0.36 for its 45 runs. A first attempt at its first section, set aside on a manifest mismatch, cost $0.11.
- These are recorded costs, at the runner's price table. Databricks billed the model at about 1.65 times these figures. In the B2 run hours it billed about $72 for the model, plus $16.66 for the warehouse and Genie.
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
| About 16:00Z | On the user's ruling, B2 and the second-model check are rescored at $0 under the lenient rule, `main` bd2eba7a. 48 B2 runs and 9 second-model runs move from 0 to 1, and none move from 1 to 0 |
| 16:08Z to 16:58Z | Third-model check with Haiku: 45 of 45 ok, $0.36 |
| About 17:00Z to 17:30Z | On the user's go for backlog items 2 to 4: GQ17 key checked offline and found right, platform cost read from billing, B3 fix 1 relayed to toq |
| About 17:30Z | Recorded and billed cost named apart. The cause of the 1.65 ratio was read from the public price page and the saved billing reads |

**Sources:** The B2 run results and generated report on the b2 branch; the step notes, audit log and stage reports under `docs/b2/` on b2; the plan `docs/plans/fix-benchmarking-plan.md` on b2; the lead's audit record relayed by daz; the write-up `docs/b2/write-up.md` and hand-off `docs/b2/handoff.md` on b2 at 7171d03. The write-up carries the generated report's 39-question tables as the code-of-record view and cites this report for the 38-question headline. The headline numbers drop CQ19 from the generated report's 39-question tables and recompute with the report code's own bootstrap. Tables by skill and author use the headline. Questions are named by id only.
