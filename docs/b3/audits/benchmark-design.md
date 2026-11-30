# Audit, theme 4: benchmark-design

A read-only `reviewer` audit under `docs/b3/briefs/audits.md`, at `b3` tip `a58b8165`, with pre-registration version 1.4. It finished at about 2026-11-30T00:23Z. The lead copies the report word for word below. Findings only. olliz triages them.

---

REVIEW benchmark-design a58b8165: CHANGES REQUESTED

1. **MUST, older code.** Where: `src/pharma_eval/scoring/report.py:77-82, 373-387, 404-450`.
   - What: `COMPARISONS` holds only D-W, N-W and D-N. `build_report` gives only B2's H1 and H2, scored on `strict` over `B2_ARMS`. So T and K have no rows, `lenient_strict` is never the confirmatory score, and Families A, B and C have no per-family Holm.
   - What: `_question_means` raises `ConfigError("no scored run for arm/question ...")` when a question has no run. The pre-registration says that question is left out of the row.
   - Fix: Add the A1-A6, B1-B8 and C1-C4 rows per model on `lenient_strict`, with `strict` as the sensitivity row and Holm per family. Drop a question with no run from its row instead of raising. This must land before the batch tag, because the tag freezes code.
   - Size: about 150 lines. Tag: older code.
2. **MUST, B3 change.** Where: `src/pharma_eval/agent/cli.py:199, 214-215, 226-230, 245` and `src/pharma_eval/agent/runner.py:245`.
   - What: `open_runner` builds one Genie space, one `governance_sql` and one `layer_snapshot` per run, and D and T share them. A batch with both arms runs untuned D and tuned D on the same space and records the same snapshot for both. That breaks preregistration L225 ("The two D arms never share a space") and L239, and the records cannot tell the arms apart.
   - Fix: Give T its own space env and governance path in `eval/config/harness.yaml`, and pass a per-arm snapshot.
   - Size: about 25 lines. Tag: B3 change.
3. **MUST, design doc plus B3 change.** Where: `docs/b3/preregistration.md:239`, `src/pharma_semantic/databricks/tools.py` (`context_sql`, `configure`).
   - What: Both D arms read the same catalog's `system.information_schema`, metric views and UC functions. Nothing in the design or the code keeps the B2 layer's live objects apart from the tuned redeploy. Redeploying the tuned layer therefore also changes what untuned D sees.
   - Fix: Name a separate schema or catalog prefix for the tuned layer in the pre-registration, and have T's tools read that prefix only.
   - Size: about 20 lines plus doc. Tag: design doc.
4. **MUST, B3 change.** Where: `eval/grader/scrub.yaml:10-22`, `src/pharma_eval/scoring/extract.py:87`.
   - What: `uc_get_context` is not in the tools list. The word-boundary pattern `(?<![\w])get_context(?![\w])` does not match inside `uc_get_context`. An answer that cites `uc_get_context` in its sources list (FINAL_ANSWER asks for one) reaches the blind extractor unscrubbed and marks itself as arm T.
   - Fix: Add `uc_get_context` to scrub.yaml. Extend `tests/pharma_eval/test_extract.py` with a table check that every tool in `eval/config/arms.yaml` is in scrub.yaml.
   - Size: 1 line plus about 8 test lines. Tag: B3 change.
5. **MUST, B3 change plus design doc.** Where: `src/pharma_eval/agent/prompts.py:97-99`, `docs/b3/benchmark-design.md:57`.
   - What: `knowledge_text()` globs only `*.yaml`, so K never sees the imported reference values in `semantic/shared/knowledge/reference/*.json`. Those values include supply_contracts, list_prices, lead_times and approved_substitutes. They live outside the warehouse, and D and N serve them through `get_reference` and `uc_get_reference`.
   - Effect: K cannot answer those facts. That confounds the K comparisons in A5 and A6, and it contradicts design line 57 ("K carries the same tuned knowledge as D and N").
   - Fix: Render the reference JSON into K's text, or state the gap in design line 57 and in the pre-registration's K definition.
   - Size: about 5 lines, or a doc edit. Tag: B3 change.
6. **SHOULD, B3 change.** Where: `src/pharma_eval/agent/prompts.py:63-67`.
   - What: `KNOWLEDGE_OPEN_GAPS` is a hard-coded list of what "a layer does not serve yet". Nothing ties it to the tuning record or to the knowledge commit slot. Once tuning closes a gap in D or N, K still hides that item, which skews the comparison against K.
   - Fix: Have the pre-registration fill slot record this list's contents at the batch tag, and reconcile it with the tuned layers before the tag.
   - Size: doc only. Tag: B3 change.
7. **SHOULD, older code.** Where: `src/pharma_eval/scoring/route.py:189-197`, `src/pharma_eval/scoring/context.py:34-41`, `src/pharma_eval/scoring/scoring_files.py:123`.
   - What: These check only `Arm.DATABRICKS`. As a result:
     - T's layer calls fall through to N's branch and count only `get_context`, which is 0 for T.
     - T and K have no `CONTEXT_TABLES` entry, so there is no context precision for `uc_get_context`.
     - T runs with missing Genie SQL never get the query-history fill.
   - Effect: The B rows and route rows for T are wrong or missing.
   - Fix: Treat `Arm.TUNED` like D in all three places, add `uc_get_context` to `CONTEXT_TABLES`, and map K like W.
   - Size: about 10 lines. Tag: older code.
8. **SHOULD, design doc.** Where: `docs/b3/preregistration.md:79-111`.
   - What: I found no code in `src/pharma_eval` or `scripts/` for the W-trial drop, the W-miss check, the seeded stratified draw of 20 per stratum, or the trial survival rows. A hand-run step after the tag cannot change code, so these steps are not reproducible.
   - Fix: Either list them in the pre-registration as manual steps with their exact inputs and outputs, or land a script before the tag.
   - Size: doc, or about 60 lines. Tag: design doc.
9. **SHOULD, design doc.** Where: `docs/b3/benchmark-design.md:23` vs `src/pharma_eval/scoring/lenient.py:41, 89-90`.
   - What: The design says the rate tolerance has a 0.1 pp floor. The code takes `min(half unit, 0.05 pp)`, which is a cap.
   - Example: key 12.38%, answer "12.3%". The design accepts it (gap 0.08 pp is under the 0.1 pp floor). The code rejects it (half a unit is 0.05 pp).
   - Fix: Make design line 23 match the code and the pre-registration.
   - Size: 1 line. Tag: design doc.
10. **SHOULD, design doc.** Where: `docs/b3/benchmark-design.md:143-162`, `docs/plans/b3-plan.md:396-421`.
    - What: The 1.651 billing uplift and the rule of one route per batch appear only in the cost note. The direct-api route changes both latency (B1, B5) and the cost rows, so a batch split across routes is a confound the pre-registration does not forbid.
    - Fix: Add "one model route per batch, recorded in the fill slots" to the run rules in preregistration L216-226.
    - Size: 2 lines. Tag: design doc.
11. **NIT, older code.** Where: `src/pharma_eval/scoring/report.py:79-82`.
    - What: The `NO_KNOWLEDGE_ARM` text ("B2 has no knowledge-only arm") and the `FLOOR` disclosure are false for B3, which has K.
    - Fix: Remove them or reword them for B3.
    - Size: 4 lines. Tag: older code.
12. **NIT, design doc.** Where: `docs/evaluation.md:9-15, 38, 55, 119, 126`.
    - What: The doc describes three arms, Q1-Q14, three replicates, Opus and the arm-suffix paragraphs. It has no T, no K, and no lenient confirmatory score.
    - Fix: Point it to benchmark-design.md and the pre-registration, or update those passages.
    - Size: about 30 lines. Tag: design doc.
13. **Question, design doc.** Where: `semantic/shared/knowledge/reference_sets.yaml` (prior_decisions, "seeded for Q14").
    - What: prior_decisions holds question, answer and SQL text that D, N and K are all served. I could not check whether any pool question overlaps it, since question files are excluded.
    - Fix: The key checker confirms no scored question matches a prior_decisions entry.
    - Size: 0. Tag: design doc.

Not checked: `scripts/live` and `scripts/b2` in depth, `auditor.py`, `holdout_audit.py`, the full Family C over-refusal paths, the tests, and the question, sealed and B2 material the brief excludes.
