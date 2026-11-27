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
ccaab653f59749efd18e456d28b584a87fa12f6aba95ed565fddd5b0847faccb  CLAUDE.md
fdb48b9ef42064f35c96e2227e2405e63bce08981ccb266199f219e0e5327820  .claude/settings.json
cc4f6cede7ca5ca61ac061ed6a8223509f25d70061e94b9e9077bf7758570acb  .claude/hooks/guard_bash.py
b0ff6de495cf1f36f690f0eb28afff39c76bed809f3c0c901d753b8d942e2e31  .claude/hooks/guard_rules.py
cf8f04e437b5869699731606773bcf738072c92515aae4ec8f93a1ed326eb793  .claude/hooks/notify.py
f499792b19a5674f00f7083f595d0b857e296651072757f165664c5581d898ba  .claude/agents/builder.md
4a2ce0005448efad40ea0ed866af73b98ee0a48afce85f64a7e29569c4406bf5  .claude/agents/key-checker.md
cd6796e053c30b1a5f3875559c4a33396b98e58cb418ead8480b5498cc5eae92  .claude/agents/question-author.md
98e05e29b9d82047260005743772589336875a1d8fc673b26e0914689a757866  .claude/agents/reviewer.md
9603ce22f3dbfe3a43a0d526cd1b1f4c6933896bddd033d4aaae7b3e167f5540  .claude/personas/lead.md
214e1220ec6f3122722adbf7b746917a850f9b1beb745f629a54a0755872eb2f  .claude/skills/no-emdash/SKILL.md
32fa5c5f59d67e872b054223781b2c65873a7823059835ebb75dd8d3efe9d062  .claude/skills/python-focus/SKILL.md
61dc16074610561aca5703a7556ce848f0e73c73b6e337bc7d91f002b5fa11f4  .github/workflows/b2.yml
b8c157b3da3816a24c7730089444432483e3c965c327a6e196040007b95a8f50  scripts/b2/codex-readcheck.sh
085c7d23622c673eca6b5d53b80f7ce8d61ec96254179f07ddad9edc577e98ff  scripts/b2/codex-run.sh
fbc307938d44c41f6f320b701fdfa839d7aefb3053bc8476288ef8c0ecbbc854  scripts/b2/ci_wait.py
70043548f2a7ad648a00d36e4fc22b085d02154ba1156febd62a293aa6b65e1d  scripts/b2/duck.py
a18f930e69c9d591aaa7897a688b8fa7f13076cf16c29230a9c805310392558c  scripts/b2/fast_checks.py
7a55cff7b8d1a1bc7dd02eb62a7f4a525af59617542f7d8f6b183f65f614af13  scripts/b2/launch.py
c79e82aa0c80b0d19b8b4e7f73b275b846465902b7e3fcfe364fb1045b2f10e9  scripts/b2/wait_b1.py
2fb77a1269729f18568bbdb6c41f1671794ddf5fddd640623436bbfe53212944  scripts/b2/watcher.py
5e0c63c120f524bc958a34ff44563174742b42ea0323d88283b832ae2ebf732a  scripts/b2/worktree.py
f3b6eaf83ae898916fe451053df6f51e79ce17506ce7885da381cb7d575ef078  scripts/live/guard.py
9f89538bf246a8add5e55dedb6bb2469d9c89aebd95a61e1b0b0d994369b07f1  tests/scripts/test_b2_codex_scripts.py
5010f06857f777338e5047e81aecdd7d933a184a7e175f43db93b156678af5a3  tests/scripts/test_b2_ci_wait.py
4480a7407e032e5ca5605d2c12f00f1bb50f696212afca88a6f5da1bc9678eca  tests/scripts/test_b2_duck.py
6f622e8bad2d423883a927b09e54019c1a831c8b172b2ebb78387fc9c76a63ef  tests/scripts/test_b2_fast_checks.py
c8edbc8c35ef6c99cae343ace2a504fede05c32b49c395af51439ec8eeb56237  tests/scripts/test_b2_guard.py
e786b53f9e6cec0dcbe9f4545c369987b1836811105915ea970078da464a9c58  tests/scripts/test_b2_launch.py
```
