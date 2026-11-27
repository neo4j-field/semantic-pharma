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

The lead runs Claude `opus` at effort `high`, in `dontAsk` mode with project settings only. The launch script starts it through `ug claude`, at the ug path and version in the table above. ug checks the Databricks login, then execs `claude` in the same process. Every Claude flag goes after `--`, so ug reads none of them. `setup`, `start` and every lead resume refuse when `ug --version` is not the pinned version. The lead's environment holds the Databricks token that ug sets, the same as a Codex run.

## Flag settings file

`ug claude` rewrites `~/.claude/ucode-settings.json` at each launch and passes it to Claude as `--settings`. The file holds the AI Gateway login. The launch script passes no `--settings` of its own. With one, ug would merge both files and pass the result inline, where `ps` shows it. On a launch from a terminal, ug also mirrors the file into the OS-managed file `/Library/Application Support/ClaudeCode/managed-settings.json`. Claude loads that file in every session, whatever `--setting-sources` says. This list holds the key paths of both files, never their values. `setup`, `start` and every lead resume refuse when either file's key paths differ from this list, or when either holds `hooks`, `permissions.allow`, `permissions.defaultMode` or `permissions.additionalDirectories`. A list counts as one value, so a new deny rule changes no key path. They also refuse when the two files' text differs. ug would then ask for a sudo password in the lead's pane, and the lead would stall. The operator syncs them by running `ug claude` once in a terminal. Neither file's hash is pinned, so a rotated header does not stop the launch.

- `apiKeyHelper`
- `env`
- `env.ANTHROPIC_BASE_URL`
- `env.ANTHROPIC_CUSTOM_HEADERS`
- `env.ANTHROPIC_DEFAULT_HAIKU_MODEL`
- `env.ANTHROPIC_DEFAULT_OPUS_MODEL`
- `env.ANTHROPIC_DEFAULT_SONNET_MODEL`
- `env.CLAUDE_CODE_API_KEY_HELPER_TTL_MS`
- `env.CLAUDE_CODE_USE_GATEWAY`
- `env.ENABLE_PROMPT_CACHING_1H`
- `env.ENABLE_TOOL_SEARCH`
- `permissions`
- `permissions.deny`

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
eec89683cc01e4da16b67abd0e3137a4670b9fbb6fbe183f8f95180e3af5eb19  CLAUDE.md
bc8aad90e1709b653d78d6576676fb6f717c19de89275e327c67457afd3dd061  .claude/settings.json
cc4f6cede7ca5ca61ac061ed6a8223509f25d70061e94b9e9077bf7758570acb  .claude/hooks/guard_bash.py
577d376d682d5abc2b274602f0353726e8b4cc466a867a174caf773ac5bbc4a0  .claude/hooks/guard_rules.py
97a534ad8030ad275849c6681d30ee084bd6ed94f3e05893d12fafa9bdc5a5c1  .claude/hooks/make_worktree.py
cf8f04e437b5869699731606773bcf738072c92515aae4ec8f93a1ed326eb793  .claude/hooks/notify.py
4ddc20b1f8cf8aacdf23b16cd0200f91a2740d55703c5ca4081062e7f2eb4b31  .claude/agents/builder.md
fb5744218f3022a42795ab8514f382fc7a55673432e4d7dcfc17a87ba64087fe  .claude/agents/key-checker.md
42b2b6efbdc986e99f29d5798b80d800a168bbb8919bbd3f9ef9fe40c3722698  .claude/agents/question-author.md
488cc31c9277ff923da13ff5eaa0d6cc4242f2d405b38ef057f3d0a93587aca4  .claude/agents/reviewer.md
2edd76ff98264f88f1cd38cd23f06068f625e0d672ec5de1d73e3c94c1e1bbdb  .claude/personas/lead.md
214e1220ec6f3122722adbf7b746917a850f9b1beb745f629a54a0755872eb2f  .claude/skills/no-emdash/SKILL.md
32fa5c5f59d67e872b054223781b2c65873a7823059835ebb75dd8d3efe9d062  .claude/skills/python-focus/SKILL.md
aa505a66546030b10862f42ffc329e2ad8b01bf94bc6421df53641bb666a6c7d  .github/workflows/b2.yml
b8c157b3da3816a24c7730089444432483e3c965c327a6e196040007b95a8f50  scripts/b2/codex-readcheck.sh
085c7d23622c673eca6b5d53b80f7ce8d61ec96254179f07ddad9edc577e98ff  scripts/b2/codex-run.sh
fbc307938d44c41f6f320b701fdfa839d7aefb3053bc8476288ef8c0ecbbc854  scripts/b2/ci_wait.py
238dd44e607719efa885213721d1e15771c4e90febb4a8051a817b676b6e5360  scripts/b2/duck.py
853c7838b26c3f130e607d2e6b12a229a1d94a80536bd7183856970b456e2e33  scripts/b2/fast_checks.py
7a55cff7b8d1a1bc7dd02eb62a7f4a525af59617542f7d8f6b183f65f614af13  scripts/b2/launch.py
c79e82aa0c80b0d19b8b4e7f73b275b846465902b7e3fcfe364fb1045b2f10e9  scripts/b2/wait_b1.py
2fb77a1269729f18568bbdb6c41f1671794ddf5fddd640623436bbfe53212944  scripts/b2/watcher.py
9a931feb5e1779a32f7670c25871791e0239a97c55a39b35a41af61abeb9b8b3  scripts/b2/worktree.py
f3b6eaf83ae898916fe451053df6f51e79ce17506ce7885da381cb7d575ef078  scripts/live/guard.py
9f89538bf246a8add5e55dedb6bb2469d9c89aebd95a61e1b0b0d994369b07f1  tests/scripts/test_b2_codex_scripts.py
5010f06857f777338e5047e81aecdd7d933a184a7e175f43db93b156678af5a3  tests/scripts/test_b2_ci_wait.py
0595d9a497b973b2c074e896a1c9be61ca93eeda239118d0f2836f2ed4881baa  tests/scripts/test_b2_duck.py
9f242b4aa874c921381cc97920c3d3dd2f4c1e946eee775b3714b9db5eacd6cf  tests/scripts/test_b2_fast_checks.py
9a0a8e88838b009bbb46ee24de4754b396c1f9d75f7f23bcd769be68b21b5e2f  tests/scripts/test_b2_guard.py
e786b53f9e6cec0dcbe9f4545c369987b1836811105915ea970078da464a9c58  tests/scripts/test_b2_launch.py
1f60586248df2bffc95ff7365dfcf4099090d4f38e0716a0dcb9b3d8b51ab735  tests/scripts/test_b2_worktree_hook.py
```
