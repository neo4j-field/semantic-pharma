# B2 approval record

**Status:** APPROVED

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

## GPT co-author

Codex writes half the questions and keys the other half. This sends the business spec, the data dictionary, sample data and the holdout text to OpenAI on the operator's ChatGPT login. Codex spend is billed to that login and sits outside the $236 cap.

| Item | Value |
|---|---|
| Runner | `scripts/b2/codex-run.sh`, the lead's only way to run Codex |
| Model | `gpt-6-sol`, reasoning effort `high` |
| Codex version | `codex-cli 0.172.0` |
| Authoring runs | 1, timeout 7200 s |
| Revision runs | 4, timeout 3600 s each |
| Keying runs | 2, timeout 3600 s each |
| Rekey runs | 3, timeout 3600 s each |
| Attempts per run | 2; a third attempt is refused |

The script refuses any other Codex version. An update during B2 is a stop that waits for the operator's re-approval. A run succeeds only when the question validator passes on its outputs. A failed `codex login status` is an infra stop. It uses no attempt and never starts the Claude fallback. The script writes a line to the watcher log, and the lead copies it into `blocked.md`. Known limit: `codex login status` reads only the local login, so a token revoked mid-run passes the recheck and the failure then uses an attempt.

## Lead

The lead runs Claude `opus` at effort `high`, in `dontAsk` mode with project settings only. The launch script starts `claude` directly, with no ug, through `/usr/bin/env -u VIRTUAL_ENV -u PHARMA_ENV_FILE`, so no subagent's `uv run` sees the lead's `.venv` and no inherited `PHARMA_ENV_FILE` reaches the lead. The lead uses the operator's own Claude login. Codex runs directly, with no ug, at the version in the table above. Live checks read the two benchmark IDs from `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-scratch/b2-live.env`, which the launch names in `PHARMA_ENV_FILE` when it exists. The user writes that file outside git, and no agent reads it.

## Managed settings file

Claude loads the OS-managed file `/Library/Application Support/ClaudeCode/managed-settings.json` in every session, whatever `--setting-sources` says. `setup`, `start` and every lead resume pass when the file is absent. When it is present, they refuse when it holds `hooks`, `permissions.allow`, `permissions.defaultMode`, `permissions.additionalDirectories`, `disableAllHooks`, `apiKeyHelper`, `env.ANTHROPIC_BASE_URL` or `env.CLAUDE_CODE_USE_GATEWAY`, or anything under them, or when it cannot be read as JSON. The last four would turn off the guard or send the lead through the AI Gateway, which a `ug claude` run puts back in the file. The check reads key paths only, never values. Nothing pins the claude version, so `start` and every resume add a line with `claude --version` to `runs-local/b2/launch.log`.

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

Each line is `<sha256>  <path>`, with the path relative to the B2 worktree. The guard and kit tests `tests/scripts/test_b2_*.py` are pinned, so a builder cannot weaken them, and the launch script refuses a `test_b2_` file with no line here. The live scripts other than `scripts/live/guard.py` are not pinned, because their bodies merge later under review.

```
6c4ce759d8bf186e6e8c61c140b1e6be76e7215e6221252ef792dd068ca21a41  CLAUDE.md
2b47ed7f1c5d027b1e55c4ae15f00b9af1d490c1582fab8eb7a2baf5b95892f5  .claude/settings.json
cc4f6cede7ca5ca61ac061ed6a8223509f25d70061e94b9e9077bf7758570acb  .claude/hooks/guard_bash.py
a932601db0a54f5846d75c604c49b06bc4a81853867b64b9d979a060e921782a  .claude/hooks/guard_rules.py
202eae87f15609256bf22e523ebf867e9aab0643431ed73251c03daa2ccc1cbe  .claude/hooks/make_worktree.py
cf8f04e437b5869699731606773bcf738072c92515aae4ec8f93a1ed326eb793  .claude/hooks/notify.py
b39b2196fb8f6dd37ab0873ada07dd5c386154280c72530be9ac74424c6a5528  .claude/agents/builder.md
2151e5101ffa0b2d4d86bb8de84758966947e4661ae7fa41524b55f6a8899305  .claude/agents/key-checker.md
fbb7bc841bdd990c04a1c75819c071bcef4578036397a088622c91a406299c10  .claude/agents/question-author.md
cb0c4d0a3071e607190d863daba92ff20ffc7b3962a4333f183a6252cbe33a0b  .claude/agents/reviewer.md
e65a05c67625644dedfce885b957f8d8e64544484187bed395900bc09ef74f32  .claude/personas/lead.md
214e1220ec6f3122722adbf7b746917a850f9b1beb745f629a54a0755872eb2f  .claude/skills/no-emdash/SKILL.md
32fa5c5f59d67e872b054223781b2c65873a7823059835ebb75dd8d3efe9d062  .claude/skills/python-focus/SKILL.md
445d94321082ae0772f84b8676262dbce2299d216c74ed79af5d2ed01d2551f1  .github/workflows/b2.yml
b8c157b3da3816a24c7730089444432483e3c965c327a6e196040007b95a8f50  scripts/b2/codex-readcheck.sh
78ef5dd888bc9f17cb54e00f16fed83d9b81f39e954449248d6b871990dbff98  scripts/b2/codex-run.sh
226864b18977c0f2db11f60b85308791a975048f9011dd975d9ad764bc266cf7  scripts/b2/ci_wait.py
238dd44e607719efa885213721d1e15771c4e90febb4a8051a817b676b6e5360  scripts/b2/duck.py
f3696ed53b65774d21ba49a71bb158019c7c8ce153c6db729f79c3d15c50bf29  scripts/b2/fast_checks.py
0de23ecb06c371239a45912a4c6f6fc6cceb9f828843148049ee96f5de61dc43  scripts/b2/launch.py
c79e82aa0c80b0d19b8b4e7f73b275b846465902b7e3fcfe364fb1045b2f10e9  scripts/b2/wait_b1.py
7c050677515206d4cd80805d16421a1b72a94d6e6e12bf6195ecb6478ffaa8c3  scripts/b2/watcher.py
9a931feb5e1779a32f7670c25871791e0239a97c55a39b35a41af61abeb9b8b3  scripts/b2/worktree.py
f3b6eaf83ae898916fe451053df6f51e79ce17506ce7885da381cb7d575ef078  scripts/live/guard.py
c69b56f4859fd210b1f321a0d91ddcad404fe7964099dd0da47f881a02e2a3f5  tests/scripts/test_b2_codex_scripts.py
27b7fe23c672f40e6e5217db188788bba7d8bd8a38ff6eba321874074ec6830c  tests/scripts/test_b2_ci_wait.py
571b4ce03fb5efc9065d0261cd84563707ed526fa7c0f5a8f1f90edfa0aed2b9  tests/scripts/test_b2_duck.py
b3dcab013ee48c65839ddf1f0f4e9c6a9544f868b8ea099da989ecfe034ace54  tests/scripts/test_b2_fast_checks.py
cd862c420eb456ffceeaad85b9066030fbfbd2b0ac54b495bd1346df8627c775  tests/scripts/test_b2_guard.py
e03c8553cbde58d894c69ce645de47851615517b6fd6abe68b9d232d6b57434f  tests/scripts/test_b2_launch.py
d4cbff17a7588b415eba3cd5417f2a1a96e0e4f7148f94a887877df13fa5ac7c  tests/scripts/test_b2_worktree_hook.py
```
