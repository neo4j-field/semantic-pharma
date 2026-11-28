# Brief: r-pilot-inputs

**Track:** R, step C-4. **Branch:** `wp/r-pilot-inputs`. **Written:** 2026-11-28T21:55Z by the lead.

## Goal

The dev pilot needs three inputs that do not exist yet. Build all three.

1. **Question set script:** A fixed script, `scripts/b2/question_set.py`, turns the two authors' sealed question files into the files the runner and the scorer read. The lead runs it. You never run it on the sealed area and never read the sealed area.
2. **Pilot plan:** The plan file `eval/plans/pilot.yaml`, which `pharma-bench run --plan` and `pharma-bench manifest --plan` read.
3. **Ignore lines:** Two `.gitignore` lines, so the manifest's tree check passes. `write_manifest` and `check_manifest` in `src/pharma_eval/agent/manifest.py` refuse any untracked file outside `docs/` that is not ignored. Today the Aura reset leaves `semantic/neo4j/snapshot/` untracked in the lead's tree. The pilot results under `eval/results/<phase>/` would then block a resume of the same phase. Those results hold question text, so they must never enter git.

## Background you need

- **Author files:** Each author folder holds one YAML file per question in `<author folder>/author/questions/<id>.yaml`. The fields are id, set, skill, platforms, difficulty, hop_count, w_answerable, w_answerable_note, tool_shaped, author, role, purpose, question, reading, route_key, answer_schema, forbidden_tables, key_status, current_output, duckdb_seconds, misreadings and trap_notes. `set` is `dev` or `eval`. A dropped question has `dropped: true`. `purpose` is a YAML list of strings and `platforms` is a list of `databricks` and `fabric`. The two author folders are `question-author/` and `codex/` under the sealed root.
- **Runner format:** The runner loads a C2 file through `load_questions` in `src/pharma_eval/questions.py`, with the header rules in `src/pharma_data/question_header.py`. Each entry needs `id`, `category`, `role`, `question` and `check`, and may have `platforms` and `purpose`. Holdout files are passed as `holdout_questions` and must carry `holdout: true`. The plan model is `src/pharma_eval/agent/plan.py`, and every holdout file must sit under `holdout_dir`.
- **Scorer format:** `pharma-score ... --schemas <folder>` reads `<folder>/<id>.yaml` through `load_answer_schema` and `load_route_key`, and the report reads `skill` and `hop_count` from the same files. The author files already have that shape, so the scorer reads a plain copy of them.

## Acceptance rules

1. **Inputs and outputs:** `uv run python scripts/b2/question_set.py <sealed root> < /dev/null` reads every `*.yaml` in `<root>/question-author/author/questions/` and `<root>/codex/author/questions/`. It writes `<root>/run/dev.yaml`, `<root>/run/scored.yaml` and `<root>/run/schemas/<id>.yaml`, and removes any other file under `<root>/run/`. It takes that one positional argument and no option or flag.
2. **C2 files:** `dev.yaml` holds the questions with `set: dev` and `scored.yaml` those with `set: eval`, in id order, each with a top-level `holdout: true`, `version: 1` and the `as_of` from `data/manifest.json` under `guard.ROOT`, or the repo root the other `scripts/b2` scripts use. Each entry maps `id` to `id`, `skill` to `category`, `role` to `role`, `question` to `question`, `reading` to `check`, and copies `platforms` and `purpose`. A question with `dropped: true` is left out of both files.
3. **Schemas:** `schemas/<id>.yaml` is a byte-for-byte copy of each author file, dropped ones included, because the scorer reads only the ids a record names.
4. **Checks before it ends:** The script loads both C2 files back through `load_questions(path, holdout=True)` and every schema through `load_answer_schema`. It exits 1 with one line naming the file, never a question's text, key or SQL, when a load fails, when an id appears in both author folders, or when a role is not in `Role`. It exits 0 and prints only the counts per file.
5. **Same bytes:** Two runs on the same inputs write the same bytes, so the manifest's holdout hash is stable.
6. **Pilot plan:** `eval/plans/pilot.yaml` validates through `load_plan` with these values:
   - `manifest: runs-local/b2/pilot-manifest.json`;
   - `questions: []`;
   - `holdout_dir: /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/run`;
   - `holdout_questions` with only `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/run/dev.yaml`;
   - one phase named `b2-pilot`, with `sections: [s1]`, `questions: [CQ03, CQ08, CQ14, CQ21, GQ08, GQ12, GQ16, GQ23]`, `arms: [W, D, N]`, `seed: 1795901935`, `workers: 1` and `cap_usd: 15`.
   A comment at the top says it is the C-4 dev pilot plan, that the pilot never reruns, and that the cap is design section 12.1's.
7. **Ignore lines:** `.gitignore` gains `/semantic/neo4j/snapshot/` and `/eval/results/b2-*/`, each under a one-line comment that gives the reason above. Every B2 phase name starts with `b2-`.

## Paths

```paths
scripts/b2/question_set.py
eval/plans/pilot.yaml
.gitignore
```

Matching tests go in one new file, `tests/scripts/test_question_set.py`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file.

## Docs to update

Only the script's docstring: say what it reads and writes, that only the lead runs it, and the exit codes. Load `no-emdash` before writing it.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_question_set.py < /dev/null`.
- Push `wp/r-pilot-inputs` and run `uv run python scripts/b2/ci_wait.py wp/r-pilot-inputs <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 220 changed lines

## Tests

Build a fake sealed root under `tmp_path`, with two or three made-up questions per author folder. Write no real question text.

- Rules 1, 2, 3 and 5: one test runs the script's main on the fake root twice. It checks the C2 entries' mapped fields, the id order, that a dropped question is left out of the C2 files but has its schema copy, that a stale file under `run/` is gone, and that both runs give the same bytes.
- Rule 4: one table-driven test over an id in both folders, an unknown role and a broken answer schema. Each row exits 1 and its output holds no question text from the fake files.
- Rule 6: one test loads `eval/plans/pilot.yaml` through `load_plan` and checks the phase values.
- Rule 7 needs no test.

## Rulings already made

- **Sealed area:** Builders and reviewers never read the sealed area. Your tests use only fake folders under `tmp_path`.
- **No fallback branch:** The GPT half is in `codex/`. The Codex fallback did not happen, so the script reads no `gpt-fallback/` folder.
- **Policy tags and traps:** The author files carry no policy tags or trap ids for the runner, and the runner uses neither, so the C2 entries leave them out.
- **The pilot seed** `1795901935` was taken from the clock by the lead before the pilot, as O-22's seed was.
- **One plan per step:** The pilot gets its own plan file, because a plan runs all its phases and the pilot runs alone. The scored plan `eval/plans/b2.yaml` comes later, on Track R.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Builders cannot remove untracked files, so make no probe files.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_question_set.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
