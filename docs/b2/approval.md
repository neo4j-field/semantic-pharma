# B2 approval record

**Status:** NOT APPROVED

The operator approves this record once, by changing the status line to `**Status:** APPROVED` and committing it. The launch script's `setup` refuses to start until the line reads that way and every hash below matches. The text of each item comes from section 11 of `docs/plans/fix-benchmarking.md`.

## Money

The runner enforces each cap.

| Phase | Cap |
|---|---|
| B1 re-score | $6 |
| Dev pilot | $15 |
| P0 | $25 |
| B2.a | $60 |
| B2.b | $60 |
| Second model | $20 |
| Reserve for one pilot rerun, one P0 rerun or one resume | $50 |
| Total | $236 |

A pilot rerun after a ceiling or a floor uses the reserve. Once the reserve is used, a P0 rerun or a resume waits for the operator's go in `blocked.md`.

## Live actions

These are the only approved live actions:

- Regenerate the data.
- Reload both warehouses.
- Run the federation check on the benchmark warehouse.
- Build and deploy both layers.
- Redeploy Genie.
- Reset Aura.
- Grant the existing benchmark principals the reads on the `supply_demo` foreign catalog that the role policy allows, where B1's grants do not already cover them.
- Start or stop the benchmark warehouse.

Each one runs only through its fixed script in `scripts/live/`, from the lead's clean worktree on `b2`, and only after B1 is done.

## Never

- Aura is never paused.
- Warehouse `1ad956697a680c71` is never touched.
- No teardown, no grant to a new principal and no resource delete. A resource is a cloud resource, such as a warehouse, workspace, catalog, capacity, principal or Aura instance.
- Replacing tables in the benchmark schemas, the Aura reset and the Genie redeploy are approved live actions, not deletes.

## Dependencies

No dependency beyond the library plan in `langgraph.md`. DuckDB and sqlglot are already present.

## Git

The lead commits on `b2` and on work branches. It pushes `b2` and work branches to `origin` so CI runs. The operator merges and pushes `main`.

## Second opinion

`ask-codex` sends the design doc, the question set and the scorer code to an outside model service. Strike this section to drop it.

## GPT co-author

Codex writes half the questions and keys the other half. This sends the business spec, the data dictionary, sample data and the holdout text to the GPT model through the Databricks AI Gateway on the `aws-partner-rk` workspace. Codex spend is billed on that workspace and sits outside the $236 cap.

| Item | Value |
|---|---|
| Runner | `scripts/b2/codex-run.sh`, the lead's only way to run Codex |
| Model | `gpt-6.2-sol`, reasoning effort `high` |
| ug version | `0.1.0+161.gf26daf3` |
| Codex version | `codex-cli 0.172.0` |
| Authoring runs | 1, timeout 7200 s |
| Revision runs | 4, timeout 3600 s each |
| Keying runs | 2, timeout 3600 s each |
| Rekey runs | 3, timeout 3600 s each |
| Attempts per run | 2; a third attempt is refused |

The script refuses any other ug or Codex version. An update during B2 is a stop that waits for the operator's re-approval. A run succeeds only when the question validator passes on its outputs. A failed `ug auth-token` is an infra stop. It uses no attempt and never starts the Claude fallback. The script writes a line to the watcher log, and the lead copies it into `blocked.md`.

## Lead

The lead runs Claude `opus` at effort `high`, in `dontAsk` mode with project settings only.

## Line budgets

The fast-check script holds these per-package budgets in Python lines. A package fails when its count rises and ends over its budget. The budgets add up to 20,000 source lines and 14,000 test lines. The scripts package has no source or test budget. A branch that adds source lines may add at most 1.2 test lines per source line.

| Package | Source budget | Test budget |
|---|---|---|
| infra | 7,800 | 5,250 |
| semantic | 5,100 | 3,450 |
| eval | 3,400 | 2,300 |
| data | 2,200 | 1,500 |
| load | 1,200 | 800 |
| settings | 300 | 200 |
| scripts | none | none |
| root | none | 500 |

## Stop rules

The lead stops a track and writes one entry in `docs/b2/blocked.md` when any of these happen:

- A step needs money beyond the approved caps.
- A live action is not on the approved list.
- A new dependency is not on the approved list.
- A change outside `docs/` is needed after B2.a starts.
- The pilot shows a ceiling or a floor a second time.
- P0 fails twice.
- A section fails its go rules twice.
- A live step fails twice.
- A review is still open after 2 fix rounds on a branch that B2 needs.

A stopped track does not stop the others.

## Bug fixes and memory

The approval counts as the discussion for every fix inside the approved plan. A fix that changes scope goes to `blocked.md`. The memory folder starts over.

## Seal

The holdout questions and keys never enter git. The tag manifest pins the hash of the holdout questions and keys subfolder only, so Codex state and logs in the sealed area never change it.

## Pinned files

Each line is `<sha256>  <path>`, with the path relative to the B2 worktree. The live scripts other than `scripts/live/guard.py` are not pinned, because their bodies merge later under review.

```
e9508327bb5a98c3d19eb05e3c89e6ab2cb61b49d2e082e5d2a2dad281a2c706  CLAUDE.md
3ca0e27da78a85d0d514cdba23bd06b2e594fa0e5bc4bece9d4e1ad440eaf02c  .claude/settings.json
cc4f6cede7ca5ca61ac061ed6a8223509f25d70061e94b9e9077bf7758570acb  .claude/hooks/guard_bash.py
644277340625a13b32b2e9b237458e4dce3ded2206f7595fcd9d74fa5e581434  .claude/hooks/guard_rules.py
cf8f04e437b5869699731606773bcf738072c92515aae4ec8f93a1ed326eb793  .claude/hooks/notify.py
9461d6bc2377c7c2fcb759610b23b04d98910ec56e41ffec13e9685a8b2b7bda  .claude/agents/builder.md
0437f5d2900124567745e67de8b95584328cb383edeafee52788ccfd8109dc5a  .claude/agents/key-checker.md
5064ff00f0e9bdbcb9b69bd115af877a2ec6e7fd76cd864967e8139d7ccba814  .claude/agents/question-author.md
1cb7d567dca0daeaa19f916fd5b448a855f1b15fba24d26cd2364646dc152437  .claude/agents/reviewer.md
e94c039fa3ee2d17016d47112a8b1f07444676a991e7a3f8b5c8127d70ca3c41  .claude/personas/lead.md
214e1220ec6f3122722adbf7b746917a850f9b1beb745f629a54a0755872eb2f  .claude/skills/no-emdash/SKILL.md
32fa5c5f59d67e872b054223781b2c65873a7823059835ebb75dd8d3efe9d062  .claude/skills/python-focus/SKILL.md
65888e4df81cbd78d11d2439b4eb3a561c07d0c975d874cbf22e9aca18ed7617  .github/workflows/b2.yml
b8c157b3da3816a24c7730089444432483e3c965c327a6e196040007b95a8f50  scripts/b2/codex-readcheck.sh
0d95b61a978527f0cea91867ec0339e3ebad0252ddead6bffa023917d78cbb59  scripts/b2/codex-run.sh
70043548f2a7ad648a00d36e4fc22b085d02154ba1156febd62a293aa6b65e1d  scripts/b2/duck.py
d3bf89a79b0b52f658d176b4d70684a4430f54fd5ec8523a396329e02f7a24cc  scripts/b2/fast_checks.py
2f77ef71f9c1f92e5904244d7862decee9b7a7aa00a4c3975598648864c2785f  scripts/b2/launch.py
c79e82aa0c80b0d19b8b4e7f73b275b846465902b7e3fcfe364fb1045b2f10e9  scripts/b2/wait_b1.py
7c050677515206d4cd80805d16421a1b72a94d6e6e12bf6195ecb6478ffaa8c3  scripts/b2/watcher.py
5e0c63c120f524bc958a34ff44563174742b42ea0323d88283b832ae2ebf732a  scripts/b2/worktree.py
f3b6eaf83ae898916fe451053df6f51e79ce17506ce7885da381cb7d575ef078  scripts/live/guard.py
```
