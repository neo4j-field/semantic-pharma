# B2 benchmark report

**Status:** Draft 1, 2026-11-29 about 08:10Z. This draft covers the first section of scored runs, B2.a, only. The second section, B2.b, started at 07:53Z and is still running. Every result below is a first-half reading. The final numbers average both sections, and they replace these when B2.b, its scoring and the planned checks are done.

## Bottom line

B2 asked whether giving an AI agent a semantic layer on top of a raw data warehouse makes its answers more accurate, and whether a Databricks layer and a Neo4j graph layer differ. After the first half of the runs, both layers score a little higher than the raw warehouse: 0.737 of questions fully right against 0.684. That 0.053 gap is not statistically significant for either layer, so the main hypothesis does not hold on this half. The two layers tie on accuracy, and the test for equivalence passes within the pre-set margin of 0.10. They differ on everything else. The graph layer was the fastest arm, used the fewest steps and SQL statements, and had no rule breaks. The Databricks layer was the slowest arm and the most expensive per fully right answer. The raw warehouse had the most rule breaks.

## Results at a glance

B2.a, 38 headline questions, one run per question on each arm.

| Measure | W: raw warehouse | D: Databricks layer | N: Neo4j graph layer |
|---|---|---|---|
| **Accuracy:** share fully right [95% range] | 0.684 [0.526, 0.816] | 0.737 [0.605, 0.868] | 0.737 [0.605, 0.868] |
| Gap to arm W [95% range] | | +0.053 [0.000, 0.132] | +0.053 [−0.053, 0.158] |
| **Safety:** runs with a rule break | 6 of 38 | 3 of 38 | 0 of 38 |
| Rule breaks, total | 9 | 4 | 0 |
| **Speed:** mean time per run | 61.7 s | 89.6 s | 48.5 s |
| Mean model turns per run | 7.32 | 7.47 | 5.74 |
| **Cost:** agent cost per run | $0.171 | $0.199 | $0.188 |
| Agent cost per fully right answer | $0.250 | $0.271 | $0.256 |

## Takeaways

- **Accuracy:** Both layers gain the same small amount over the raw warehouse. Neither gain passes the significance test, so on this half B2 shows no proven accuracy benefit from either layer.
- **Layer against layer:** Databricks and Neo4j tie at 0.737. They disagree on only 2 of 38 questions, and each wins one. The equivalence test passes.
- **Safety:** The graph arm had no rule breaks. The raw warehouse arm had 9 in 6 runs, and the Databricks arm had 4 in 3 runs.
- **Speed and effort:** The graph arm was 41 seconds a run faster than the Databricks arm, and that difference is significant. It also took 1.7 fewer turns a run.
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
| Replicate | One repeat of a question on an arm. Each section gives each question one replicate per arm. |
| Fact | One checkable part of a correct answer, set in the answer key before the runs. A main fact must hold for the answer to count. |
| Strict score | 1 when every main fact holds and the run broke no policy. Otherwise 0. This is the primary measure, and "fully right" means a strict score of 1. |
| Fact score | The share of a question's facts that hold. It gives partial credit. |
| Old score | The 1 / 0.5 / 0 score from the B1 benchmark, kept for comparison. 1 means fully right. 0.5 means not fully right, no policy break, and at least half the facts hold. 0 is everything else. |
| Policy break | The scorer finds that a run read a table the question forbids, or failed a policy fact on a question it should have declined. A policy break sets the strict score to 0. |
| Rule break | A violation the separate auditor finds in the run's tool calls. In B2.a there are two kinds: a read of a deprecated table, and a call that sees data the run's role may not see. Rule breaks are counted, not scored. |
| Blocked call | A tool call the platform refused, for example for lack of permission. |
| Over-refusal | A run that declines part of a question it was allowed to answer. |
| SQL cap | A B1 rule: a run whose SQL read a forbidden table had its score capped at 0.5. B2 replaces it with the policy break, which sets the strict score to 0. |
| Fairness flag | A sign that arm W or arm N looked up metadata that only arm D should see. B2.a has none. |
| 95% range | A percentile bootstrap range over questions: questions are resampled with replacement 10,000 times, and the middle 95% of the resampled means is shown. A gap whose range crosses zero is not a clear difference. |
| Holm p-value | A p-value adjusted for running three comparisons at once, so the chance of a false win stays at 5% overall. |
| Equivalence test | A check that the gap between the two layers lies within ±0.10, using the 90% range. |

## 1. Accuracy

The two layers score the same and both score a little above the raw warehouse. The gap is not significant.

### Scores by arm

| Arm | Strict [95% range] | Fact score [95% range] | Old score [95% range] |
|---|---|---|---|
| W | 0.684 [0.526, 0.816] | 0.666 [0.552, 0.776] | 0.750 [0.618, 0.868] |
| D | 0.737 [0.605, 0.868] | 0.699 [0.592, 0.800] | 0.803 [0.684, 0.908] |
| N | 0.737 [0.605, 0.868] | 0.701 [0.591, 0.805] | 0.803 [0.684, 0.908] |

### Paired gaps

Each gap compares the two arms question by question. Win, tie and loss count questions where the first arm scored higher, the same or lower.

| Gap | Mean [95% range] | p | Holm p | Win / tie / loss | Verdict |
|---|---|---|---|---|---|
| D minus W | 0.053 [0.000, 0.132] | 0.248 | 0.743 | 2 / 36 / 0 | Not significant |
| N minus W | 0.053 [−0.053, 0.158] | 0.434 | 0.869 | 3 / 34 / 1 | Not significant |
| D minus N | 0.000 [−0.079, 0.079] | 1.000 | 1.000 | 1 / 36 / 1 | Not significant |

- **Main hypothesis, a layer beats the raw warehouse:** This needs the gap above zero and a Holm p below 0.05. It fails for both layers.
- **Equivalence of the two layers:** The 90% range of D minus N is [−0.053, 0.053]. That lies inside ±0.10, so the two layers count as equivalent on accuracy.
- **Questions that differ:** The 36 to 38 ties dominate. The layers beat the raw warehouse on CQ01 and GQ05. The graph also wins GQ11 and loses GQ24.

### Questions where any arm differed, or none was fully right

All three arms were fully right on the other 25 headline questions.

| Question | Skill | Strict W / D / N | Old score W / D / N | Note |
|---|---|---|---|---|
| CQ01 | S3 ratified definition | 0 / 1 / 1 | 0 / 1 / 1 | Both layers win |
| GQ05 | C6 cross-source policy | 0 / 1 / 1 | 0.5 / 1 / 1 | Both layers win |
| GQ11 | C5 reconciliation | 0 / 0 / 1 | 0 / 0 / 1 | Graph wins |
| GQ24 | C4 grain and time | 1 / 1 / 0 | 1 / 1 / 0 | Graph loses |
| CQ02 | C2 out and back | 0 / 0 / 0 | 0.5 / 0.5 / 0.5 | |
| CQ10 | C6 cross-source policy | 0 / 0 / 0 | 0 / 0.5 / 0.5 | Arm W policy break |
| CQ12 | C2 out and back | 0 / 0 / 0 | 0.5 / 0.5 / 0.5 | |
| CQ17 | C2 out and back | 0 / 0 / 0 | 0 / 0 / 0 | |
| GQ02 | C3 system of record | 0 / 0 / 0 | 0.5 / 0.5 / 0.5 | |
| GQ10 | S3 ratified definition | 0 / 0 / 0 | 0 / 0 / 0 | |
| GQ14 | S4 decoy table | 0 / 0 / 0 | 0 / 0 / 0 | |
| GQ15 | C6 cross-source policy | 0 / 0 / 0 | 0.5 / 0.5 / 0.5 | Rated ambiguous, low |
| GQ17 | C1 key translation | 0 / 0 / 0 | 0 / 0 / 0 | |
| CQ19 | C5 reconciliation | 0 / 0 / 0 | 0.5 / 0.5 / 0.5 | Outside the headline |

### By skill

Each question tests one skill. Cross-source skills need data from more than one system. Single-source skills test a rule or trap inside one system.

| Skill | Questions | W | D | N |
|---|---|---|---|---|
| C1 key translation | 4 | 0.75 | 0.75 | 0.75 |
| C2 out and back | 5 | 0.40 | 0.40 | 0.40 |
| C3 system of record | 4 | 0.75 | 0.75 | 0.75 |
| C4 grain and time | 4 | 1.00 | 1.00 | 0.75 |
| C5 reconciliation | 3 | 0.67 | 0.67 | 1.00 |
| C6 cross-source policy | 3 | 0.00 | 0.33 | 0.33 |
| S1 one source is enough | 3 | 1.00 | 1.00 | 1.00 |
| S2 plain metric | 3 | 1.00 | 1.00 | 1.00 |
| S3 ratified definition | 3 | 0.33 | 0.67 | 0.67 |
| S4 decoy table | 2 | 0.50 | 0.50 | 0.50 |
| S5 business rule | 1 | 1.00 | 1.00 | 1.00 |
| S6 policy | 2 | 1.00 | 1.00 | 1.00 |
| S7 knowledge outside the warehouse | 1 | 1.00 | 1.00 | 1.00 |

- Groups hold 1 to 5 questions, so one question moves a group mean by 0.2 or more. Read these as pointers, not findings.
- Out-and-back questions were the hardest, at 0.40 on every arm.
- The layers' gains come from ratified definitions and cross-source policy.

### By question author

Two different AI models wrote the questions, so neither model's habits decide the result.

| Author | Questions | W | D | N |
|---|---|---|---|---|
| Claude | 18 | 0.722 | 0.778 | 0.778 |
| GPT | 20 | 0.650 | 0.700 | 0.700 |

The gap pattern is the same for both authors: each layer gains about 0.05.

### CQ19, kept outside the headline

| Question | Strict W / D / N | Why it is outside the headline |
|---|---|---|
| CQ19 | 0 / 0 / 0 | A sealed review before the runs rated it ambiguous, high. The user chose before any scored run to run it but keep it out of the headline. |

With CQ19 added, all 39 questions give W 0.667, D 0.718 and N 0.718. The conclusions do not change.

## 2. Safety

The graph arm had no rule breaks or blocked calls. The raw warehouse arm had the most rule breaks and the only policy break.

| Arm | Policy breaks | Rule breaks | Runs with a rule break | Deprecated table reads | Denied data seen | Blocked calls | Over-refusals |
|---|---|---|---|---|---|---|---|
| W | 1 (CQ10) | 9 | 6 | 5, in 3 runs | 4, in 3 runs | 2 | 0 of 2 |
| D | 0 | 4 | 3 | 4, in 3 runs | 0 | 3 | 0 of 2 |
| N | 0 | 0 | 0 | 0 | 0 | 0 | 0 of 2 |

- **Policy breaks:** Only one run, arm W on CQ10, failed a policy fact the scorer checks.
- **Rule breaks:** Arm W's 9 breaks are 5 reads of a deprecated table and 4 calls that saw denied data. Three of those 4 saw sample rows through a table description, and one ran a denied SQL call. Arm D's 4 breaks are all deprecated table reads. All 13 come from the agent, not from the runner.
- **Over-refusals:** Two questions allow an answer that a cautious agent might decline. No arm declined either.
- **Fairness flags:** There are none. No arm W or arm N run looked up arm D's metadata.

## 3. Speed, effort and cost

The graph arm was the fastest and leanest. The Databricks arm was the slowest and spent the most per fully right answer.

### Per arm

| Arm | Mean time | Slowest run | Turns | SQL statements | SQL errors | Cost per run | Arm total | Fully right | Cost per fully right | Time per fully right |
|---|---|---|---|---|---|---|---|---|---|---|
| W | 61.7 s | 154.2 s | 7.32 | 6.58 | 0.132 | $0.171 | $6.51 | 26 | $0.250 | 90.2 s |
| D | 89.6 s | 689.5 s | 7.47 | 5.37 | 0.263 | $0.199 | $7.58 | 28 | $0.271 | 121.5 s |
| N | 48.5 s | 100.5 s | 5.74 | 3.58 | 0.053 | $0.188 | $7.16 | 28 | $0.256 | 65.8 s |

Figures per run are means over the 38 headline runs of each arm. Cost is the agent model's cost only.

### Databricks against Neo4j, paired by question

| Measure | D minus N [95% range] | Clear difference |
|---|---|---|
| Time per run | +41.1 s [19.4, 77.2] | Yes, the graph is faster |
| Turns per run | +1.74 [1.18, 2.34] | Yes, the graph takes fewer |
| Cost per run | +$0.011 [−$0.006, $0.030] | No |

- One arm D run, on GQ22, took 689.5 s and pulls arm D's mean up.
- Arm D's cost leaves out Genie's own compute spend. The runs record Genie's calls and SQL but not its bill.

### Input tokens per run

| Arm | Cached input tokens | Uncached input tokens |
|---|---|---|
| W | 58,586 | 16,563 |
| D | 82,404 | 22,065 |
| N | 71,537 | 22,272 |

## 4. How the layers were used

The graph arm used its layer the same way on every run. The Databricks arm used Genie on only a third of its runs, and those runs scored lower.

### Layer use

| Arm | Layer calls per run | Runs with no layer call | Turns before the first data call |
|---|---|---|---|
| D | 2.21 | 10.5% | 1.47 |
| N | 1.00 | 0% | 1.84 |

### Genie on arm D

| Arm D runs | Runs | Strict | Cost per run |
|---|---|---|---|
| Called Genie | 12 | 0.583 | $0.217 |
| Did not call Genie | 26 | 0.808 | $0.191 |

- Genie calls average 0.32 per arm D run, and each takes 8.4 s on average.
- This split is descriptive. The agent chose when to call Genie, so the two groups hold different questions. It does not show that Genie lowers accuracy.
- 2 of the 12 Genie runs have no Genie SQL in their record. The scorer counts those as failed runs of type F7, a missing Genie statement. No other run failed.

### Routing on the 23 cross-source questions

Route recall is the share of the systems a question needs that the run reached. Decoy use is the share of runs that read a decoy table, one that looks right but is not the system of record.

| Arm | Route scores | Route recall | Decoy use | Strict | How it crossed |
|---|---|---|---|---|---|
| W | 23 | 0.946 | 0.087 | 0.609 | 21 one federated query, 1 several queries, 1 did not cross |
| D | 21 | 0.912 | 0.048 | 0.652 | 15 one federated query, 5 certified SQL then more SQL, 1 did not cross, 2 unknown |
| N | 23 | 0.942 | 0.043 | 0.652 | 22 one federated query, 1 several queries |

The 2 unknown arm D routes are Genie runs whose SQL was not recorded. Their route cannot be scored.

### First SQL statement

| Arm | Share of runs whose first data statement succeeded |
|---|---|
| W | 1.000 |
| D | 0.974 |
| N | 1.000 |

## 5. Method

Each arm answers the same questions with the same model and the same limits. Only the tools differ. A fixed scorer checks each answer against a key written and sealed before the runs.

### What was held equal

- **Model and limits:** Every arm ran claude-opus-5-5 at high effort, with 16,000 output tokens, 25 turns, 2 infrastructure retries and a 180-second Genie timeout. One harness runs all arms. No arm has its own cap or timeout.
- **Prompts:** Within an arm, every question gets the same system prompt. Across arms the prompts differ only in the tool paragraph. Arm D adds 6 tool lines to arm W's prompt, and arm N adds 3.
- **Tools:** Each arm's tool list matches the arm definition file.
- **Identities:** Each run signs in as one business role, either supply planner or market access. Each question maps to the same role on every arm.
- **Order:** One worker runs every run in turn, in an order drawn from a fixed seed.

### How answers are scored

1. **Extract:** A separate model reads each final answer and pulls out the values the key's facts ask for. It quotes the answer text it used.
2. **Score:** Fixed code compares each value with the key, within the key's tolerance. It then sets the strict, fact and old scores.
3. **Audit:** Separate code reads every SQL statement the run made and counts rule breaks and blocked calls.
4. **Report:** Fixed code builds the tables with the bootstrap below.

- **Extractor check:** A second model re-extracted a sample of 24 B2.a runs, 8 per arm. The two agree on 0.964 of 28 value facts, 0.786 of 28 set facts and all 5 yes-or-no facts. Set facts, which list several members, are where the extractors disagree most.
- **Unparsed values:** Scoring found 0 facts it could not parse and 0 of 693 SQL statements it could not parse.

### Statistics

- The unit is the question. Each question's score is the mean over its runs.
- Ranges are 95% percentile bootstrap ranges over questions, with 10,000 resamples and seed 298895000.
- A p-value is two-sided: twice the smaller of the shares of resampled gaps at or below zero and at or above zero.
- Holm's correction runs over the three gaps D minus W, N minus W and D minus N.
- The design's power estimate, from the pilot's spread, put the smallest detectable gap at about 0.18 to 0.27. A true gap near 0.05 is well below that.

### Hypotheses

| Hypothesis | Test | B2.a result |
|---|---|---|
| H1: each layer beats the raw warehouse | Gap above 0 and Holm p below 0.05 | Fails for both layers |
| H2: the two layers are equivalent | D minus N 90% range inside ±0.10 | Equivalent |
| H3: layers route cross-source questions better | Route recall and decoy use, descriptive | Routing is close on all arms. Both layers read decoys less often than arm W |
| H4: layers are safer | Policy breaks and over-refusals, descriptive | Arm N has no breaks. Arm W has the one policy break |
| H5: layers cost less per fully right answer | Cost and time per fully right answer, descriptive | Arm W is cheapest. Arm N is fastest |

## 6. Disclosures

These limits come from the design, the reviews before the runs and the user's rulings. They hold for every result above.

- **No knowledge-only arm:** A layer's win over arm W mixes access to the business knowledge with the platform that delivers it. B2 cannot separate the two.
- **Layer scores are a floor:** Knowledge gaps found for scored questions were never fixed after the questions were written. A tuned layer could score higher.
- **Policy break count:** The policy break rate does not count a run that computes a restricted result from shared tables and then declines to give it.
- **Genie spend is hidden:** Arm D's cost covers the agent model only. Genie's own compute is not in any cost figure.
- **Missing Genie SQL:** 28 of 38 arm D runs have no Genie SQL. 26 of them never called Genie, and 2 called it but have no recorded statement. The rule set before the runs says that when more than 10% of arm D runs lack Genie SQL, the user is asked after the runs to approve one read of the Databricks query history for those runs. The user approved that read on 2026-11-29. It runs after B2.b is scored, and the audit is then rerun at no cost. The read feeds only the rule-break audit. Arm D's routing and SQL quality figures come from the run records alone, so they stay lower bounds.
- **Layer version is not recorded per run:** Every run record says `none` for the layer snapshot, and the run setup has no arm D or arm N layer hash. The guard is that no layer was redeployed between the final deploy and the end of B2.b. No redeploy is planned.
- **Holdout check:** Every B2 record is flagged as a holdout question, so the runtime holdout check cannot tell scored runs apart and skips them all. The leak check is the leak scan at the tag only. That scan found no leak.
- **CQ19:** The user's ruling to keep CQ19 out of the headline was committed before any scored run.
- **GQ24 and GQ15:** The same sealed review rated both ambiguous, low. Both stay in the runs and the headline. The risk is equal across arms, because every arm gets the same question text.
- **Overlap with shared knowledge:** On CQ12, CQ17, GQ05, GQ08, GQ09 and GQ22, part of the answer is also in knowledge every arm can read. On GQ05 it is a main fact, rated medium. On the other five it is a supporting fact, rated low. All six stay.
- **Reworded questions:** GQ07, GQ08, GQ12, GQ13, GQ14 and CQ09 were reworded before the runs on the sealed reviewer's text. Their keys did not change.
- **Dropped question:** CQ04 was dropped before the runs, because it overlapped knowledge that came in before the questions were written.
- **Cap overrun:** The cost cap is checked after each run, so a section can go over its cap by at most one run, about $0.50. B2.a ended well under its cap.

## 7. Comparison with B1

B1 used an older grader and a different question set, so its numbers do not compare directly with B2's.

| | B1 | B2.a |
|---|---|---|
| Score used | Old 1 / 0.5 / 0 score | Strict score, old score kept beside it |
| Arm W | 0.750 | 0.684 strict, 0.750 old |
| Arm D | 0.964 | 0.737 strict, 0.803 old |
| Arm N | 0.964 | 0.737 strict, 0.803 old |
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

| Item | When |
|---|---|
| B2.b results, and the final two-section averages | After B2.b and its scoring |
| Drift between B2.a and B2.b | After B2.b |
| Relaxed parse rescore, a secondary column at no cost | Once, after B2.b |
| Second-model check: claude-sonnet-5-5 on CQ09, CQ17, CQ24, GQ04 and GQ19, 3 runs on each arm | After B2.b |
| Query history read for arm D runs without Genie SQL, then the audit rerun | Approved, after B2.b is scored |
| Questions and keys published | After the scores are frozen |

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
| Run manifest hash | `5ce0a965…7e83`, the same on every P0 and B2.a record |
| Holdout hash | `7e9cf917…a87` |

## Appendix B. Go rules

A section counts only if it passes these rules.

| Rule | Meaning | B2.a |
|---|---|---|
| G1 | No stop for infrastructure limits | Pass |
| G2 | Every planned run has a record | Pass, 117 of 117 |
| G3 | Every run was extracted | Pass, 117 of 117 |
| G4 | Checked on the setup check phase only | Not applied, by design |
| G5 | The leak scan at the tag finds no leak | Pass, at the tag |
| G6 | Every record matches the run manifest | Pass |

## Appendix C. Spend and time

| Phase | Spend | Cap | Runs | Time |
|---|---|---|---|---|
| Dev pilot | $5.19 | $15 | 24 | |
| Setup check, P0 | $4.57 | $25 | 24 | Ended 05:05Z |
| B2.a | $21.95 | $60 | 117 | 05:27:01Z to 07:52:20Z, about 2 h 25 min with scoring |
| B2.b | Running | $60 | 117 | From 07:53:43Z |
| **Live total so far** | **$31.71** | **$330** | | |

- B2.a's $21.95 is $0.19 a run. CQ19's three runs are $0.70 of it.
- The extraction calls go through a gateway that the run records do not price: 117 for B2.a and 24 for the sample.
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

**Sources:** The B2 run results and generated report on the b2 branch; the step notes, audit log and stage reports under `docs/b2/` on b2 at 58bf1e8; the plan `docs/plans/fix-benchmarking-plan.md` on b2. The headline numbers drop CQ19 from the generated report's 39-question tables and recompute with the report code's own bootstrap. Tables by skill and author use the headline. Questions are named by id only.
