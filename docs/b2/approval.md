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

The script refuses any other ug or Codex version. An update during B2 is a stop that waits for the operator's re-approval. A run succeeds only when the question validator passes on its outputs. A failed `ug auth-token` is an infra stop: it uses no attempt, writes a line to the watcher log and `blocked.md`, and never starts the Claude fallback.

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
d593d903f474c38bf94268151e3fef655d948d36801c9f7b60d86cea79248853  CLAUDE.md
eacdd38afc4613d0c977e41d847708fce9e1e4308670a20b6b09a9fa1ffc17b8  .claude/settings.json
cc4f6cede7ca5ca61ac061ed6a8223509f25d70061e94b9e9077bf7758570acb  .claude/hooks/guard_bash.py
1c92c67cac7fbad28d33516b4166126024259e96275899c5eefc66d2ca1c48ee  .claude/hooks/guard_rules.py
cf8f04e437b5869699731606773bcf738072c92515aae4ec8f93a1ed326eb793  .claude/hooks/notify.py
9461d6bc2377c7c2fcb759610b23b04d98910ec56e41ffec13e9685a8b2b7bda  .claude/agents/builder.md
471f421cbea421875fd5c9023e578b630ccf49aa460b5151cc862b1913fae642  .claude/agents/key-checker.md
809423150f0f7a415172768d81a5ce43128a4de3197b0f1a901e73bb706563d4  .claude/agents/question-author.md
1cb7d567dca0daeaa19f916fd5b448a855f1b15fba24d26cd2364646dc152437  .claude/agents/reviewer.md
75afa7e068dab595f36c95f1267f2f44d637fe35ed72380a8d2e9855166514cf  .claude/personas/lead.md
214e1220ec6f3122722adbf7b746917a850f9b1beb745f629a54a0755872eb2f  .claude/skills/no-emdash/SKILL.md
32fa5c5f59d67e872b054223781b2c65873a7823059835ebb75dd8d3efe9d062  .claude/skills/python-focus/SKILL.md
65888e4df81cbd78d11d2439b4eb3a561c07d0c975d874cbf22e9aca18ed7617  .github/workflows/b2.yml
a988b30b2d1b8a3c9c5683239a8f61c1af753a26f771dd432f3aa45058e0bed7  scripts/b2/codex-readcheck.sh
9a1b86d73d9312516188add652cbb5afe643aef77d1d85605ba73b1c93df82a9  scripts/b2/codex-run.sh
70043548f2a7ad648a00d36e4fc22b085d02154ba1156febd62a293aa6b65e1d  scripts/b2/duck.py
6c5f000a54239a35339fc3ad1057f2aaee53ef0bad8460a2a2377ce26be880c7  scripts/b2/fast_checks.py
0e75d63ba40c5c81b747ddad094ecd755bc402e799bc8469d72e5b20686514a9  scripts/b2/launch.py
6d3c8c4bda9d73810ee21745464ae3faacab7ec27004fd274e2490ed7474b727  scripts/b2/wait_b1.py
0b6c82f68544e607b45d6436686d9882bf7502b5b3de904380c937a635ab21f5  scripts/b2/watcher.py
5e0c63c120f524bc958a34ff44563174742b42ea0323d88283b832ae2ebf732a  scripts/b2/worktree.py
f3b6eaf83ae898916fe451053df6f51e79ce17506ce7885da381cb7d575ef078  scripts/live/guard.py
```
