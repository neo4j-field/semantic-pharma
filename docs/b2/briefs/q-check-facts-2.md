# Brief: q-check-facts-2

**Track:** Q, step B-4 tooling, part 2 of 4. **Branch:** `wp/q-check-facts-2`. **Written:** 2026-11-28T05:33:31Z by the lead.

## Goal

Carry the approved `wp/q-check-facts` tip onto `b2` with its nit pass. The reviewer approved that branch at `0121efb59795cd5c0626cdbff7d7fecd56add3a9` with two nits marked fix before merge. Its builder cannot be resumed, and the guard allows only `git switch -c` and `git switch --detach`, so this branch starts at the approved tip under a new name.

The goal, acceptance rules and design of `docs/b2/briefs/q-check-facts.md` still hold. Read it and the current `scripts/b2/check_questions.py` first.

## Steps

1. `git switch -c wp/q-check-facts-2 0121efb59795cd5c0626cdbff7d7fecd56add3a9`
2. Fix the two nits below in one commit. Each extends an existing test row table. Add no test function.
3. `git merge b2`. If it has a conflict, stop and report the conflicting paths. Do not resolve it with new edits.
4. Run the fast check: `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
5. `git push origin wp/q-check-facts-2`.
6. In the background, with no `timeout`: `uv run python scripts/b2/ci_wait.py wp/q-check-facts-2 <new tip> --worktree <your worktree> --reviewed <new tip> < /dev/null`. It must exit 0.

Keep this order: the nit commit first, then the merge, so the nit diff stays apart from the `b2` changes.

## Nits, word for word from the review

1. nit, fix before merge: `scripts/b2/check_questions.py:470` (`source_fails`). The check looks for a `knowledge.` read only in `t.catalog`. `duck.py` attaches `knowledge` as a catalog, so DuckDB also runs a two-part name like `SELECT x FROM knowledge.decisions`. sqlglot parses that name with `db="knowledge"` and `catalog=""`. So a `key_source: sql` fact that reads knowledge passes rule 5, and a `spec` fact that does fails it. The sql case then breaks at the C-3 live check. Fix: read `(t.catalog or t.db).lower()`, and add one row to `test_key_source_matches_the_tables_the_query_reads`.
2. nit, fix before merge: `scripts/b2/check_questions.py:419` (`schema_fails`). The shared-file check compares `part()` results, and `part()` returns `""` for any path off the `sql/<ID>.<part>.sql` pattern. Two facts with different off-pattern paths, such as `sql/a.sql` and `sql/b.sql`, both map to `""`. They get a wrong "two facts share a sql file" line on top of their correct "should be" lines. Fix: compare the facts' `sql` paths, and extend the existing "share" row in `test_sql_files_follow_the_ref_hop_and_mis_names`.

## Acceptance rules

1. Each nit is fixed as written and has its test row. The new tip is the nit commit plus one clean merge of `b2`, and the `ci_wait.py` call above exits 0.

## Paths

```paths
scripts/b2/check_questions.py
```

The test file is `tests/scripts/test_check_questions.py`.

size estimate: 12 changed lines

## Docs to update

None.

## Report

The nit commit SHA, the new tip SHA, the fast check's `diff:` and `exit:` lines, the `ci_wait.py` result, and four counts: fast check exit 3s, denied calls, fix rounds and `git merge b2` commits.

## Rulings already made

- This branch replaces `wp/q-check-facts` for the merge. The old remote branch stays as it is.
- Scope: the branch is about +286 script lines against an estimate of about 180. The reviewer found no unneeded code, so it merges as is on size. Do not cut it.
- The review's Later items (the unescaped `qid` regex, the whole-word prompt match, the `manifest` tuple) are not this branch.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. A review fix extends an existing test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts/test_check_questions.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
- Make no probe or scratch files in your worktree. Every file you create must be one you commit.
