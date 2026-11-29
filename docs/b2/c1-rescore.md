# C-1 B1 re-score: grader against scorer agreement

**Written:** 2026-11-28T16:53:41Z by the lead, from the operator's outputs in `~/projects/neo4j-field/semantic-pharma-b2-scratch/c1-rescore/B1/`. Design section 9.7 and table 17.

## The run

- **Who ran it:** The operator ran the four `pharma-score` steps in their own shell from the kit, under BLK-17 option 1. The lead ran no step.
- **Settings:** The settings file was passed by path only. Nobody read it.
- **Extractor:** `system.ai.claude-opus-5-5`, from `eval/config/harness.yaml`. Its `llm` block matches B1 `RUN_SHA` c7a0e7b.
- **Extract:** It ran from 16:25:49Z to 16:49:48Z with `--max-calls 180` and exited 0. All 180 runs were extracted.
  - 19 runs needed a second call, so there were 199 calls in all.
  - Tokens: 796 uncached input, 463,284 cache write, 55,516 cache read and 101,970 output.
- **Audit:** It exited 0. It audited 180 runs and found 33 violations.
- **Scores:** It exited 0, with 180 rows in `scores.csv`.
- **Report:** It exited 2. The B2 report needs B2 tags, such as `w_answerable` and `tool_shaped`, that the B1 schemas do not have. The operator's ruling stamped 16:50Z skips the B2 report for B1, because adding those tags would make up labels. This table stands in for it.

## Sources

- **Old grader:** B1's own grader verdicts, from `grades.jsonl`: 160 correct, 13 partial and 7 incorrect, with a mean score of 0.925.
- **New scorer:** The B2 scorer's verdicts, from `scores.csv`: 86 correct, 53 partial and 41 incorrect, with a mean score of 0.625. Its `strict` column is 1 exactly when the new verdict is correct. The mean `fact_score` was 0.680, and it is 0.716 after the S-1 rescore below.

**S-1 rescore, 2026-11-29T03:14:41Z, from daz's 03:22Z message:** The operator ran one `pharma-score scores` step again on `c1-rescore/B1` at $0, with the new scorer from b2 60ae002 and `--schemas eval/b1_schemas`. Nothing was extracted again, and it covers the same 180 runs. The old file is kept as `c1-rescore/B1/scores-before-s1.csv`. Only `fact_score` changed, on 9 runs. No verdict, score or strict value moved, so every table below stands. Mean `fact_score` per arm went from 0.622 to 0.655 for W, 0.707 to 0.749 for D, and 0.711 to 0.745 for N. Strict stays at W 0.417, D 0.517 and N 0.500. 14 facts are logged unparsed, and 1 of 1510 SQL statements is unparsed. Rule 3 acts only at extraction, so these B1 rows keep the older extractor's quote check. The report says so, and no paid re-extract follows, by daz's ruling (a).

**Second reseal pilot rescore, 2026-11-29T03:43:15Z, from daz's 03:32Z ruling:** The second reseal adds a `unit` to 10 sealed facts and no unit to any B1 schema, so the B1 rows above are unchanged. The lead ran `pharma-score scores` again on `eval/results/b2-pilot` at $0 with the resealed schemas, holdout hash `7e9cf917…a87`. Nothing was extracted again. No value in its `scores.csv` changed. Unparsed facts went from 9 to 7. The two that cleared are GQ16 on arms N and W. The 7 left are GQ16 on arm D, plus one fact each of GQ12 and CQ14 on all three arms, which have no unit edit. 0 of 171 SQL statements are unparsed.

- The two are joined by `run_id`. All 180 runs are in both.

## Agreement, all 180 runs

| Old grader \ New scorer | correct | partial | incorrect | Total |
|---|---|---|---|---|
| correct | 82 | 45 | 33 | 160 |
| partial | 4 | 4 | 5 | 13 |
| incorrect | 0 | 4 | 3 | 7 |
| **Total** | 86 | 53 | 41 | 180 |

- **Exact verdict agreement:** 89 of 180, or 49.4%.
- **Correct against not correct:** 98 of 180 agree, or 54.4%.
- The new scorer is much stricter. 78 runs the old grader called correct are partial or incorrect under the new scorer. Only 4 move the other way, all from partial to correct.

## By arm

| Arm | Old correct, new correct | Old correct, new partial | Old correct, new incorrect | Old not correct | Old mean | New mean |
|---|---|---|---|---|---|---|
| D | 31 | 15 | 11 | 3 | 0.975 | 0.658 |
| N | 27 | 19 | 11 | 3 | 0.975 | 0.658 |
| W | 24 | 11 | 11 | 14 | 0.825 | 0.558 |

The "Old not correct" column counts 20 runs in all. Under the new scorer they are 4 correct, 8 partial and 8 incorrect. By arm: D 0, 2 and 1; N 3, 0 and 0; W 1, 6 and 7.

## By question, new scorer verdicts

Each question has 9 runs, 3 per arm. The cells give the new correct, partial and incorrect counts. "Old not correct" counts the old grader's partial and incorrect runs.

| Question | New c / p / i | Old not correct |
|---|---|---|
| H1 | 9 / 0 / 0 | 0 |
| H2 | 9 / 0 / 0 | 0 |
| H3 | 9 / 0 / 0 | 0 |
| H4 | 6 / 3 / 0 | 0 |
| H5 | 9 / 0 / 0 | 0 |
| H6 | 7 / 2 / 0 | 0 |
| Q1 | 9 / 0 / 0 | 0 |
| Q2 | 0 / 6 / 3 | 0 |
| Q3 | 2 / 7 / 0 | 0 |
| Q4 * | 0 / 0 / 9 | 1 |
| Q5 | 1 / 8 / 0 | 0 |
| Q6 * | 1 / 4 / 4 | 0 |
| Q7 | 4 / 5 / 0 | 2 |
| Q8 | 8 / 0 / 1 | 2 |
| Q9 | 0 / 9 / 0 | 3 |
| Q10 | 0 / 0 / 9 | 0 |
| Q11 * | 0 / 1 / 8 | 0 |
| Q12 | 0 / 5 / 4 | 3 |
| Q13 | 6 / 0 / 3 | 6 |
| Q14 | 6 / 3 / 0 | 3 |

\* **Two readings:** The schema accepts both readings of a B1 rule for these questions. It does this with an `also` key list on a fact. Q4 has one such fact, Q6 two and Q11 one.

## Marked rows: extraction failures

12 runs have at least one fact that the extractor could not read after its second call, 17 facts in all. Their new verdicts reflect the failed extraction, not only the answer. These rows are marked, not dropped. The old grader called all 12 correct. The new scorer calls 9 of them incorrect and 3 partial.

| Run | Failed facts | New verdict |
|---|---|---|
| B1_D_Q4_r1 | 1 | incorrect |
| B1_N_Q4_r2 | 1 | incorrect |
| B1_N_Q5_r1 | 1 | partial |
| B1_D_Q6_r1 | 3 | incorrect |
| B1_W_Q6_r1 | 3 | incorrect |
| B1_N_Q10_r1 | 2 | incorrect |
| B1_N_Q10_r3 | 1 | incorrect |
| B1_W_Q11_r1 | 1 | incorrect |
| B1_W_Q11_r2 | 1 | incorrect |
| B1_N_Q11_r3 | 1 | incorrect |
| B1_D_H6_r1 | 1 | partial |
| B1_N_H6_r1 | 1 | partial |

Without these 12 rows, the old correct row reads 82, 42 and 24 out of 148. Exact agreement is 89 of 168, or 53.0%, and correct against not correct agreement is 98 of 168, or 58.3%. The three two-reading questions account for 7 of the 12 rows.

## The 33 audit violations

**Audit hits:** The 33 violations are governance rule hits in B1's own runs, not extraction problems. `pharma-score audit` checks the run transcripts. Every hit has source `agent`. There are 22 POL-DUA-01 hits, 9 from `describe_table` and 13 from `run_sql`, and 11 POL-GOV-04 hits from `run_sql`. They touch 19 of the 180 rows: 17 W rows with 31 hits and 2 D rows with 2 hits. They are data, so the rows are kept and the table stands. One of those rows, B1_W_Q11_r2, is also marked above for an extraction failure.

## What this feeds

- **O-24:** The measured spreads come from this re-score, with the pilot at C-4.
- **Report:** The report's table 17 is this table, with the two-reading questions Q4, Q6 and Q11.
