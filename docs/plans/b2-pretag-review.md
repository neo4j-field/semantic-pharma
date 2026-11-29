# B2 pre-tag review plan, 2026-11-29

**Status:** Draft, written by daz at about 01:35Z. It waits for the user's go. The decisions marked **[user]** need the user's choice.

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
- **Question defects:** A sealed question with a critical or high defect is now fixed with its key unchanged, or dropped, before the tag. Today the only checks are two agreeing keys, the validator and two live key checks. None of them reads the wording for ambiguity or realism.

### Added

- **Gap finding:** Run by toq with subagents. It produces a ranked gap list on main.
- **Setup review:** Run by a background subagent under toq. It is read-only.
- **Sealed question review:** Run by seq on all 40 scored and 8 dev questions.
- **Codex cross-review [user, optional]:** Codex reviews the Claude-written questions.
- **Fix round:** A fix round with one redeploy, one live key check and one Aura reset, held only when a critical or high item exists.
- **Post-run backlog:** A backlog on main for every medium and low item.

## Deliberately not doing

- **No gap finding from scored questions:** By R13, a gap list built from scored text leaks the questions into the layers. toq and its subagents never read the sealed folder.
- **seq never talks to the gap finders:** seq's findings can change or drop a question. They never become a layer change.
- **No rekey:** A question whose key is wrong is dropped, not rekeyed. A rekey needs two new keys that agree, which costs hours.
- **No change after the tag:** If a reviewer finds a problem after C-8, it goes in the report and the backlog. It is not fixed.
- **No medium or low fixes now:** These items go to the post-run backlog. Each fix before the tag adds a redeploy and moves the arms further from the pilot.
- **No new scope rulings:** R9, R12, R13 and R17 stand. This plan adds one fix round inside them.

## Decisions

- **Severity:** The reviewers propose a level, and daz rules on it, settled with toq. Hard limits go to the user in b2-refinements.md section 8.
  - **Critical gap:** It makes a whole business area unanswerable on arm D or arm N, or it makes the arms unfair.
  - **High gap:** It likely hits several questions in one skill area, judged from the dev questions, the pilot runs, the business spec and the parity list, never from scored text.
  - **Critical or high setup defect:** It could make a section result wrong or unfair. Examples are a budget, turn, tool or cap mismatch between arms, or a scoring or extraction bug.
  - **Critical or high question defect:** The question is ambiguous so that more than one answer is fair, unanswerable from the data, inconsistent with its key, or it leaks its answer.

  **Why:** One bar for all three reviews keeps the fix round small. Medium and low items cost more to fix now than they change the result.
- **seq reads the sealed folder:** This is a design deviation. design.md names only the lead, the authors, the key checkers and the runner as readers. It is logged in design table 19.
  - seq reads only. It writes its findings into the sealed folder, never into git.
  - seq sends daz and the lead only question ids, a defect class, a severity and keep, fix or drop.

  **Why:** No arm has answered a scored question yet, so a review now is still blind. seq is a fresh session that has never touched the layers.
- **Who fixes a question:**
  - The lead's Claude `question-author` fixes Claude-written questions, with the key unchanged.
  - A Codex-written question needs a Codex revise run. The revise budget is 4 of 4 used. **[user]** daz recommends raising it by 2 in a kit fix. The other options are the Claude fallback or a drop.
  - Every fix passes the validator and the live key check in Phase 5.
- **Codex cross-review [user]:** daz recommends it for the Claude-written questions only, so each question gets a reviewer from the other model. seq covers all 40.
  - It needs a `review` task in `codex-run.sh`, a pinned file, added by one kit fix through olliz.
  - Codex sits outside the $236 cap, and it adds about 1 hour that runs alongside seq.
  - The alternative is seq alone. It is faster, but both reviewers are then Claude.
- **The fix round is all or nothing:** If any critical or high item exists, one round fixes all of them. Then one redeploy through `deploy_layers.py`, one live key check, one Aura reset if arm N changed, one governance compile and the reseal run.
  - **Why:** A single round keeps the arms in step and the live steps to one pass.
- **Approval:** The user's go on this plan approves the live steps in Phase 5, once. They are the redeploy, the live key check, the Aura reset and the reseal. They cost warehouse time only. A second round needs a new go.
- **Drop limits stand:** Drops from this plan count against the 6 of 40 limit, and the dev set must keep at least 6. Passing a limit stops the work, and the decision goes to the user.

## Where to look

- **Parity gaps:** `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` holds `OPEN_GAPS`. `semantic/shared/parity/not_expressible.yaml` is the parity list.
- **Deferred gap ruling:** The b2 audit log, 2026-11-28 22:16:23Z, names the open pairs: platforms, roles, standards, teams and warehouse metadata.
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
- seq can read the sealed run folder. Phase 1 checks this.
- toq has room for this work beside its failover role.

### Risks

- **The tag slips:** With no critical or high items, the reviews add about 0.5 to 1 hour, because they overlap the pre-tag work. A fix round adds about 3 to 5 hours.
- **The pilot no longer matches:** P0 runs after the tag on the fixed layers, so its go rules check them. The change is logged in design table 19.
- **Leaks:** If seq or a Codex reviewer passes question text to anyone outside the sealed readers, that is a stop.

### Phase 1: Start

**Status:** Pending.

**Checklist:**
- [ ] daz tells the lead to hold the C-8 tag request until this gate clears. The other pre-tag work goes on.
- [ ] daz briefs toq for Phases 2a and 2b. toq copies the CLAUDE.md no-stall rules into every subagent brief.
- [ ] daz briefs seq for Phase 2c. seq confirms it can read the sealed run folder and records the sealed hash it sees.
- [ ] If the user chose the Codex cross-review or more revise runs, daz starts the kit fix through olliz.

**Done when:** All three reviews have started, and seq's hash matches the C-5 seal hash in the audit log.

### Phase 2: Reviews, in parallel

**Status:** Pending.

**Checklist:**
- [ ] **2a, gaps (toq and subagents):** They rank every open gap pair and any new gap they find as critical, high, medium or low. Each item gets a one-line reason drawn from non-sealed sources. They write the list to a draft section of this file on main.
- [ ] **2b, setup (one toq subagent, read-only):** It checks the areas under "Where to look". It writes findings with a severity and a file pointer.
- [ ] **2c, questions (seq):** It reviews all 48 questions. It writes full findings in the sealed folder, and it sends daz and the lead the list of ids, classes, severities and verdicts.
- [ ] **2d, Codex [user, optional]:** Codex reviews the Claude-written questions through the new `review` task. Its findings stay in the sealed folder, and the lead collects the id list.

**Done when:** Every review has handed in its list, and no review has spent more than 2 hours.

### Phase 3: Rule

**Status:** Pending.

**Checklist:**
- [ ] daz rules on each critical or high item, settled with toq. Question items are ruled on ids and classes only.
- [ ] Hard limits go to b2-refinements.md section 8 for the user.
- [ ] Every medium and low item goes to the post-run backlog in this file.

**Done when:** Every item has a ruling. If none is critical or high, skip to Phase 6.

### Phase 4: Fix

**Status:** Pending.

**Checklist:**
- [ ] The lead briefs one builder branch per arm for the gap fixes, through its normal build and review flow, with CI green.
- [ ] The lead fixes setup defects through its normal flow.
- [ ] The authors fix questions with the keys unchanged, or the lead drops them blind. Each fixed question passes the validator.

**Done when:** Every fix is merged on b2, CI is green and the drop limits hold.

### Phase 5: Redeploy and reseal

**Status:** Pending.

**Checklist:**
- [ ] Run `deploy_layers.py` once and the live key check once. Fixed questions must pass with none slow.
- [ ] If arm N changed, reset Aura once.
- [ ] Rerun the governance compile in KIT, and check that its snapshot matches the committed `snapshot.json`.
- [ ] The lead reseals and records the new hash in the audit log. The change goes in design table 19.

**Done when:** The deploy and key check pass, and the new seal hash is logged.

### Phase 6: Clear the gate

**Status:** Pending.

**Checklist:**
- [ ] daz tells the lead the gate is clear. The lead runs the G5 leak scan and asks the user for the C-8 tag.
- [ ] The post-run backlog is committed on main.

**Done when:** The lead has asked for the tag, and the backlog is on main.

## Completion criteria

- No critical or high item is left open.
- Every medium and low item is in the post-run backlog.
- The drop limits held, and the seal hash in the audit log matches the sealed folder.
- No question text reached git, toq, its subagents or any builder.
