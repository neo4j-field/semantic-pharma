# B2 blocked

One entry per question, block or stop. Each new line of `runs-local/b2/watcher.log` is copied here.

## Watcher log

- 2026-11-27T21:56:08Z watcher: started. Informational, closed.
- 2026-11-27T21:56:09Z watcher: B1 done: phase check ALL PASS, wrote the B1 done marker. Informational, closed.
- 2026-11-27T21:56:09Z watcher: the lead is starting under ug, pid 95975, so no resume. Informational, closed.

## Open

### BLK-1 2026-11-27T22:10:39Z Builders cannot run git in their worktrees

- **What happened:** The `x-record-azure-fixtures` and `x-sqlglot-guard-harness` builders were denied every git command. The denied forms were `cd <worktree> && git status` and `cd <worktree> && git rm <two files>`. `cd <worktree> && grep ...`, `ls` and `wc` run. `.claude/settings.json` allows `Bash(cd *)`, `Bash(git status)` and `Bash(git rm *)`, and the guard hook printed no "Blocked by" message. So the denial most likely comes from Claude Code's built-in check, which treats `cd` followed by `git` in one command as needing approval. `dontAsk` turns that into a denial.
- **Why there is no way round it:** The builder agent file says to begin every call with `cd <worktree> && `. A subagent's `cd` does not carry over to its next Bash call. `CLAUDE.md` forbids `git -C`. A bare `git` in a subagent runs in the lead's worktree. The rules say a denied command is never retried another way. So the lead did not try other shapes and does not run git for the builders.
- **Gap in Phase 1:** The smoke test ran the brief's command shapes from the main session, where `cd` carries over. It did not run `cd <worktree> && git ...` from a subagent.
- **What stops:** Every builder branch, so Phase 2 (b2-design and the X deletions) and every Phase 3 track. Track Q needs B-3, which is a builder branch. Nothing is runnable.
- **State:** Both deletion branches are still at `89eb39f`, nothing committed or pushed. The `x-sqlglot-guard-harness` worktree holds one uncommitted edit to `langgraph.md` line 325. The `b2-design` builder hit the same denial on `cd <worktree> && git status` and `git add`. Its edits to `docs/b2/design.md`, about 28 lines, sit uncommitted in its worktree, and the branch is still at `89eb39f`. It notes that `cd <worktree> && uv run ...` is needed too, for the fast check.
- **Needs from the operator:** A fix to a pinned setup file and a re-approval. Possible fixes:
  - Allow the compound form in the permission setup, if Claude Code lets a rule cover it.
  - Change the builder and reviewer agent files, and the lead's start of a subagent, so git runs without a `cd` in the same command.
  - Start each builder with its worktree as its working folder.
  - Some other route the operator picks.
  After the fix, the lead resends the same briefs to the same builders.
