# Brief: q-check-shapes

**Track:** Q, step B-4 tooling: the question validator, part 1 of 4. **Branch:** `wp/q-check-shapes`. **Written:** 2026-11-28T00:24:25Z by the lead.

## Goal

Start `scripts/b2/check_questions.py`, the question validator that both question authors, Codex and the lead run on a sealed author folder. This part builds the command, the folder layout, the file models, the id rules, the trap note file, the neutral wording check and the key-check run list. Later parts add the fact and SQL rules (`q-check-facts`), the per-author mixes (`q-check-mix`) and the rerun mode (`q-check-rerun`). Leave clean places for them, but write no code for them now.

Read these first. They are the spec, and they agree:

- `docs/plans/codex-questions.md` Part 2, sections 5.2, 6 and 8: the fields, the layout and the question and key-check file shapes. `.claude/agents/question-author.md` and `.claude/agents/key-checker.md` carry the same Part 2 text. Read them, never edit them, because they are pinned.
- `docs/b2/design.md` section 5.2 "Validator columns" and section 6 "Route key format".
- `scripts/b2/codex-run.sh`, lines 130 to 180: how Codex's runs call the validator and read its exit code.

## Acceptance rules

1. **Command:** `check_questions.py <folder>` checks a sealed author folder. It prints one line per failure as `<path relative to the folder>: <rule>`, then exits 1. With no failure it prints `OK` and exits 0. A line never holds question text, a key value or SQL, because the lead's records go into git. It names the file, the field and the rule only.
2. **Author venv only:** The script imports only the standard library, `duckdb`, `sqlglot`, `pydantic`, `yaml` and `duck` from its own folder. It runs in the author venv, which holds nothing else. It finds the manifest at `Path(__file__).resolve().parents[2] / "data" / "manifest.json"`, as `duck.py` finds `data/`. A test reads the script's imports with `ast` and checks this list.
3. **Layout:** The folder holds `reads.log`, `summary.yaml`, and one or more of `author/`, `gpt-fallback/` and `keycheck/`. Each author half holds `questions/<ID>.yaml`, `sql/` and `trap-notes.yaml`. `keycheck/` holds `inbox/` and `keys/`. A missing required file is a failure.
4. **Ids and columns:** The column comes from the id prefix, never from the `author` field (design 5.2 "Validator columns"). `CQ` is the Claude column and `GQ` the GPT column. Ids run `<prefix>01` to `<prefix>24`, and a file's name is its id. Within one author half all ids share one prefix. `gpt-fallback/` is checked on its own, always against the GPT column, so its ids must be `GQ`. A test runs the validator on a folder that holds both `author/` and `gpt-fallback/` (design 5.2 requires this test).
5. **Question file model:** A Pydantic model with `extra="forbid"` holds every field of the Part 2 section 8 question file, with the allowed values: `set` dev or eval, `skill` C1 to C6 or S1 to S7, `platforms` a non-empty subset of databricks and fabric, `difficulty` easy, medium or hard, `hop_count` 0 to 4, `author` GPT or Claude, `tool_shaped` null, `key_status` final or needs_trap, and an optional `dropped: true`. Each answer schema fact has `name`, `type` (value, set, ranked_list or boolean), `tolerance`, `weight` (main or supporting), `key_source` (sql, spec or policy), `prompt`, `key`, plus `sql` or `policy_cite`. A file that does not load into the model fails with the field path from the Pydantic error.
6. **Key-check file model:** A model with `extra="forbid"` for `keycheck/keys/<OTHER_ID>.yaml`: the id, `run`, the answer schema with keys, the route key, `w_answerable` and its note, `reading`, `ambiguities` and the SQL paths (Part 2 section 8 "Key-check files"). The other half's ids take the other prefix.
7. **Run list:** Every id in the highest-numbered `keycheck/inbox/run-<n>.yaml` has a key file whose `run` is n.
8. **Trap notes:** `trap-notes.yaml` lists notes under ids `TN<nn>`. Each note gives its tables, the rows or condition to plant and the expected effect. Every `trap_notes` id a question names exists. A note that holds a question id of either prefix fails.
9. **Neutral wording:** Question text fails when it holds a word with an underscore, a platform word, or a whole-word, case-insensitive match of a manifest table or column name that is not a plain word. The platform words are Databricks, Fabric, Unity Catalog, lakehouse, Genie, Neo4j and graph. A name counts as a plain word when it has only letters and at least one vowel (a, e, i, o, u or y), so `region` and `plant` pass and `whslr` fails. Digits elsewhere in the text are allowed. State this rule in the script's docstring. One table-driven test covers the cases.

## Paths

```paths
scripts/b2/check_questions.py
```

Tests go in `tests/scripts/`, in a new file such as `tests/scripts/test_check_questions.py`, with small fixture folders built in `tmp_path`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file. The scripts package has no line budget, but the test ratio applies: at most 1.2 test lines per source line.

## Docs to update

Only the script's docstring: the command, the exit codes, the column rule and the neutral wording rule.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/q-check-shapes` and run `uv run python scripts/b2/ci_wait.py wp/q-check-shapes <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 200 lines of script and 220 lines of tests.

## Rulings already made

- **Id prefixes:** `CQ` for Claude and `GQ` for GPT. They show no skill, set or difficulty. The lead's author briefs give them.
- **Plain word:** The vowel rule in rule 9 is the lead's ruling on Part 2 self-check 5's "one plain word". The author view holds no dictionary, and both authors run the same check, so the rule is fair to both.
- **Exit codes:** `codex-run.sh` treats any nonzero exit as a validator failure, so 0 and 1 are enough.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
