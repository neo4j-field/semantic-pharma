# B2 pre-tag review findings

The setup findings are Phase 2b, and the question findings are Phase 2c. Phase 2b of [b2-pretag-review.md](b2-pretag-review.md). toq's subagent ran the review read-only at b2 92e23cc. b2 0f7ee58 differs from it only in docs. toq checked S-1 to S-5 and S-7 in the code. S-6 is partly checked, and S-8 to S-11 rest on the subagent's reading only. S-1 came out of the 2a gap review early.

daz and toq settled every setup ruling below. daz ruled the question items alone, and the user ruled the three medium rewords. The question section lists only the id, class, severity and verdict for each question. The reasoning and the reword text stay in the sealed review folder.

## Summary

| Id | Severity | Area | Ruling | Where |
|---|---|---|---|---|
| S-1 | Critical | Scoring | Fix before the tag, except point (4) | `s-score-normalize` |
| S-2 | Critical | Go rules | Fix before the tag | `s-section-scope` |
| S-3 | High | Infra limit | Fix before the tag | `s-section-scope` |
| S-4 | High | Resume | Fix before the tag | `s-section-scope` |
| S-5 | High | Spend | Fix before the tag | `s-section-scope` |
| S-6 | High | Prompts | Fix before the tag | `s-prompt-shape` |
| S-7 | Medium | Scoring path | Fix before the tag | `s-schemas-hash` |
| S-8 | Medium to low | Arm D guard | Backlog | After the runs |
| S-9 | Low | Failure check | Fix before the tag | `s-section-scope` |
| S-10 | Low | Extract spend | Backlog | After the runs |
| S-11 | Low | Temperature | Backlog | After the runs |

Two items are critical and four are high. S-7 and S-9 ride along on branches that are already open.

## Critical and high

**S-1, critical: The scorer drops correct numbers that come back as text.**
- **Problem:** `compare.py` fails any fact with an absolute or relative tolerance unless the extracted value is a number. The extractor's `_Value` allows text, and it returns text when the answer has units, commas or a percent sign. In the pilot, this caused the only D and N disagreement. It also failed one percent answer on every arm, and it hit 4 more dev questions. Strict scores are understated on every arm, and the D and N gap in the pilot is noise.
- **Related problems in the same fix:**
  - `extract.py` needs a quote to appear word for word in the answer, so list facts pulled from answer tables are dropped.
  - `_member` in `compare.py` folds case only, so Unicode hyphens in pack ids fail.
  - `route.py` traces only the certified `.sql` files, so a read of a metric view counts toward no table.
- **Ruling:** Branch `s-score-normalize`, with fixture tests first.
  - A fact with a numeric tolerance is compared as a number. Numeric strings get a deterministic parse that strips separators and trailing units. A percent is read by the fact's declared unit. With no declared unit, or with more than one number in the string, the fact fails and is logged.
  - `_member` folds NFKC and Unicode dashes.
  - Set quotes are checked per member.
  - `route.py` maps metric views to their source tables.
  - The check is an offline rescore of the stored pilot extract, logged before and after. A paid re-extract needs a daz ruling. The lead reports whether the C-1 B1 rescore must be redone to stay comparable.
- **02:48Z, point (4) cut, settled with toq:** The metric view mapping needs an import past the `scoring-arm-neutral` contract, and the scope fence lets `pyproject.toml` only lose lines. It is must-fix before the report, as a committed mapping file that `route.py` reads, with a test against the compiled metric views. The fix is an offline rescore at $0. Until then arm D route recall and decoy use are marked undercounted. Details are in the plan's Phase 3 rulings.

**S-2, critical: The go rules are scored per phase, not per section.**
- **Problem:** `report.py` calls `planned_runs(phase)`, which covers both B2.a and B2.b. After B2.a, all 120 B2.b runs count as unfinished, so G2 always fails. Design 10.5 then makes the lead resume from the reserve, or stop. G1 has the same scope: its limit is 24 for 240 runs, not 12 per section.
- **Ruling:** Branch `s-section-scope`. The go rules are scored per phase and replicate, with planned runs and records filtered by replicate.

**S-3, high: The infra limit is phase-wide.**
- **Problem:** `bench.py` passes the phase's 240 planned runs, and the records hold every attempt in the phase. B2.b inherits B2.a's infra count.
- **Ruling:** Branch `s-section-scope`. The count and the limit are per section.

**S-4, high: A run that used up its retries pins the next start to the same section.**
- **Problem:** `pending_runs` returns the first unfinished replicate, and `finished_ids` in `plan.py` excludes infra-only runs. The next start reruns B2.a's dead runs with 3 more attempts each, charged to B2.a's cap, and B2.b never starts on its own. Nothing in the code accounts for the reserve.
- **Ruling:** Branch `s-section-scope`.
  - An exhausted run counts as done for moving to the next section. G2 still fails it, and design 10.5 handles the resume.
  - A resume is an explicit `run --resume <section>`, with an extra cap of at most the $50 reserve.
  - A two-section fixture test is required. P0 has one section, so P0 cannot test this.

**S-5, high: Infra attempts record no cost.**
- **Problem:** `runner.py` replaces a failed run with an infra-error record and drops the tokens already spent. That undercounts the cap stop and the cost table, most on arm D because of its Genie calls.
- **Ruling:** Branch `s-section-scope`. Keep the partial usage if it fits in about 30 lines. If not, each infra attempt is charged the section's mean run cost toward the cap, and the report discloses it. This is log and go on, not a stop.

**S-6, high: The prompts break the design's one prompt shape.**
- **Problem:** `design.md` says no strategy hints, and every prompt ends with the same final-answer section. In `prompts.py`, the final-answer rule sits inside the base text, and each arm's paragraph follows it. The arm paragraphs also carry hints:
  - W says to explore the schemas carefully.
  - N says to start with one `get_context` call, to start from a similar past answer, and to write SQL only against the tables the context names.
  - D says to start with one `genie_ask` call, gives the same past-answer hint, and says to prefer certain tables.
  
  The D and N hints are close to parallel. W's differ, and the design forbids all of them.
- **Ruling:** Branch `s-prompt-shape`.
  - Each arm paragraph becomes one line per tool purpose.
  - The final-answer rule moves to a shared closing block.
  - A test checks that two rendered prompts differ only in the tool paragraph.
  - P0 is the first run on the new prompts. The pilot is not rerun, and the report states that it used the old prompts.
  - If the user keeps the old prompts, the report must disclose the breach, and the final-answer block still moves last.

## Medium and low

**S-7, medium: Scoring is not bound to the sealed questions folder.**
- **Problem:** The scoring CLI takes any schemas folder, and the B1 holdout default is still live in `scoring_files.py`. A wrong folder scores without any warning.
- **Ruling:** Branch `s-schemas-hash`, moved from `s-score-normalize` at 02:40Z. It starts after `s-section-scope` merges, because it changes calls in a test file that branch owns. A check of about 10 lines hashes the schemas folder against the sealed hash in the manifest and refuses a mismatch. b2 plans drop the B1 default. The builder also counts SQL statements that parse in neither dialect in the pilot records, since `_statements` in `compare.py` reads no tables from them and could miss a policy read.

**S-8, medium to low: The arm D guard checks only row filters.**
- **Problem:** `governance_check.py` compares only row-filter exclusions between the deployed and hand-written files. Masks are checked live only from the deployed compile, tables are keyed by bare name, and there is no non-empty check.
- **Ruling:** Backlog. C-3 deployed and checked the masks live, and the files freeze at the tag.

**S-9, low: The consecutive-failure check uses `==`.**
- **Ruling:** Branch `s-section-scope`. The check in `plan.py` becomes `>=`.

**S-10, low: Extraction spend is not charged to the section cap in code.**
- **Problem:** Only `--max-calls` limits it.
- **Ruling:** Backlog. The lead adds extract spend to the run log by hand.

**S-11, low: No temperature is set.**
- **Problem:** Every arm gets the API default, so the arms match, but the value is not pinned.
- **Ruling:** Backlog, with one line in the report.

## Question review

seq, a review-only session, read all 48 sealed questions against the author-view data and the knowledge the layers can see. 33 questions have no finding. seq confirmed that every reword can be answered by the existing key unchanged. Each one changes only the question text. Readings, keys, tolerances, misreadings and trap notes stay the same. No reword hits the leak scan at b2 1a9685a.

| Id | Class | Severity | Verdict | Ruled by |
|---|---|---|---|---|
| CQ04 | Answer in knowledge, a G5 leak | High | Drop blind | daz |
| GQ07 | Ambiguous | High | Reword, key unchanged | daz |
| GQ08 | Ambiguous | High | Reword, key unchanged | daz |
| GQ12 | Ambiguous | High | Reword, key unchanged | daz |
| CQ09 | Ambiguous | Medium | Reword, key unchanged | User |
| GQ13 | Ambiguous | Medium | Reword, key unchanged | User |
| GQ14 | Ambiguous | Medium | Reword, key unchanged | User |
| GQ05 | Answer in knowledge | Medium | Keep, disclosed in the report | daz |
| CQ12 | Answer in knowledge | Low | Keep, disclosed in the report | daz |
| CQ17 | Answer in knowledge | Low | Keep, disclosed in the report | daz |
| GQ08 | Answer in knowledge | Low | Keep, disclosed in the report | daz |
| GQ09 | Answer in knowledge | Low | Keep, disclosed in the report | daz |
| GQ22 | Answer in knowledge | Low | Keep, disclosed in the report | daz |
| CQ18 | Ambiguous | Low | Keep | daz |
| GQ11 | G5 hit on a data value | None | Cleared | daz |

- **CQ04:** Shared knowledge from before B2 authoring holds the answer to a near-identical computation. It is 1 of the 6 drops allowed.
- **CQ18 and GQ20:** Both are the known key-check fails on POL-IC-03 from BLK-26, which were not reopened.
- **Codex questions:** GQ07, GQ08, GQ12, GQ13 and GQ14 were written by Codex, so their rewords are Claude fallback rewords, logged in table 19.
- **Answer in knowledge:** The kept questions overlap legitimate shared knowledge. The report lists them as a disclosed overlap.
- **The fix round:** It drops CQ04 and applies the 6 rewords. Then it runs the validator, one live key check and the reseal. The key check passes at 45 of 47, with only CQ18 and GQ20 failing.
- **No finding:** CQ01 to CQ03, CQ05 to CQ08, CQ10, CQ11, CQ13 to CQ16, CQ19 to CQ24, GQ01 to GQ04, GQ06, GQ10, GQ15 to GQ21 except GQ20, GQ23 and GQ24.

## Not checked

- Certified-query matching in `route.py`.

## Checked and fine

- Model, effort, turns, tokens, timeouts and workers are equal across arms.
- Each role has its own principal and Genie identity.
- The question order is seeded.
- The per-section cap is by replicate.
- There are 40 scored ids, with no dev overlap.
- The caps match the approval.
- G6 counts all attempts.
- There is one Genie space, per O-23.
- The strict and old score formulas match the design.
- Genie SQL counts as agent SQL.
- The extractor is blind, with E1 to E3.
- The arm D guard fails closed.
- The Aura reset checks the instance id.
- `deploy_layers` runs in order.
- Arm N writes no memory.
