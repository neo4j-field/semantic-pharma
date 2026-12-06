# Brief: knowledge-gaps-2

Branch `op/b3-knowledge-gaps-2`. This is the second branch of the lane in `docs/b3/briefs/knowledge-gaps.md`. It carries lane A's work rebased on `b3`, because `op/b3-knowledge-gaps` cannot take a rewritten history without a force push. It adds the K snapshot's as-of date fix in `runner.py` and `manifest.py`, and the `test_loop_runner.py` helper fix. Every rule, ruling, stop line and hard limit in `knowledge-gaps.md` and `redesign-common.md` binds this branch. The tool contract is revision 3 in `docs/b3/tool-contract.md`.

This file exists because the fast check's scope fence reads the brief named after the branch.

## Paths

```paths
src/pharma_semantic/shared/
semantic/shared/
src/pharma_eval/agent/prompts.py
tests/pharma_semantic_databricks/knowledge_parity/
tests/pharma_eval/test_new_arms.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/manifest.py
tests/pharma_eval/test_loop_runner.py
src/pharma_eval/agent/cli.py
src/pharma_eval/bench.py
tests/pharma_eval/test_manifest.py
src/pharma_semantic/databricks/metric_views.py
```
