# B2 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| wp/q-check-facts-2 | Q (B-4 tooling) | docs/b2/briefs/q-check-facts-2.md | scripts/b2/check_questions.py, its test in tests/scripts/ | APPROVED at 0121efb (round 0) with 2 nits; size ruled merge as is; nit pass on the successor | 0121efb | 0 |
| wp/r-input-manifest-2 | R (B-9 part 2) | docs/b2/briefs/r-input-manifest-2.md | agent/*.py except prompts.py, eval/config/harness.yaml, their tests | APPROVED at 99a6e6c (round 0) with 2 nits; nit pass on the successor | 99a6e6c | 0 |
| wp/s-extract | S (B-6, B-7 part 2) | docs/b2/briefs/s-extract.md | scoring/ extract, grader, compare, cli, scores, sql_facts, scoring_files; eval/grader/; their tests | builder starting | - | 0 |

**Stage O3** started 2026-11-28T05:23:59Z at b2 361ab55. BLK-2 and BLK-3 are closed. The three open branches are behind b2 by code, so each needs one asked-for `git merge b2` after its review.

**Merged in O3:** `q-business-spec-2` (B-3) at b2 3b47ff2, from reviewed tip 65728c0, CI run 46112495506.

**Queued, Track Q:** `q-check-mix` and `q-check-rerun` follow `q-check-facts` on the same file. `q-check-shapes` merged at b2 dce811b. `q-regenerate-data` merged at b2 c8e530f, and the live data run is done (manifest hash `f9650b5a…98f1`). Authoring starts after the business spec, the validator through `q-check-mix` and the author examples.

**Queued, Tracks R and L:** `l-one-sql-tool` merged at b2 aabde3b. `l-certified-sql` merged at b2 a8bf6de. `r-plan-model` merged at b2 3641423. Next in L: the metadata-only graph. Next in R, after the input manifest: the `pharma-bench` command branch. BLK-3 is closed, so it can start once `r-input-manifest` merges.

**Queued, Track S:** `s-compare` merged at b2 032b3fa. Next: the extractor, the route score and the B1 answer schemas.

**Totals:** not measured. The fast check prints no counts, and `find -exec wc` was denied. From `wc -l` on the source trees at f418b83: eval about 8,700 against 3,400, semantic about 13,000 against 5,100, data about 5,800 against 2,200. Every branch in those packages must not raise the package count. At the merge, `l-certified-sql` netted -418 semantic source lines.
