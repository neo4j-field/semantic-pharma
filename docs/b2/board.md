# B2 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| wp/q-regenerate-data | Q | docs/b2/briefs/q-regenerate-data.md | scripts/live/regenerate_data.py, its test in tests/scripts/ | building since 00:28Z | - | 0 |
| wp/q-business-spec | Q (B-3) | docs/b2/briefs/q-business-spec.md | scripts/b2/spec_docs.py, docs/b2/business-spec.md, docs/b2/data-dictionary.md, its tests in tests/scripts/ | building since 00:28Z | - | 0 |
| wp/q-check-facts | Q (B-4 tooling) | docs/b2/briefs/q-check-facts.md | scripts/b2/check_questions.py, its test in tests/scripts/ | building since 01:25Z | - | 0 |
| wp/s-compare | S (B-7 part 1) | docs/b2/briefs/s-compare.md | src/pharma_eval/scoring/answer_schema.py, compare.py, replay.py, cli.py, scoring_files.py, tests/pharma_eval/ | fix round 1 | a6338cb | 1 |
| wp/l-one-sql-tool | L (B-5 part 1) | docs/b2/briefs/l-one-sql-tool.md | tool_contract.py, shared/contracts.py, contracts/tables.json, contracts/tools.md, agent/{base_tools,sql_guard,sql_backends,config,cli,fakes,prompts,principals,arm_adapters}.py, scoring/{auditor,sql_facts}.py, their tests | fix round 1 | 89621eb | 1 |

**Queued, Track Q:** `q-check-mix` and `q-check-rerun` follow `q-check-facts` on the same file. `q-check-shapes` merged at b2 dce811b. Authoring starts after the business spec, the validator through `q-check-mix`, the data run and the author examples.

**Queued, Tracks R and L:** `r-plan-model` and `l-certified-sql` start when `wp/l-one-sql-tool` merges. The `pharma-bench` command branch waits on BLK-3.

**Totals:** not measured. The fast check prints no counts, and `find -exec wc` was denied. From `wc -l` on the source trees at f418b83: eval about 8,700 against 3,400, semantic about 13,000 against 5,100, data about 5,800 against 2,200. Every branch in those packages must not raise the package count.
