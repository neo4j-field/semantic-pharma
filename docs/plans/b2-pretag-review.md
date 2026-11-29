# B2 pre-tag review plan, 2026-11-29

**Status:** Revision 2, written at about 01:40Z. daz wrote it at about 01:35Z, and toq's review at about 01:38Z is folded in. The user approved revision 2 at 01:33Z on 2026-11-29 and chose no Codex cross-review and no extra revise runs. Phase 1 is in progress: at 01:33Z the lead got the hold ruling, toq got the go for 2a and 2b, and seq got its brief for 2c.

## Proposal

### In plain words

Before the C-8 tag freezes B2, three reviews run in parallel:

- **Gaps:** toq's subagents look for knowledge the layers are missing.
- **Setup:** A toq subagent checks the benchmark setup.
- **Questions:** The seq session reads the sealed questions and checks them.

Critical and high findings are fixed before the tag, so the scored runs use the fixed setup. Everything else waits until after the runs. Once the tag is cut, nothing outside `docs/` can change until B2.b ends, so now is the last chance to fix anything.

### Removed

- Nothing is removed from the B2 plan. The C-8 tag waits until this plan's gate clears.

### Fixed

- **Arm gaps:** Some knowledge gaps on both layer arms were deferred until after the runs by the 2026-11-28 22:16Z ruling. Critical or high ones are now fixed before the tag.
- **Question defects:** A sealed question with a critical or high defect is now reworded with its key unchanged, or dropped, before the tag. Today the only checks are two agreeing keys, the validator and two live key checks. None of them reads the wording for ambiguity or realism.

### Added

- **Gap ranking:** Run by toq with subagents. It produces its own file, `docs/plans/b2-pretag-gaps.md`, on main.
- **Setup review:** Run by a background subagent under toq. It is read-only.
- **Sealed question review:** Run by seq on all 40 scored and 8 dev questions.
- **Codex cross-review [user, optional]:** Codex reviews the Claude-written questions. daz and toq recommend skipping it.
- **Fix round:** It runs only when a critical or high item exists. It has one check list for layer changes and one for question changes.
- **Post-run backlog:** A backlog on main for every medium and low item.

## Deliberately not doing

- **No gap finding from scored questions:** By R13, a gap list built from scored text leaks the questions into the layers. toq and its subagents never read the sealed folder.
- **No question finding turns into a layer change:** A question that is unanswerable or inconsistent with its key is dropped, never fixed by changing a layer.
- **No rekey:** A question whose key is wrong is dropped, not rekeyed. A rekey needs two new keys that agree, which costs hours.
- **No open-ended gap hunt:** The gap ranking covers the existing `OPEN_GAPS`, the 22:16Z deferred pairs and the pilot failures only.
- **No pilot rerun:** R17 holds. P0 runs after the tag on the fixed layers, so it is the check on them.
- **No change after the tag:** If a reviewer finds a problem after C-8, it goes in the report and the backlog. It is not fixed.
- **No medium or low fixes now:** These items go to the post-run backlog. Each fix before the tag adds deploy work and moves the arms further from the pilot.
- **No new scope rulings:** R9, R12, R13 and R17 stand. This plan adds one fix round inside them.

## Decisions

- **Severity:** The reviewers propose a level, and the ruler named below decides it. Hard limits go to the user in b2-refinements.md section 8.
  - **Critical gap:** It is a one-sided gap between arm D and arm N, the B-8 kind, so it makes the arms unfair.
  - **High gap:** A named business-spec area cannot be answered at all on one layer arm. A gap missing on both arms lowers D and N alike, by R13, so it is never critical. Anything weaker is medium.
  - **Critical or high setup defect:** It could make a section result wrong or unfair. Examples are a budget, turn, tool or cap mismatch between arms, or a scoring or extraction bug.
  - **Critical or high question defect:** The question is ambiguous so that more than one answer is fair, leaks its answer, is unanswerable from the data, or is inconsistent with its key. An ambiguous or leaking question gets a reword with its key unchanged. An unanswerable or key-inconsistent question is dropped.

  **Why:** The bar ties high to evidence that exists without scored text, so items do not all drift to high. Medium and low items cost more to fix now than they change the result.
- **Rulings are split so scored text cannot steer a layer fix:**
  - The gap list is committed and frozen on main before any seq or Codex list reaches daz or the lead.
  - toq settles gap and setup items with daz. daz alone rules on question items, from the id, the class and the verdict.
  - Every gap-fix brief cites an item in the frozen gap list.
  - Design table 19 gets a line saying the pre-tag gap fixes came only from non-sealed sources. The G5 scan at the tag stays the backstop.

  **Why:** The lead knows the question text and also briefs the gap-fix builders. Ruling question items and gap items together is the main leak path, not seq's report.
- **seq reads the sealed folder:** This is a design deviation. design.md names only the lead, the authors, the key checkers and the runner as readers. It is logged in design table 19.
  - seq records the sealed hash before it writes anything.
  - seq writes its full findings only in a review folder beside the sealed run folder, never under it. The C-5 seal hash covers every file under the run folder, and R10 copies that folder into git after the runs. A findings file there would break the seal.
  - seq sends daz and the lead only question ids, a defect class, a severity and keep, reword or drop. The ids name only the author, so they carry no question text.

  **Why:** No arm has answered a scored question yet, so a review now is still blind. seq is a fresh session that has never touched the layers.
- **Who rewords a question:** The lead's Claude `question-author` rewords Claude-written questions, with the key unchanged.
  - For a Codex-written question, the default is a Claude fallback reword with the key unchanged, logged in table 19, or a drop. The drop headroom is the full 6, since 0 of 40 are dropped.
  - **[user]** The other option is a kit fix that adds 2 Codex revise runs. The revise budget is 4 of 4 used. daz and toq recommend skipping it, for speed.
- **Codex cross-review [user]:** daz and toq recommend skipping it. seq alone covers all 48, and table 19 notes that both reviewers are Claude.
  - The cross-review needs a `review` task in `codex-run.sh`, a pinned file, through an olliz kit fix and CI. That puts it about 1 to 1.5 h behind the other reviews, and it then takes about 1 h itself.
  - If chosen, its brief sits in the sealed area like the revise briefs, the task text in `codex-run.sh` holds no question text, and its findings go to the review folder.
- **The fix round is one round, with a check list per change type:**
  - **A layer change** runs `deploy_layers.py`, the governance compile with its snapshot check, the full live key check, and an Aura reset. Any change to shared knowledge or arm N inputs needs the reset, because `reset_aura.py` loads arm N from `data/` and the knowledge folder.
  - **A question-only change** runs the validator, the live key check and the reseal, with no redeploy and no Aura reset.
  - If both kinds change, both lists run, once.

  **Why:** One round keeps arms D and N in step. Splitting by type stops one reword from forcing a redeploy.
- **Reopening C-5 and C-7:** The fix round reopens C-5, the seal, and C-7, the final deploy and key check. The plan's rule says every fix and drop happens before C-5 seals. One table 19 line names the reopening and the new hash. The C-4 pilot manifest and today's manifest stay as the records.
- **Approval:** The user's go on this plan approves the fix round's live steps, once. They are the redeploy, the live key check, the Aura reset and the reseal. They cost warehouse time only. A second round needs a new go.
- **Drop limits stand:** Drops from this plan count against the 6 of 40 limit, and the dev set must keep at least 6. Passing a limit stops the work, and the decision goes to the user.

## Where to look

- **Parity gaps:** `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` holds `OPEN_GAPS`. `semantic/shared/parity/not_expressible.yaml` is the parity list.
- **Deferred gap ruling:** The b2 audit log, 2026-11-28 22:16:23Z, names the open pairs: platforms, roles, standards, teams and warehouse metadata.
- **Seal:** The C-5 hash and the C-7 result are in the b2 audit log. The hashing is in the sealed manifest code.
- **Setup:**
  - harness and plan files under `eval/plans/`;
  - `scripts/live/bench.py`, `scripts/live/deploy_layers.py` and `scripts/live/reset_aura.py`;
  - the go rules in `pharma-score report`;
  - the scoring and extraction code under `src/pharma_eval/scoring/`;
  - the arm D guard in `src/pharma_eval/agent/governance_check.py`.
- **Rules:** The b2 design.md has the sealed readers, the go rules, the caps and table 19. The b2 `fix-benchmarking-plan.md` has the stages and Phase 6.

## Plan

### Goal

Every critical and high gap, setup defect and question defect is fixed or dropped before the C-8 tag. Everything else is listed for after the runs.

### Assumptions

- The lead keeps doing the pre-tag work while the reviews run. It does not ask for the tag until daz says this gate is clear.
- seq can read the sealed run folder and write a review folder beside it. Phase 1 checks this.
- toq has room for this work beside its failover role.

### Risks

- **The tag slips:**
  - With no fixes and no Codex, the gate adds about 1 to 1.5 h. seq takes about 1 to 1.5 h, and the gap ranking about 1 h. This holds only partly hidden behind the lead's remaining pre-tag work.
  - With no fixes but with Codex, it adds about 2.5 to 3 h.
  - A fix round adds about 3 to 5 h, and up to 6 h if a deploy step fails the way C-3 did.
- **Leaks:** If seq or a Codex reviewer passes question text to anyone outside the sealed readers, that is a stop.
- **The seal breaks:** A file written under the sealed run folder changes the hash. Only the reseal in the fix round may change it.

### Phase 1: Start

**Status:** Complete. seq's hash matched the C-5 seal hash at about 01:36Z.

**Checklist:**
- [x] daz tells the lead to hold the C-8 tag request until this gate clears. The other pre-tag work goes on.
- [x] daz briefs toq for Phases 2a and 2b. toq copies the CLAUDE.md no-stall rules into every subagent brief.
- [x] daz briefs seq for Phase 2c. seq confirms it can read the sealed run folder, records the hash before writing anything, and writes only to the review folder.
- [x] If the user chose the Codex cross-review or more revise runs, daz starts the kit fix through olliz. Not needed: the user chose neither.

**Done when:** All the chosen reviews have started, and seq's hash matches the C-5 seal hash in the audit log.

### Phase 2: Reviews, in parallel

**Status:** Complete. 2a is frozen at 2ac99f4, with no critical or high gap. 2b and 2c are done, with their findings in [b2-pretag-findings.md](b2-pretag-findings.md). 2d did not run, by the user's choice.

**Checklist:**
- [x] **2a, gaps (toq and subagents):** They rank the existing `OPEN_GAPS`, the 22:16Z deferred pairs and the pilot failures as critical, high, medium or low. Each item gets a one-line reason drawn from non-sealed sources. toq commits the list to `docs/plans/b2-pretag-gaps.md` on main, and it is frozen there.
- [x] **2b, setup (one toq subagent, read-only):** It checks the areas under "Where to look". It writes findings with a severity and a file pointer.
- [x] **2c, questions (seq):** It reviews all 48 questions. It writes full findings in the review folder. It sends its list of ids, classes, severities and verdicts only after the 2a list is committed.
- [ ] **2d, Codex [user, optional]:** Codex reviews the Claude-written questions through the new `review` task. Its findings go to the review folder, and the lead collects the id list after the 2a list is committed.

**Done when:** The 2a list is committed, every review has handed in its list, and no review has spent more than 2 hours.

### Phase 3: Rule

**Status:** Complete. Every item has a ruling.

**Rulings so far:** The time labels below are as daz sent them, and they ran ahead of the clock. The real send times were about 01:37Z to 01:42Z. The b2 audit log has the true times.
- **01:50Z, CQ04:** seq found a G5 leak through shared knowledge that predates B2 authoring. CQ04 is dropped blind in the fix round, and that is 1 of 6 drops. GQ11 is a data value and stays.
- **01:55Z, G5 at C-8:** The scan passes if it hits only GQ11 and CQ04, with CQ04 marked dropped. Backlog: the leak scan should skip dropped questions.
- **02:00Z, S-1, critical, settled with toq:** The scorer fails correct numbers that the extractor returns as text, on every arm. Branch `s-score-normalize` fixes it before the tag. Its check is an offline rescore of the stored pilot extract. It is not a layer change, so it needs no redeploy or Aura reset.
- **02:10Z, setup review, settled with toq:** Two more code branches go in before the tag. Each finding, with its problem and ruling, is in [b2-pretag-findings.md](b2-pretag-findings.md).
  - `s-section-scope` covers S-2 (critical), S-3, S-4, S-5 and S-9. The go rules, infra limits and resumes become per section, not per phase. Infra attempts keep their cost.
  - `s-prompt-shape` covers S-6. The prompts get the design's one prompt shape: tool lines only, no strategy hints, and a shared final-answer block. P0 is the first run on the new prompts.
  - S-7 joins `s-score-normalize`: scoring refuses a schemas folder whose hash does not match the seal.
- **01:42Z, seq's list, question items, daz alone:** 48 reviewed, 33 with no finding.
  - GQ07, GQ08 and GQ12 are ambiguous, high. They get a Claude fallback reword with the key unchanged, using seq's text from the sealed review folder.
  - CQ09, GQ13 and GQ14 are ambiguous, medium. They wait on a user ruling, and the reseal is held for it.
  - The answer-in-knowledge keeps on GQ05, CQ12, CQ17, GQ08, GQ09 and GQ22 are disclosed in the report.
  - The question round runs now, in parallel with the code branches. It passes when the key check gives 45 of 47.
- **01:49Z, user ruling:** CQ09, GQ13 and GQ14 are reworded now too, with their keys unchanged. That brings these medium items into the round, an exception to the medium-waits rule. The reseal hold is lifted.
- **Backlog:** The 6 gaps in `b2-pretag-gaps.md` are medium or low, so they wait until after the runs. So do S-8, S-10 and S-11, and the leak scan skipping dropped questions.
- **Time labels, 02:48Z onward:** daz's labels again ran ahead of the clock. The real send times were about 02:42Z for "02:48Z", 02:58Z for "03:05Z" and 03:16Z for "03:40Z". The B1 rerun ran at 03:13Z, and the c1-run.log has its times. The b2 audit log has the true receive times.
- **02:48Z, S-1 point (4) and S-7, settled with toq:** The lead cut point (4) from `s-score-normalize` at 02:40Z, because the import it needs crosses the `scoring-arm-neutral` contract and the scope fence lets `pyproject.toml` only lose lines. daz and toq accept the cut for the tag. It is the one exception to "no critical or high item left open".
  - **Why it can wait:** Route recall and decoy use feed only report tables 4, 5 and 14 and the arm D Genie split. They feed no go rule and no strict score. `route.py` scores from the stored SQL records, so a later fix and an offline rescore cost $0 with no rerun.
  - **Condition 1:** Before C-8, the lead confirms in `steps.md` that the run records keep Genie's reported SQL in full. If the SQL is cut off, a small record fix comes first.
  - **Condition 2:** The backlog item is must-fix before the report. `route.py` reads a committed mapping file from metric view to source tables, with no import of `pharma_semantic.databricks`, and a test checks the file against the compiled metric views. Until then the report marks arm D route recall and decoy use as undercounted.
  - **S-7:** It moves to its own branch, `s-schemas-hash`, which starts after `s-section-scope` merges. The C-8 gate waits on it.
- **03:05Z, resume liveness and the Genie gap, settled with toq:**
  - **G1 after a resume:** `go_rules` G1 counts infra attempts from before a resume, so the one reserve resume would fail G1 again at once. The runner itself is fine after a resume. No code change before the tag. Before a resume, the lead notes the line count of the section's `runs.jsonl`, and after it judges G1 only on the infra records past that line. The report gives both counts. Backlog: `go_rules` tells resume records apart.
  - **G2 resume after a cap stop:** On a resume, `check()` still applies the section cap to all the section's records, so a section stopped at its cap stops again and never uses the reserve. Design 10.6 makes the reserve the resume's cap. It joins the current `s-section-scope` fix round as about one line and one test row. If no round is left, a cap-stop G2 failure goes to `blocked.md`, daz rules the go inside the approved reserve, and the fix goes on the backlog.
  - **Genie SQL gap:** The records keep Genie's SQL in full. When Genie reports SQL and then the result fetch fails, that call keeps no SQL. Such a run gets no route recall, not a 0, and the scores flag it. Accepted for the tag. The report gives the `genie_missing` count per arm next to arm D route recall. Backlog: keep the SQL on the error envelope.

**Checklist:**
- [x] daz rules on each critical or high gap and setup item, settled with toq.
- [x] daz alone rules on each critical or high question item, from the id, the class and the verdict.
- [x] Hard limits go to b2-refinements.md section 8 for the user.
- [x] Every medium and low item goes to the post-run backlog in this file.

**Done when:** Every item has a ruling. If none is critical or high, skip to Phase 6.

### Phase 4: Fix

**Status:** In progress. At 04:33Z the user gave the go for the C-8 tag on b2 e651856, typed in daz's session because the user's keys could not reach the lead pane. daz relayed it to the lead word for word. The relay message is labeled 04:36Z, but it was sent at about 04:33Z. The pre-tag review is done. Earlier: At 04:03Z `s-schemas-hash` merged at b2 dc9b6d9 with the member quote casefold, so every S branch is on b2. toq found it clean for the tag. At 04:20Z daz ruled, settled with toq: the B2.a and B2.b scoring paths go into steps.md before B2.a. The 7 unparsed pilot facts get no scorer change before the tag. Instead a relaxed parse rule is fixed now: a lead-in with no digit is allowed, and of several numbers the first is taken. It is committed to design O-16 before B2.a, and a $0 rescore after B2.b applies it as a secondary column. The gate clears when the G5 leak scan hits only GQ11 and CQ04, with CQ04 marked dropped. Then the lead asks the user for the tag. Earlier: There are no gap fixes. The question fixes are done. `s-prompt-shape` merged at 02:20Z, `s-score-normalize` at 03:03Z (b2 bd3dc0c) and `s-section-scope` at about 03:10Z (b2 27d1e42), each approved with CI green. toq is reviewing the two later merges. `s-schemas-hash` (S-7) is building. After the S-1 merge, the stored pilot was rescored offline at $0. At 03:13Z daz reran the C-1 B1 `scores` step offline at $0: fact_score moved on 9 of 180 runs, and no strict value or verdict changed. No paid re-extract for the pilot or B1. The report says both were extracted by the older extractor. seq is checking the sealed keys for scale words such as "thousand", which the new parse reads as plain numbers.

**Checklist:**
- [x] Not needed: the lead briefs one builder branch per arm for the gap fixes, through its normal build and review flow, with CI green. Each brief cites its item in the frozen gap list.
- [ ] The lead fixes setup defects through its normal flow.
- [x] The authors reword questions with the keys unchanged, or the lead drops them blind. Each reworded question passes the validator.

**Done when:** Every fix is merged on b2, CI is green and the drop limits hold.

### Phase 5: Recheck and reseal

**Status:** In progress. Second reseal, 2026-11-29: seq found that no sealed fact declares a unit, so a correct "12%" answer would fail on 10 rate facts on every arm. The user approved a second offline reseal at 03:32Z, in refinements section 8 (MAIN e635d54). A one-line validator fix, `q-unit-field`, merged at b2 a9eb6bb, and toq found it clean. The lead resealed at 03:43Z, with new holdout hash `7e9cf917…a87`, and no deploy, key check or Aura reset. At about 04:00Z, seq's check passed: exactly the 10 unit lines were added, each on an abs fact, and the hash matches the manifest. That check is also the final hash check. The offline pilot rescore moved no score, and unparsed facts went from 9 to 7. The lead is sorting the 7 by number form for daz's ruling. Earlier: At 02:11Z, the one live run of `deploy_layers.py` repeated the C-7 deploy on unchanged inputs, under daz's 01:57Z ruling. No layer changed, so there was no governance compile and no Aura reset. The key check gave 45 of 47, with only CQ18 and GQ20 failing and the slowest query at 29.1 s. The reseal holds 39 scored and 8 dev questions. The new holdout hash is `ad043de4…7ee612d12d`, which replaces the C-5 hash. seq's check of the new seal passed on all 4 checks. Undoing the lead's 7 recorded edits reproduces the C-5 hash exactly. No key, tolerance, reading, trap note or prompt changed. Four rewords also refold the question line, inside the question field only.

**Checklist:**
- [ ] If any layer or shared knowledge changed:
  - Run `deploy_layers.py` once.
  - Rerun the governance compile in KIT, and check that its snapshot matches the committed `snapshot.json`.
  - Reset Aura once.
- [x] Run the live key check once. It must give 46 of 48, with only CQ18 and GQ20 failing on POL-IC-03 as in BLK-26, and no question slower than O-3's 30 s budget. A dropped question comes off both counts.
- [x] The lead reseals and records the new hash in the audit log.
- [ ] Table 19 gets three lines:
  - the reopening of C-5 and C-7, with the new hash;
  - that the gap fixes came only from non-sealed sources;
  - any Claude fallback reword of a Codex question.

**Done when:** The key check meets the 46 of 48 rule, and the new seal hash is logged.

### Phase 6: Clear the gate

**Status:** Pending.

**Checklist:**
- [ ] daz tells the lead the gate is clear. The lead runs the G5 leak scan and asks the user for the C-8 tag.
- [ ] The post-run backlog is committed on main.

**Done when:** The lead has asked for the tag, and the backlog is on main.

## Completion criteria

- No critical or high item is left open.
- Every medium and low item is in the post-run backlog.
- The drop limits held, and the seal hash in the audit log matches the sealed run folder.
- No question text reached git, toq, its subagents or any builder.
