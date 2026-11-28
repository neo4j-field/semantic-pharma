# B2 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| wp/q-business-spec | Q (B-3) | docs/b2/briefs/q-business-spec.md | scripts/b2/spec_docs.py, docs/b2/business-spec.md, docs/b2/data-dictionary.md, its tests in tests/scripts/ | fix round 2 sent (cite pattern) | 3a93f80 | 2 |
| wp/q-check-facts | Q (B-4 tooling) | docs/b2/briefs/q-check-facts.md | scripts/b2/check_questions.py, its test in tests/scripts/ | building since 01:25Z | - | 0 |
| wp/r-input-manifest | R (B-9 part 2) | docs/b2/briefs/r-input-manifest.md | agent/*.py except prompts.py, eval/config/harness.yaml, their tests | still over at 5e62573 (+51 src, +26 tests); paths widened for dead code, writer cut as fallback | 5e62573 | 0 |
| wp/l-certified-sql | L (B-5 part 2) | docs/b2/briefs/l-certified-sql.md | semantic/shared/certified/, semantic/databricks/, contracts/tools.md, tool_contract.py, databricks/{functions,supply_functions,function_definition,compile,tools,cli,common,joins}.py, agent/prompts.py, eval/config/arms.yaml, eval/grader/scrub.yaml, their tests | fix round 1 built at 61c790e, waiting on a fast check slot | 61c790e | 1 |

**Queued, Track Q:** `q-check-mix` and `q-check-rerun` follow `q-check-facts` on the same file. `q-check-shapes` merged at b2 dce811b. `q-regenerate-data` merged at b2 c8e530f; the live data run follows a green b2. Authoring starts after the business spec, the validator through `q-check-mix`, the data run and the author examples.

**Queued, Tracks R and L:** `l-one-sql-tool` merged at b2 aabde3b. `r-plan-model` merged at b2 3641423. Next in L: the metadata-only graph. Next in R: the input manifest. The `pharma-bench` command branch waits on BLK-3.

**Queued, Track S:** `s-compare` merged at b2 032b3fa. Next: the extractor, the route score and the B1 answer schemas.

**Totals:** not measured. The fast check prints no counts, and `find -exec wc` was denied. From `wc -l` on the source trees at f418b83: eval about 8,700 against 3,400, semantic about 13,000 against 5,100, data about 5,800 against 2,200. Every branch in those packages must not raise the package count.
