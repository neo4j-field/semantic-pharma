# B3 improved: Genie as its own arm, and better Databricks and Neo4j layers

**Status:** Draft, 2026-12-06. The B3 driver wrote it at the user's request. The scored batch at `d55f7b87` is on hold, and nothing in this plan has started. seq reviews the design before any build starts.

## Summary

The user found that arm D is not a clean test of the Databricks semantic layer. D carries a `genie_ask` tool, and a Genie agent, the new name for a Genie space, is a semantic layer of its own. So B3 changes in three ways:

- **D:** D drops Genie and becomes the Unity Catalog layer alone.
- **G:** Genie gets its own arm, G, which runs on part of the pool.
- **Both layers:** D and N each get the same set of improvements, built in parallel, so neither layer gets an edge the other lacks.

The 90 frozen pool questions stay as they are. No layer arm has run on them, so they are still clean.

### Removed

- `genie_ask` from arm D.
- Arm T, the tuned Databricks arm. Its one extra tool, `uc_get_context`, moves into D.
- The B2 snapshot check, task 4.7, as the gate for D and N. The layers change on purpose now, so a fresh snapshot freeze replaces it.
- The `b3-batch` tag at `d55f7b87`, the 5.1 guard patch `2d3481d1` and the $78 cap. They belonged to the old design.

### Fixed

- **D:** D measured "Unity Catalog plus Genie". It becomes "Unity Catalog only".
- **D and N tools:** D can run certified queries as functions, while N gets only their text from `get_context`. Both arms get the same certified query tool.
- **Open gaps:** Neither layer serves 16 knowledge items: every `platforms`, `roles`, `standards` and `teams` item, and the comments of `core.account`, `call_act`, `call_plan` and `territory`. Both layers and K's text serve them.

### Added

- **Arm G:** A Claude agent whose only data tool is `genie_ask`, on a fresh Genie space compiled from the improved shared knowledge.
- **A metric tool on both layers:** It turns a named metric, its dimensions and its filters into correct warehouse SQL. D builds it on the metric views and N on its Metric nodes.
- **A join path tool on both layers:** It returns the join path between two tables. N finds it by a graph path over its JoinPath nodes. D finds it from its declared keys.
- **Richer table facts on both layers:** These cover allowed values for category columns, units, and certified or deprecated status. D serves them in `uc_describe` and N in `get_context`.
- **New metric views and certified queries:** They live in the shared knowledge, so both layers get them.
- **Pre-registration 3:** It covers the new arm set, the tested rows, G's subset and the new layer snapshots.

## Does the Neo4j layer need the same improvements?

Yes. The evidence points to the same gaps on both layers:

- **The same results:** B2's D and N scored the same on 34 of 39 questions. The diagnosis found that both layers deliver the same knowledge, so the agent writes the same SQL on both.
- **The same missing knowledge:** Table 24 lists the same open items on both platforms.
- **A tool gap on N:** N has three tools: `get_context`, `get_reference` and `check_policy`. It cannot run a certified query or compute a metric. The agent writes every data statement itself.
- **A strength N does not use:** The graph holds join paths as nodes and edges, but no tool walks them for the agent.

So N gets every improvement D gets, by the parity rule below. N's join path tool is the most graph-native of them.

## Deliberately not doing

- **New pool questions:** The 90 frozen questions and keys stay. Writing a new pool would repeat about $57 of sealed author and checker work.
- **No score gain from the open gaps:** The open-gap bar kept every pool question off the four gap tables, so closing the gaps cannot move this pool's scores. It is still done, so that K, D and N hold the same knowledge. A gap question set waits for B4.
- **Operational data in the graph:** N stays a metadata graph, as D's layer is metadata over the warehouse. This is open question 3 for the user.
- **Databricks managed MCP servers:** They change how D's tools are served, not what the layer knows. They wait for B4.
- **The billed platform cost table:** It stays in B4, as the user's cut 1 ruled.
- **A B2-as-deployed D arm:** It would mix the Genie question back in. B2's own report stays the B2 baseline.

## Decisions

Each decision below is the driver's proposal until seq or the user rules. The open questions are at the end.

1. **Parity rule:** Every new tool capability lands on D and N together, or on neither. Each new D tool names its N mirror in `arms.yaml`, as `mirrors:` does today. The item parity test and `not_expressible.yaml` stay the check. Without this rule, a score gap could come from the tool count, not the layer.
2. **Shared first:** Gap items, new metric definitions and new certified queries go in `semantic/shared/`. Each layer then compiles them in its own form. A fix for both layers lives in one place, so neither gets it late.
3. **The pool stays frozen:** It is `e97d495f`, `PQ01` to `PQ90`. Layer builders never read the sealed folder, the pool, its keys or the B2 records, as today.
4. **Design-driven changes, one smoke pass:** The improvements come from B2's structural evidence in `b2-diagnosis.md`, not from score-chasing on dev runs. One dev pass checks that every tool works. An iterative tuning loop is open question 4.
5. **One owner per shared file:** The driver alone edits `eval/config/arms.yaml`, the plan files, the pre-registration and the guard patches. This prevents merge conflicts between the parallel branches.
6. **G's arm shape:** G is the same Claude harness with `genie_ask` as its only tool. It has no `run_sql`, so every answer comes through Genie. This keeps the answer format and scorer the same as the other arms. Open question 1 gives the other shape.
7. **G's subset:** 30 questions, 10 from each skill group, drawn by a seeded random draw that pre-registration 3 records. W and D run on all 90, so G's rows compare on the same 30. Picking questions Genie should do well on would bias G. Open question 2.

## Tested rows under pre-registration 3

| Id | Comparison | Questions | Smallest gap it can find, at spread 0.324 |
|---|---|---|---|
| A1 to A6 | D, N and K against W and each other, as in 2.3 | 90 | about 0.12 |
| G1 | G minus W | G's 30 | about 0.21 |
| G2 | G minus D | G's 30 | about 0.21 |

At the user's spread of 0.45, the G rows can find only a gap of about 0.29. seq rules whether G1 and G2 join the Holm family or form their own family.

## How the work runs in parallel

The work splits into five lanes. Each lane is a builder on its own `op/b3-<name>` branch and worktree. The parity contract comes first, because it binds lanes B, C and D.

| Lane | Branch | Owns | Starts after |
|---|---|---|---|
| A, shared knowledge | `op/b3-knowledge-gaps`, the held brief, widened | `semantic/shared/`, the item parity list, K's text | The contract |
| B, Databricks layer | `op/b3-dbx-layer` | `src/pharma_semantic/databricks/`, `semantic/databricks/` except `genie/` | The contract |
| C, Neo4j layer | `op/b3-neo-layer` | `src/pharma_semantic/neo4j/`, `semantic/neo4j/`, N's adapters | The contract |
| D, Genie arm | `op/b3-genie-arm` | `semantic/databricks/genie/`, the Genie compile, the subset draw script | The contract |
| E, driver | `b3` | `arms.yaml`, plan files, pre-registration 3, guard patches, report rows | Now |

- **What runs at once:** Lanes B, C and D build against fixture knowledge while lane A works. When A merges, they rebase and recompile. Lane E drafts pre-registration 3 alongside them.
- **Reviews:** Each lane gets an independent reviewer. seq reviews the contract, pre-registration 3 and every leak-risky item. Example SQL, new metric views and new certified queries can encode answers, so seq checks them against the pool before they merge.
- **Merge order:** A, then B and C in either order, then D, then E's `arms.yaml` change. Full gates run once on the final tip.
- **Serial steps:** The live deploys run after the merge, one at a time: the Databricks redeploy, the fresh Genie space, then the Aura reset. Aura is never paused. Warehouse `1ad956697a680c71` is never touched.
- **Machine limits:** At most one container runs at a time. Builders run node-id tests while they build, and the whole suite runs once.

## Status

| Phase | Outcome | Status |
|---|---|---|
| R0, decide | The user answers the open questions, and seq reviews this design | Pending |
| R1, contract | One parity contract lists each new tool on D and N with its mirror, and G's tool. seq agrees | Pending |
| R2, build | Lanes A to D merge with tests first, each reviewed. The item parity list is empty | Pending |
| R3, integrate | Lane E's `arms.yaml` has W, K, D, N and G. Full gates pass on the tip. The offline compiles give new snapshots | Pending |
| R4, live | Databricks redeploy, fresh Genie space and Aura reset, each with its own go. The snapshot freeze records the new hashes | Pending |
| R5, smoke | One dev pass on all five arms shows every tool works. No pool question runs | Pending |
| R6, pre-register | Pre-registration 3 is READY. The plan files, cap and guard patch are set, the dry run passes, and `b3-batch` is tagged | Pending |
| R7, batch | 360 runs on W, K, D and N, plus 30 runs on G | Pending |
| R8, report and merge | The report covers the tested rows and the G rows. The `b3` merge into `main` is the user's | Pending |

### Phase checklists

**R0, decide**
- [ ] The user answers open questions 1 to 5.
- [ ] seq reviews this file, and its findings are fixed.
- [ ] `steps.md` and `future-operator-questions.md` log the hold and the redesign.

**R1, contract**
- [ ] The tool contract names every new tool, its inputs and outputs, and its mirror, in `docs/b3/tool-contract.md`.
- [ ] Each lane's brief carries the No-stall rules and the leak rules.
- [ ] seq agrees with the contract.

**R2, build**
- [ ] Lane A: the 16 gap items reach D, N and K. New shared metrics and certified queries are seq-checked for pool overlap.
- [ ] Lane B: D has the metric tool, the join path tool, richer `uc_describe` and the certified query functions. D has no Genie.
- [ ] Lane C: N has the metric tool, the graph join path tool, richer `get_context` and the certified query tool.
- [ ] Lane D: the Genie space compiles from the new knowledge within Genie's limits. The subset draw is a tested script.
- [ ] Every lane: tests first, a reviewer pass, and its fixes merged.

**R3, integrate**
- [ ] `arms.yaml` defines W, K, D, N and G, and arm T is gone.
- [ ] The item parity test and the mirror check pass.
- [ ] Full gates pass on the tip: pytest, ruff, the format check and mypy.

**R4, live**
- [ ] The Databricks layer redeploys to the bench catalog only.
- [ ] A fresh Genie space deploys. Its id goes in the env file and the manifest only.
- [ ] `reset_aura.py` rebuilds N, and the export hash is recorded.
- [ ] The snapshot freeze records D's snapshot, N's export hash, G's space content hash and K's text hash.

**R5, smoke**
- [ ] One dev pass on a few dev questions per arm, under its own cap. Every tool is called at least once with no error.

**R6, pre-register**
- [ ] Pre-registration 3 holds the arms, the tested rows, G's subset and seed, the snapshots and the caps.
- [ ] The plan files and the guard patch exist, and the user applies the patch.
- [ ] The dry run passes, seq gives READY, CI is green, and `b3-batch` is tagged. The pre-registration hash is logged.

**R7, batch**
- [ ] The batch runs under the user's cap. Each resume needs the user's own go.

**R8, report and merge**
- [ ] The report gives the tested rows, the G rows with their smaller n, and the redesign beside every row.

## Cost estimate

- **Batch:** The 4.8 dry run cost $0.46 for 4 runs. 360 runs on W, K, D and N come to about $42 at those rates. The new tools may raise D's and N's cost per run, so about $50 is a safer estimate.
- **G:** 30 runs at about $0.12 each, or about $4. Genie and warehouse compute bill separately on the platform.
- **Smoke pass:** About $5.
- **Caps:** The user sets each cap at its go, after the dry run.

## Risks

- **G's power:** 30 questions can show only a large gap. The report says so beside each G row.
- **Layer changes that encode answers:** New example SQL, metric views and certified queries could carry a pool answer. seq's overlap check before each merge is the guard.
- **Parity drift:** One lane could finish a tool the other cannot express. The contract stops that lane, and the user rules, as `not_expressible.yaml` requires.
- **Genie limits:** A richer Genie space may pass Genie's size limits. The compile report's limit check guards that.
- **Time:** Five lanes, three live deploys and a new pre-registration add days before the batch.

## Open questions for the user

1. **G's shape:** Should G be a Claude agent with `genie_ask` as its only tool (recommended)? The other option sends each question straight to Genie and scores Genie's own reply. That tests Genie alone, but Genie's reply may not follow the answer format.
2. **G's subset:** Should it be a seeded random 30, 10 per skill group (recommended)? The other option is the 30 Databricks-group questions. That is simpler, but it favours G.
3. **Graph data:** Should N stay a metadata graph (recommended)? The other option loads the supply and bill-of-materials rows into Neo4j, so graph questions run as traversals. That changes what N is, and D would have no match for it.
4. **Tuning:** Should the changes be design-driven with one smoke pass (recommended)? The other option is an iterative dev tuning loop with an equal hours cap per layer, as in `tuned-layer-plan.md`. That costs more and risks overfitting.
5. **Caps:** Set a cap for R4 and R5 together. The driver proposes $15. The batch cap waits for the dry run.

## Done when

- [ ] Arm D has no `genie_ask`, and arm G exists with `genie_ask` as its only data tool.
- [ ] Every new D tool has an N mirror in `arms.yaml`, and the mirror check passes.
- [ ] The item parity test passes with `open_gaps: []`.
- [ ] The new D, N, G and K snapshots are recorded in pre-registration 3, and seq gives READY.
- [ ] The batch ran under the user's cap, and the report gives every tested row and G row.

## Where to look

- B2's evidence: `docs/b3/b2-diagnosis.md`, hypothesis 2 and "What this means for Phase 4".
- The held gap brief: `docs/b3/briefs/knowledge-gaps.md`.
- The held tuning plan: `docs/b3/tuned-layer-plan.md`.
- Arm definitions: `eval/config/arms.yaml`.
- Layer code: `src/pharma_semantic/databricks/` and `src/pharma_semantic/neo4j/`, with `semantic/neo4j/README.md` for what N's tools read.
- The parity checks: `semantic/shared/parity/` and the item parity test under `tests/pharma_semantic_databricks/knowledge_parity/`.
