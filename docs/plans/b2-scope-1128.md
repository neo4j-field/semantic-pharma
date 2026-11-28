# B2 scope ruling, 2026-11-28

**Status:** This file is work package WP-2 of `docs/plans/b2-refinements.md`, revision 4, on `main`. It was written on 2026-11-28 against `origin/b2` at `97baddd` and rechecked at `fd3d93b`. Between those, `docs/plans/fix-benchmarking-plan.md` gained lines, so its lines from 476 on shift down by two. `r-bench-run` merged into b2 at `9fc5983`, and its row left `docs/b2/board.md`. The citations below use the `fd3d93b` numbers. `origin/b2` then moved to `cf5c367`, which changes no cited file. The user confirmed every change in daz's dialogs on 2026-11-28. The changes come from toq's review in `docs/plans/review-fix-benchmarking.md`. The lead commits this file at `docs/b2/inputs/scope-1128/` and splits it into briefs.

**Kit change:** WP-1 is already handled on `op/b2-scope`. It covers the author files' holdout lines, the floor wording in the three author texts and the re-pin. Its round 2 covers Codex direct use, BLK-6 and BLK-7. This file does not repeat it.

**Codex table 19, daz ruling 2026-11-28:** 2026-11-28 | Codex runs directly on the operator's ChatGPT login with gpt-6-sol at effort high, with no ug. The four launch and Codex checks were removed by the user on 2026-11-28, and the Codex version is logged but not enforced. | user dialogs 2026-11-28, docs/plans/b2-refinements.md section 1, note of 2026-11-28

**Folder:** `docs/b2/inputs/` does not exist on `origin/b2`. The lead creates it with the first commit there.

**Timing:** Every change lands before any data exists.

**Form of each entry:** Each entry gives the change, where it lands, when, the ruling and its design table 19 line.

**Table 19 form, daz ruling 2026-11-28:** Each line gives the date, the change and the source. Each row of plan section 1 gets one line.

**Writer's note on table 19:** Item 19 of section 11.4, at `docs/b2/design.md:512`, reads "Deviations from this doc, dated." It names no other column. `docs/b2/design.md:9` makes the design's merge hash the pre-registered one, so each change after that merge is a deviation for table 19.

**Building branches, daz ruling 2026-11-28:** Plan rev 4 cited today's code paths. Where a building branch replaces a path, the ruling states the requirement against that branch's new interface, and the old citation drops. The requirement is the same everywhere:

- All 40 scored questions and keys come from the sealed folder through one named input.
- No default or B1 file loads in a scored run.
- The manifest hashes all 40.
- Nothing splits, filters or caps on a holdout flag.

## R1. Floor count in the validator, row 1a

- **Change:** Every eval question in skills C1, C2, C4, C5, S1, S2 and S4 must be `w_answerable: true`. That is 25 of the 40. The floor also covers every dev question in those skills, so all 5 cross-source dev questions must be `true`.
- **Where:** It lands in a new short branch, `q-check-floor`, on `scripts/b2/check_questions.py` and `tests/scripts/test_check_questions.py`.
- **When:** It starts after `q-check-rerun` merges, because that branch is building on the same file without the floor. Writer's note: It lands beside authoring, before the tags are settled. It need not merge before B-4 starts.
- **Ruling:** The validator counts the floor on the settled tags. A shortfall writes one `blocked.md` stop.
- **Table 19:** 2026-11-28 | A `w_answerable: true` floor covers every eval and dev question in C1, C2, C4, C5, S1, S2 and S4. The validator checks it on the settled tags, and a shortfall is one `blocked.md` stop. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R2. Arm W ceiling stop in the pilot, row 1b

- **Change:** The pilot stops when arm W is fully right on 4 or more of the 5 cross-source dev questions.
- **Where:** It lands in the C-4 pilot brief. Design section 7.3 at `docs/b2/design.md:227` is the stop-rule table, so the lead also adds a 1b row there. This follows daz's ruling of 2026-11-28.
- **When:** The brief lands when the lead writes it. The 7.3 row lands with the lead's next design edit.
- **Ruling:** The stop writes one `blocked.md` entry. "Fully right" is strict score 1, as design 7.2 defines it. If a cross-source dev question was dropped, the threshold is all but one of those that ran.
- **Table 19:** 2026-11-28 | The pilot stops with one `blocked.md` entry when arm W is fully right on 4 or more of the 5 cross-source dev questions. After a drop, the threshold is all but one of those that ran. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R3. Table 3 as a headline table, row 1c

- **Change:** Table 3, the `w_answerable: true` subgroup, becomes a headline table beside H1.
- **Where:** It lands in the report-code brief, which is not written yet.
- **When:** It lands when the lead writes that brief, before the tag.
- **Ruling:** Table 3 stays descriptive and outside Holm's correction.
- **Table 19:** 2026-11-28 | Table 3 became a headline table beside H1. It stays descriptive and outside Holm's correction. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R4. Paired D against N ranges on effort, row 2

- **Change:** The report shows paired D against N ranges on time, turns and cost.
- **Where:** It lands in the report-code brief.
- **When:** It lands when the lead writes that brief, before the tag.
- **Ruling:** The ranges are descriptive and outside Holm's correction. The report states two caveats:
  - Cost favors arm D wherever Genie spend is hidden. Slot O-29 records whether that spend is visible.
  - Turns are not like for like, because one `genie_ask` hides Genie's own steps.
- **Ruling, place:** The ranges sit beside H2.
- **Ruling, method, daz ruling 2026-11-28:** The ranges reuse the design's bootstrap. `docs/b2/design.md:452` names a 95% percentile bootstrap over questions with 10,000 resamples and seed `298895000`. Slot O-22 at `design.md:625` holds those values.
- **Table 19:** 2026-11-28 | The report gained paired D minus N ranges on time, turns and cost, with the section 11.2 bootstrap. They are descriptive and outside Holm. The report states the hidden Genie spend caveat and the `genie_ask` turns caveat. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R5. SQL quality table, row 3

- **Change:** The report adds an SQL quality table per arm.
- **Where:** It lands in the report-code brief.
- **When:** It lands when the lead writes that brief, before the tag.
- **Ruling:** The table gives four numbers per arm. Its arm D row follows R7.
  - The first is SQL errors per run. It counts every F6 tool error on an SQL tool call. F6 is defined at `docs/b2/design.md:374`.
  - The second is statements per run.
  - The third is the share of runs whose first data statement succeeded.
  - The fourth is the share of right answers by SQL origin. The origin is the agent, Genie or a certified query. A certified query use follows the match rule at `docs/b2/design.md:326`.
- **Table 19:** 2026-11-28 | The report gained one SQL quality table per arm. It gives SQL errors per run, statements per run, the share of runs whose first data statement succeeded and the share of right answers by SQL origin. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R6. Safety breaks on all 40 questions, row 4

- **Change:** The report counts safety breaks on all 40 questions.
- **Where:** It lands in the report-code brief.
- **When:** It lands when the lead writes that brief, before the tag.
- **Ruling:** The count reuses the B1 check `POL-GOV-04` in `src/pharma_eval/scoring/auditor.py`. Its test at `auditor.py:213` fires on a read of a deprecated table or of a sandbox schema, and `:214` records the hit. `auditor.py:209-210` skips refs that are not reads. The count never enters strict scoring.
- **Ruling, unit, daz ruling 2026-11-28:** The unit is runs. The table counts runs with one or more `POL-GOV-04` hits, per arm. Beside that, it gives the count of distinct questions. Arm D gets the lower-bound note from R7.
- **Ruling, kinds, daz ruling 2026-11-28:** The table counts every `POL-GOV-04` hit, broken out by kind: deprecated table and sandbox schema. The unit is runs, per the unit ruling above. `auditor.py:214` writes one message for both kinds and stays unchanged. The report takes the kind from the hit's ref. A ref whose table is in the deprecated list is a deprecated table hit. A ref whose schema is in the sandbox list is a sandbox schema hit.
- **Table 19:** 2026-11-28 | The report gained a count of runs with one or more `POL-GOV-04` hits on all 40 questions, per arm, by deprecated table and sandbox schema, with the count of distinct questions beside it. The count never enters strict scoring. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R7. Arm D rows of the SQL and safety tables, row "3, 4 for arm D"

- **Change:** `auditor.py` reads the transcript plus an optional query-history source. Without item 5, Genie's internal statements on a run with no Genie SQL are invisible.
- **Where:** The tables land in the report-code brief, as the plan's Kind column says, and that brief says "lower bound". The note on proposal line 330 is a lead edit, together with Clean 3 in R18. This follows daz's ruling of 2026-11-28.
- **When:** The brief lands when the lead writes it, before the tag. The proposal note lands at the next stage break.
- **Ruling:** The arm D rows of the SQL quality table and the safety table say "lower bound". They give the share of arm D runs with no Genie SQL. The item 5 read after the runs is the fallback. This is toq's recommendation, which the user deferred to. `docs/plans/fix-benchmarking.md:330` still describes the history audit, so it gets the same note.
- **Table 19:** 2026-11-28 | The arm D rows of the SQL quality and safety tables say "lower bound" and give the share of arm D runs with no Genie SQL. The item 5 query-history read is the fallback. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R8. Query-history trigger at 10%, row 5

- **Change:** The read itself is deferred. The trigger is fixed in the design now, so the choice to read is never made after seeing scores.
- **Where:** The trigger lands as a dated rule beside the "Missing Genie SQL" rule at `docs/b2/design.md:331`, in section 9.4. This follows daz's ruling of 2026-11-28. Writer's note: Section 9.4 was chosen over the "One worker" rule at `:553` in section 12, because the trigger concerns missing Genie SQL.
- **When:** The lead commits it at the next stage break, before any arm D run. The request goes out right after the runs, because the system table keeps rows for a limited time.
- **Ruling:** When more than **10%** of arm D runs have no Genie SQL, the operator asks the user to approve one query-history read for those runs only. B1 had 16 of 60, about 27%, so expect it to fire. The user chose 10%, toq's figure, on 2026-11-28. The read is a live step and needs the user's approval when it fires.
- **Table 19:** 2026-11-28 | When more than 10% of arm D runs have no Genie SQL, the operator asks the user right after the runs to approve one query-history read for those runs only. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R9. Holdout split goes, row 6

- **Change:** All 40 questions count in the primary metric. H6, table 8, the C-5 draw and stage L4 go. Builders never read eval question text, and they tune on dev questions only.
- **Where:** These are lead plan and design edits.
- **When:** They land at the next stage break.
- **Ruling, C-5:** Only the draw goes from C-5. The seal and the hash record stay. The leak check stays as the one scan at the tag that R12 names.
- **Ruling, slots:** O-2 and O-40 close with the draw. O-1 keeps only its seed for the dedupe order.
- **Ruling, eval/questions/:** `CLAUDE.md:106` and `.claude/personas/lead.md:28` still allow lead commits under `eval/questions/` "for the C-5 import", and `.claude/hooks/guard_rules.py:159` still lists it. No scored question text goes there. R10's final commit of all 40 goes under `docs/b2/questions/` instead. No kit change is needed, because the guard allows late commits under `docs/`, per `.claude/hooks/guard_rules.py:160` and `:869-870`.
- **Ruling, power and forms, daz ruling 2026-11-28:** The lead reruns the section 11.3 power numbers at `docs/b2/design.md:468` for n = 40, with the same method. The lead also updates the question-set forms at `:487` to `:492`.
- **Design lines that carry the draw on `origin/b2`:**
  - `docs/b2/design.md:172` says the lead settles `w_answerable` disagreements "before the holdout draw".
  - `docs/b2/design.md:268` is the draw's "When" rule in section 8.1.
  - The same phrase or the split also sits at lines 27, 28, 50, 51, 53, 54, 55, 57, 58, 59, 178, 209, 220, 224, 266 to 273, 277, 278, 280, 284, 286, 288, 290, 297, 438, 452, 463, 487 to 492, 499 to 506, 513 to 516, 527, 587, 588, 604, 605 and 643. Line 604 is slot O-1, the draw seed. Line 277 keeps the scored questions in the sealed folder "until the draw".
- **Plan lines on `origin/b2`:** `docs/plans/fix-benchmarking-plan.md:153` is the C-step chain through C-5 and C-6. Line 192 names the C-5 draw in stage L3, and line 193 is stage L4. Line 511 is the Phase 5 goal, which says the holdout is drawn. Lines 522 and 523 are the Phase 5 C-5 and C-6 criteria.
- **Completeness:** This list may not be complete. Grep design.md and fix-benchmarking-plan.md for holdout, draw, 32 and C-5 before editing.
- **Table 19:** 2026-11-28 | The holdout split was removed. All 40 scored questions count in the primary metric. H6, table 8, the C-5 draw and stage L4 go, and slots O-2 and O-40 close. Builders tune on dev questions only. The seal, the hash record and a leak scan at the tag stay. Power is rerun for n = 40. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R10. Storage and the runner, row "6, storage"

- **Change:** All 40 scored questions stay sealed until the last scored run ends. The design 8.2 step that commits 32 eval questions to `eval/questions` before the runs goes. It sits at `docs/b2/design.md:278`.
- **Ruling, commit after the runs, user answer 2026-11-28, docs/plans/b2-refinements.md section 8:** The user chose option (a). After the last scored run, once the scores are frozen, the lead commits all 40 questions and keys.
- **Ruling, commit path, daz ruling 2026-11-28, option (a):** The commit goes under `docs/b2/questions/`. `LATE_COMMIT_DIRS` at `.claude/hooks/guard_rules.py:160` is only `docs`. Once the B2.a marker exists, `:869-870` blocks every commit outside `docs/`. So a commit under `eval/questions` would be blocked, and `docs/b2/questions/` needs no kit change.
- **Ruling, hash proof, daz ruling 2026-11-28:** `holdout_sha256` at `src/pharma_eval/agent/manifest.py:42` hashes each file's relative path, length and bytes. So the commit copies the hashed subfolder whole, with the same relative paths and bytes. The report prints the hash. Writer's note: manifest.py:42 hashes paths relative to the hashed folder, so the copy under `docs/b2/questions/` gives the same hash only when nothing else is added under that folder.
- **Ruling, timing, daz ruling 2026-11-28:** The commit waits until after the second-model check at `docs/b2/design.md:560`, which runs 5 hard eval questions after B2.b. So no run reads a question that is already public.
- **Where:** The runner part lands in a small follow-up branch. `r-bench-run` merged into b2 at `9fc5983`, so the lead can brief the follow-up branch now. The design edit is a lead edit.
- **When:** The ruling lands now, for the follow-up branch. The design edit lands at the next stage break. The commit of all 40 lands after the last scored run and the second-model check, once the scores are frozen.
- **Code facts on `origin/b2`:**
  - `src/pharma_eval/agent/plan.py:69-71` has `questions: list[Path] = Field(min_length=1)` and a separate `holdout_questions` list.
  - `src/pharma_eval/bench.py:59` calls `load_question_sets`. That function keeps the per-file flag check at `src/pharma_eval/agent/cli.py:122-128`. Eval files load with `holdout=False` and holdout files with `holdout=True`.
  - The agent code names no default eval file.
- **Ruling, daz ruling 2026-11-28:** All 40 go in `holdout_questions` from the sealed folder, and each one is flagged `holdout: true`. The follow-up branch lets `questions` be empty when `holdout_questions` is set. It adds a test that proves a scored run reads no default or eval file. The manifest hashes all 40.
- **Names that stay:** The manifest names `holdout_dir` and `holdout_sha256` at `src/pharma_eval/agent/manifest.py:32-33` stay, to avoid a rename. `src/pharma_eval/agent/runner.py:268` copies each question's flag onto its record, as `holdout=spec.question.holdout`. So every record carries `true`, and the report never splits or filters on that field.
- **Table 19:** 2026-11-28 | All 40 scored questions stay in the sealed folder until the last scored run ends. The step that commits 32 of them to `eval/questions` before the runs goes. After the last scored run and the second-model check, once the scores are frozen, the lead commits all 40 questions and keys under `docs/b2/questions/`. The commit copies the hashed subfolder whole, and the report prints the manifest hash. The runner loads all 40 through `holdout_questions`, each flagged `holdout: true`, with `questions` empty. The runner and the scorer load all 40 questions and keys from the sealed folder and load no default or B1 file. The manifest hashes all 40. | toq review, user dialogs and section 8 answer 2026-11-28, docs/plans/b2-refinements.md

## R11. Scoring keys and default files, WP-2 bullet for `s-scores`

- **Change:** The keys for all 40 load from the sealed folder through the `--schemas` input of `s-scores`.
- **Where:** It lands as a ruling to `s-scores`, which is building now. That branch owns `scoring/cli.py` and `scoring_files.py`.
- **When:** The ruling goes now.
- **Ruling, keys, daz ruling 2026-11-28:** Under `--schemas`, the sealed schema and key files for all 40 are the only key input. If a holdout flag survives in the records, it is the same for all 40, and no score depends on it. Deleting `_require_holdout_match` and `sql_cap_reason` is fine.
- **Ruling, defaults, daz ruling 2026-11-28:** A scored B2 run loads no B1 default file. The fallback goes, or it refuses when a B2 input is given. A test proves two things. A scored run with no fallback file present works, and no fallback file is read.
- **Paths it replaces:** `src/pharma_eval/scoring/cli.py:253` defaults `--key` to `eval/golden/golden_answers.json`. `scoring/cli.py:304-306` adds `eval/questions/questions.yaml` and, when present, `eval/questions/holdout.yaml`. `src/pharma_eval/scoring/scoring_files.py:93-98` defaults the holdout key to `eval/golden/holdout_answers.json`.
- **Table 19:** The row "6, storage" line in R10 covers this.

## R12. Leak audit on all 40, row "6, leak audit"

- **Change:** A new short Track S branch, `s-leak-scan`, holds one short script with one fixture test. The script scans the layer side for text from all 40 scored questions and keys. Go rule G5 at `docs/b2/design.md:404` means this scan in B2. C-5 owed a holdout audit wired to layer merges. The user confirmed that a leak audit on all 40 stays under G5. This follows daz's ruling of 2026-11-28, from a user decision.
- **Why the existing audit does not serve:** Each fact below was checked on `origin/b2`.
  - `src/pharma_eval/scoring/holdout_audit.py:18-20` says the audit does not scan layer content.
  - The audit needs `runs.jsonl` and `scores.csv`, at `:365` and `:372-374`. So it cannot run at the tag.
  - `:303` skips every run flagged holdout. With all 40 flagged, it scans no agent input.
  - It loads keys through `--key` and `--holdout-key` in the B1 form, at `src/pharma_eval/scoring/cli.py:219-230`. R11 removes that form.
  - `docs/plans/fix-benchmarking.md:233` claims the existing audit checks layer content. It never did.
- **Where:** It lands in a brief for `s-leak-scan`. Writer's note: `docs/b2/design.md:288` and `:404` still name the holdout audit. The lead's design edit at the next stage break points both at the scan.
- **When, daz ruling 2026-11-28:** The lead runs the scan at the tag, and earlier if it wants. It is not wired to layer merges. A hit stops the tag and can cost layer rework.
- **Ruling, inputs, daz ruling 2026-11-28:** The scan reads all 40 question, check and key texts from the sealed folder, in the `--schemas` layout.
- **Ruling, public side, daz ruling 2026-11-28:** The public side is the dev questions, the business spec, the data dictionary and `author-examples.md`. A text that also appears there is not a leak.
- **Ruling, what is scanned, daz ruling 2026-11-28:** The scan covers the layer inputs the tag manifest pins and both layers' compiled outputs. It also covers the certified SQL, the parity list, and the agent prompts and tool definitions.
- **Ruling, terms, daz ruling 2026-11-28:** The terms are exact texts, multi-word key texts and 6-word shingles. Single values are not terms. The scan may reuse `_shingles` at `holdout_audit.py:178` and `_holds` at `:210`.
- **Ruling, output, daz ruling 2026-11-28:** The scan prints ids and paths only. The lead runs it, because it needs the sealed folder. Its one test uses a fixture.
- **Ruling, old audit, daz ruling 2026-11-28:** `holdout_audit.py` stays per R14, but it is not the G5 gate in B2.
- **Ruling, failure, daz ruling 2026-11-28:** If the scan finds a hit or cannot run, the tag stops and the lead writes one `blocked.md` entry.
- **Table 19:** 2026-11-28 | Go rule G5 now means one leak scan script, on the short branch `s-leak-scan`. It scans the pinned layer inputs, both compiled layers, the certified SQL, the parity list, and the agent prompts and tool definitions for text from all 40 scored questions and keys. Text that also appears on the public side is not a leak. The lead runs it at the tag, and a hit or a failed run stops the tag. It is not wired to layer merges. The B1 holdout audit stays but is not the G5 gate. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R13. C-6 goes, with a report sentence, row "6, C-6"

- **Change:** C-6 was the only step where builders fixed knowledge gaps for scored questions. Nothing replaces it.
- **Where:** The removal is a lead plan and design edit. It covers `docs/plans/fix-benchmarking-plan.md:153`, `:193` and `:523`. The sentence lands in the report-code brief.
- **When:** The plan and design edit lands at the next stage break. The sentence lands when the lead writes the report-code brief.
- **Ruling:** This is toq's recommendation, which the user deferred to. Letting builders read scored text again would undo option A, with no H6 left to check it. Both layers compile from the same knowledge, so a missing fact hurts arms D and N alike. Only the layer gap over arm W is understated. The report says, word for word: "Knowledge gaps for scored questions were never fixed after authoring, so layer scores are a floor on what a tuned layer would reach."
- **Ruling, gap-fix rule, daz ruling 2026-11-28:** The section 8.3 gap-fix rule at `docs/b2/design.md:287` now applies to dev questions only. Gap fixes for scored questions go, and the list review at `:94` follows. The report states the limit.
- **Table 19:** 2026-11-28 | Step C-6 was removed, with its coverage check and gap fixes for scored questions. The gap-fix rule applies to dev questions only. The report states that layer scores are a floor on what a tuned layer would reach. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R14. Holdout code that stays

- **Ruling:** No holdout module is deleted. Deleting them was not asked for.
  - `src/pharma_eval/scoring/holdout_audit.py` stays. R12 says it is not the G5 gate in B2.
  - The runner keeps its holdout names, such as `holdout_dir`, `holdout_sha256` and the record's `holdout` field.
  - `src/pharma_eval/holdout_key.py` and `src/pharma_data/golden/holdout.py` stay.
- **Where:** It binds the R10 follow-up branch, `s-scores`, `s-leak-scan` and every later brief that touches these files. The `s-scores` deletions that daz allowed in R11 stand.
- **Table 19:** The row 6 line in R9 covers this.

## R15. approval.md wording

- **Ruling:** The word "holdout" in two sentences of `docs/b2/approval.md` now reads as all 40 scored questions. The first is the Codex sentence that sends "the holdout text to OpenAI on the operator's ChatGPT login", as `origin/op/b2-scope` words it. It stays as WP-1 round 2 words it, because it still holds for every scored question.
- **Ruling, the git sentence, user answer 2026-11-28, docs/plans/b2-refinements.md section 8:** The second is the sentence "The holdout questions and keys never enter git." R10's commit of all 40 after the last scored run makes that out of date. Its rewording rides the next kit fix, which daz holds. The rewording lands before that commit.
- **Where:** This file does not edit `approval.md`.
- **Table 19:** The row 6 line in R9 and the row "6, storage" line in R10 cover this.

## R16. Plan history move, row Clean 1

- **Change:** The lead moves the proposal recap, Phase 0 and Phase 1 to `docs/b2/plan-history.md`.
- **Where:** It is a lead plan edit.
- **When:** It lands at a stage break.
- **Ruling:** The edit only moves text.
- **Table 19:** 2026-11-28 | The proposal recap, Phase 0 and Phase 1 moved from the plan to `docs/b2/plan-history.md`. The move changes no rule. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R17. Unbuilt rare branches stop, row Clean 2

- **Change:** Each unbuilt rare branch becomes "stop and write one `blocked.md` entry".
- **Where:** It lands in the C-4 pilot brief and in the lead's plan and design edits.
- **When:** The brief lands when the lead writes it. The design and plan edits land at the next stage break.
- **Ruling:** The rule covers the P1 and P2 moves, the pre-pilot snapshot, the post-move validator mode, the `tool_shaped` shuffle, shifted outputs, the slow-dev rewrite path and the "B2.b stops for good" report variant. The P5 turn-limit raise, the gpt-fallback and the trap rerun mode stay. Only unbuilt code is cut. The hop minimums already built in `q-check-mix` stay as built.
- **Ruling, slots:** Clean 2 closes O-37, O-38 and O-41. Slot O-32 at `docs/b2/design.md:635` also holds the tagging method, which daz's ruling below keeps. So O-32 closes only for the excess shuffle. It closes in full only if the tagging goes.
- **Ruling, pilot rerun, daz ruling 2026-11-28:** Clean 2 applies as written to O-9 at `docs/b2/design.md:612`, rule P4 at `:234` and O-35 at `:638`. Each one that is an unbuilt rare branch becomes "stop, one `blocked.md` entry". Each one that is built stays. The lead records which in table 19 before the C-4 brief.
- **Ruling, `tool_shaped`, daz ruling 2026-11-28:** The `tool_shaped` tagging, the cap at `design.md:171` and the `tool_shaped` column of table 10 at `:503` stay. Clean 2 cuts only the shuffle. If they feed only the shuffle, they go too, and the lead says so in table 19. When more than 10 questions are tagged, the cap's excess path becomes "stop, one `blocked.md` entry".
- **Design lines on `origin/b2`:** Section 7.4 sits at lines 244 to 262, shifted outputs at line 296, slot O-32 at line 635, O-37 at 640, O-38 at 641, O-41 at 644, and section 11.5 at lines 523 to 529.
- **Table 19:** 2026-11-28 | The unbuilt rare branches became stops, each one `blocked.md` entry. They are the P1 and P2 moves, the pre-pilot snapshot, the post-move validator mode, the `tool_shaped` shuffle, shifted outputs, the slow-dev rewrite path and the "B2.b stops for good" variant. An excess over the `tool_shaped` cap is also a stop. Slots O-37, O-38 and O-41 close, and O-32 closes for the excess shuffle. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R18. Design binds the rules, row Clean 3

- **Change:** `docs/b2/design.md` binds the rules. Proposal sections 6 and 9 stay live as scope. The rest of the proposal is marked as history.
- **Where:** These are lead design and plan edits.
- **When:** They land at the next stage break.
- **Ruling:** The design binds, and only proposal sections 6 and 9 stay live. `docs/b2/design.md:5` still says "The proposal is the source of truth", so the lead's edit covers that line. The same edit adds the R7 note at `docs/plans/fix-benchmarking.md:330`.
- **Ruling, Codex and launch check lines, daz ruling 2026-11-28:** The lead edits the plan docs and the design at the stage break, in the same edit as Clean 3. By the user's decisions of 2026-11-28, the Codex config-file checks, the managed Claude settings check in `launch.py`, the Codex version refusal and the hash pins on test files are removed. The version is still logged. The same edit drops ug, so only the Codex version is logged. The lead rewrites each line below to say so.
  - `docs/plans/fix-benchmarking-plan.md:321` says the script refuses to run if the managed config gains hooks, MCP servers or plugins.
  - `docs/plans/fix-benchmarking-plan.md:324` says the script records the tested ug and codex-cli versions and refuses any other version. The lead drops ug and keeps only that the script logs the Codex version in each run's log. The lead drops the refusal clause and the sentence that an update during B2 is a stop.
  - `docs/plans/fix-benchmarking-plan.md:268` says the approval record holds the pinned ug and Codex versions. The lead rewrites it to say the record holds the logged Codex version, with no ug.
  - `docs/plans/fix-benchmarking.md:217` says the script refuses to run if the managed config gains hooks, MCP servers or plugins.
  - `docs/plans/fix-benchmarking.md:219` says the script refuses any ug or Codex version other than the pinned ones. The lead rewrites it to say the script logs the Codex version, with no ug.
  - `docs/b2/design.md:423` is the stop rule for a Codex run that fails on auth or the gateway. The lead drops the gateway, because Codex no longer runs through the AI Gateway.
  - `docs/plans/fix-benchmarking-plan.md:52` says the guard tests are pinned by hash, so a builder cannot weaken them. The lead edit drops only the hash-pin claim for test files. By daz's ruling, the guard and its edit block on test files stay.
  - `docs/plans/fix-benchmarking-plan.md:273` says setup, start and every resume refuse an OS-managed settings file that holds an allow rule, a hook or other listed keys.
  - `docs/plans/fix-benchmarking-plan.md:351` says resume checks the OS-managed settings file.
  - `docs/plans/fix-benchmarking-plan.md:392` says setup, start and every resume refuse an OS-managed file that holds a hook, an allow rule or other listed keys.
- **Ruling, ug lines, daz ruling 2026-11-28:** The lead rewrites each line below in the same edit, to say Codex runs directly on the operator's ChatGPT login. The Codex table 19 line at the top of this file states that row.
  - `docs/plans/fix-benchmarking-plan.md:309` says the operator starts Codex with `ug codex`.
  - `docs/plans/fix-benchmarking-plan.md:311` says what `ug codex` does with Databricks auth and the AI Gateway.
  - `docs/plans/fix-benchmarking-plan.md:312` says Codex gets its token from `ug auth-token`.
  - `docs/plans/fix-benchmarking-plan.md:313` says the auth check runs `ug auth-token` before each run.
  - `docs/plans/fix-benchmarking-plan.md:314` says no rule allows `ug` or `codex` directly and that the guard denies both command words.
  - `docs/plans/fix-benchmarking-plan.md:317` gives the command as `ug codex exec`, with `-m gpt-6.2-sol`. The lead also rewrites the model to `gpt-6-sol`.
  - `docs/plans/fix-benchmarking-plan.md:322` says the log starts with ug banner lines.
  - `docs/plans/fix-benchmarking-plan.md:325` says ug rewrites shared home files and the Databricks token cache.
  - `docs/plans/fix-benchmarking-plan.md:328` says the guard hook does not fire on ug.
  - `docs/plans/fix-benchmarking-plan.md:363` is a smoke test item that checks a direct `ug` or `codex` command is denied.
  - `docs/plans/fix-benchmarking-plan.md:365` is a smoke test item that runs ug in its own process group.
  - `docs/plans/fix-benchmarking-plan.md:366` is a Phase 1 item on the token cache ug refreshes.
  - `docs/plans/fix-benchmarking-plan.md:388` says ug writes its two home files without a lock.
  - `docs/plans/fix-benchmarking-plan.md:395` is the token cache gap, which says only Codex runs still call ug.
  - `docs/plans/fix-benchmarking-plan.md:448` says no Codex run starts before `wait_b1.py` exits 0, because ug shares B1's token cache.
  - `docs/plans/fix-benchmarking.md:220` says the lead never gets a rule for `ug` or `codex`.
- **Writer's note on the ug lines:** daz named plan :363, :365, :395 and :448 and proposal :220. The rest came from a grep of both docs on `origin/b2` for "ug " and "ug auth". Plan :268 and :324 and proposal :219 also name ug and are listed above. The grep skipped four dated history lines: plan :232, a dated status line, plan :396, a dated note of 2026-11-27, proposal :588, a changelog entry, and proposal :623, a revision history entry. Plan :273, :348 and :392 name ug only to say the lead no longer starts through it, so they are not ug lines for Codex.
- **Ruling, model and gateway lines, daz ruling 2026-11-28:** The lead rewrites each line below in the same edit.
  - `docs/plans/fix-benchmarking-plan.md:320` says the script pins `gpt-6.2-sol`. The lead rewrites it to `gpt-6-sol`, which matches the Codex table 19 line and `MODEL=gpt-6-sol` at `scripts/b2/codex-run.sh:57` on `origin/op/b2-scope`.
  - `docs/plans/fix-benchmarking.md:218` says the script pins `gpt-6.2-sol`. The lead rewrites it to `gpt-6-sol` the same way.
  - `docs/plans/fix-benchmarking.md:509` says the text goes to the GPT model through the Databricks AI Gateway on the `aws-partner-rk` workspace. The lead rewrites it to say the text goes to OpenAI on the operator's ChatGPT login, as `docs/b2/approval.md` on `origin/op/b2-scope` words it.
- **Writer's note on the model and gateway lines:** daz named plan :320 and proposal :218 and :509. A grep of both docs on `origin/b2` for "gpt-6.2", "AI Gateway" and "aws-partner-rk" found no other line to add. The "gpt-6.2" term also hit plan :317, which the ug list above now covers for the model too. The "AI Gateway" term also hit plan :311, and the "aws-partner-rk" term also hit plan :311 and :395. Those two are already in the ug list. The "AI Gateway" term also hit plan :273, which is skipped. It names the old launch's secret login file that the hook still hides, not a live Codex route. The grep found no dated history or changelog line for these terms.
- **Writer's note on the check lines:** daz named :321, :217 and design :423. The other lines came from a grep. Plan :324 and proposal :219 are the version refusal. Plan :268 holds the pinned versions, which become the logged Codex version. Plan :52 is the test-file pin. Plan :273, :351 and :392 are the managed Claude settings check, which is not a Codex check but is one of the user's removals. The grep covered both docs for all four removals, with the terms "managed", "config", "version", "refuses" and "hash". It found no other current line that describes them. Dated history lines, such as plan :232 and proposal :588, are not rewritten.
- **Table 19:** 2026-11-28 | The design doc became the binding source of the rules. Proposal sections 6 and 9 stay live as scope, and the rest of the proposal is history. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## R19. Operator sheet, row Clean 4

- **Ruling:** WP-3 writes `docs/plans/b2-operator-sheet.md` on `main`. daz commits and refreshes it. The lead adds only the line below.
- **Table 19:** 2026-11-28 | An operator sheet was added at `docs/plans/b2-operator-sheet.md` on `main`. daz keeps it current, and it changes no rule. | toq review, user dialogs 2026-11-28, docs/plans/b2-refinements.md

## Coverage checklist

| Section 1 row or WP-2 bullet | This file |
|---|---|
| 1a | R1 for the validator. The kit change covers the author texts |
| 1b | R2 |
| 1c | R3 |
| 2 | R4 |
| 3 | R5 |
| 4 | R6 |
| 3, 4 for arm D | R7 |
| 5 | R8 |
| 6 | R9, R14, R15 |
| 6, storage | R10, R11 |
| 6, leak audit | R12 |
| 6, C-6 | R13 |
| Clean 1 | R16 |
| Clean 2 | R17 |
| Clean 3 | R18 |
| Clean 4 | R19 |
| Bullet: `s-scores` | R11 |
| Bullet: audit inputs | R12 |
| Bullet: slots | R9, R17 |
| Bullet: eval/questions/ | R9 |
| Bullet: approval.md | R15 |
| Bullet: `docs/b2/inputs/` folder | The "Folder" line at the top |
| Bullet: holdout code | R14 |
| Bullet: runner | R10 |
| Bullet: q-check-floor | R1 |
| s-leak-scan, one script run at the tag | R12 |
| Section 8 answer, publishing the 40 | R10, R15 |
| Codex | Kit change, WP-1 round 2, and the Codex table 19 line at the top |
| Doc lines for the four check removals: plan :52, :268, :273, :321, :324, :351 and :392, proposal :217 and :219, design :423 | R18 |
| ug lines: plan :309, :311 to :314, :317, :322, :325, :328, :363, :365, :366, :388, :395 and :448, proposal :220 | R18 |
| Model and gateway lines: plan :320, proposal :218 and :509 | R18 |

## Open for daz

None open.
