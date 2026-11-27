# After B1 plan

These items wait until B1 passes `phase-check.sh`. B1's clean check stops on any change outside `docs/` after `RUN_SHA`, so every item that touches a file outside `docs/` must wait. Items that change code, layers or questions also need their own approval.

## 1. Move langgraph.md

- **Move:** Run `git mv langgraph.md docs/plans/langgraph.md`.
- **Inbound links:** Fix the links in `CLAUDE.md` and `qualification/framework/README.md`. The framework link has an anchor.
- **Own links:** The file has about 25 relative links to `docs/`, `src/`, `eval/`, `pyproject.toml` and `qualification/`. Each one needs a new prefix from `docs/plans/`.
- **Check:** Run a relative link check over `docs/`, `qualification/`, `README.md` and `CLAUDE.md`.

## 2. Dead links outside docs/

The 2026-11-27 docs cleanup deleted four old docs. These links now point at deleted files.

- **README.md:** Two links point at `docs/comparison.md`, at lines 11 and 85. One link points at `docs/runbooks/fabric-test.md`, at line 93. The experiment 1 table now lives in `docs/evaluation.md`. The smoke-load steps now live in `docs/runbooks/fabric-commands.md`.
- **langgraph.md:205:** The link points at `docs/semantic-execution-plan.md`. Point it at `docs/architecture.md`, which summarizes contracts C1 to C4.
- **scripts/record_azure_fixtures.py:3:** The docstring names `docs/plans/azure-fabric-calls.md`. Drop the reference or name the merged code.

## 3. Stale statements outside docs/

- **README.md:49-50:** The text says the pilot and B1 have not run. Give the real state, and add a link to `docs/runs/runbook.md`.
- **langgraph.md "Needed before B1":** The start tag work is done. Replace the section with the B1 outcome.
- **langgraph.md branch cleanup:** The text says every branch and worktree is cleaned. The branch `fab2-fix-grants` and the worktrees `fix-grants` and `run-413ab6a` still exist. Clean them, with the user's approval, or list them.
- **langgraph.md resource names:** The text says catalog and resource names are fixed constants. `src/pharma_infra/core/names.py` now reads them from the environment. Mark that track done, or say what is left.

## 4. Question routing

Many docs still send stops and design points to sem1, and sem1 is shut down. The user picks the new owner. Then update `CLAUDE.md`, `docs/runs/b1-plan.md`, `docs/runs/runbook.md`, `docs/freeze/TEMPLATE.md` and `docs/freeze/B1.md`.

## 5. Run records owned by fab2

- **b1-plan.md:** The tag lines still name `097ed82`. The tag is at `d4944e9`.
- **run-log.md:** Fill the MB1 section from `docs/runs/mb1-report.md`. Fix the freeze-link note once the freeze records are committed.
- **Freeze records:** Commit `docs/freeze/B1.md` and `docs/freeze/PILOT.md`.
- **Results:** Committing the phase results is one step after B1, with its own user approval.

## 6. Analysis additions

None of these needs a new run. Each one reads `scores.csv` and the eval question file.

- **D against N:** Add a paired D − N gap with a 95% range. The report compares each layer with arm W only.
- **By platform:** Report the scores for the 8 Databricks-only eval questions apart from the 6 that touch Fabric. The `platforms` field in `eval/questions/questions.yaml` gives the split.
- **Federation check:** Arm D reads the Fabric tables through Databricks. Report each arm's mean with and without the 6 Fabric questions. A layer gain that holds on both sets does not come from federation.
- **Cost per right answer:** Divide each arm's spend by its count of full-credit runs.
- **Genie cost:** Check whether arm D's run cost includes Genie's own model calls. If it does not, say so next to the cost table.

## 7. Write-up disclosures

- **Genie's model:** Databricks does not name the model inside Genie, and no setting picks it.
- **Federation:** Arm D sees the Fabric tables inside Databricks, so a cross-platform question is a single-engine question for arm D.
- **Curated descriptions:** Arm N's table list shows the curated descriptions. Arm D reads the same text through `uc_describe`. Arm W sees only the frozen comments.

## 8. Better test of both data sources

Of the 14 eval questions, 8 touch only Databricks. Four need both platforms: Q6, Q7, Q10 and Q12. Two touch only Fabric: Q11 and Q14. The question set came from experiment 1, so most questions test definitions, traps and governance in one warehouse. The user decides whether to add more cross-source tests. The options below grow in size.

- **A. Report by platform:** Use item 6. This adds no run and no code outside the report.
- **B. New cross-source questions, run as a new batch:** Write about 6 new questions that need both platforms. Each one needs a check rule, key facts and golden answer code in the generator. A new trap in the data changes the manifest hash, so both warehouses reload and both layers rebuild. Each new fact the layers must hold goes into `semantic/shared/knowledge/`. An author who never saw the layers writes matching holdout questions. Then the freeze, the tag, P0, P1 and MB1 run again before the new batch. At P1 rates, 6 questions times 3 arms times 3 replicates is 54 runs, or about $15 in run cost plus wall time.
- **C. Arm D without federation:** Add a variant of arm D that must query Fabric through T-SQL, as arms W and N do. This separates the layer's gain from federation's gain. Arm D's UC functions read Fabric through the foreign catalog, so they need a second version. This is the largest option.

## 9. Other follow-ups

- **aura-certificate.md:** Merge it into the troubleshooting section of `docs/runbooks/neo4j-aura.md`, or keep it. This is low priority.
- **LangGraph Phase 1:** The Phase 1 adapter work resumes after B1. `qualification/` stays as its input.
