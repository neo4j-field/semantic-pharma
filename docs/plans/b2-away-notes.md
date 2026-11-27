# B2 notes for the operator, 2026-11-27

These notes are for your review when you're back. They log what was done while you were away and what still needs you. No dialogs were opened.

## Decisions you made before leaving

- **Stages:** B2 runs in stages of 4 to 5 hours, and you start each one. The plan's "## Stages" section has the rules, the stop marker `runs-local/b2/stage-stop` and the launch `next` command. The estimate is about 13 to 17 stages: 5 to 9 offline and 8 live.
- **Contradictions:** All 11 design draft fixes are applied to the proposal, the plan, the brief and the draft's section 15.
- **Draft use:** `docs/plans/b2-design-draft.md` is the lead's Phase 2 starting doc.

## olliz's Phase 1 kit review: 22 findings

olliz read the b2 worktree, ran nothing live, paid or Codex and edited nothing. All 22 findings looked sound, so I accepted all of them.

| # | Finding | What happened |
|---|---|---|
| 1 | `/usr/bin/python3` is 3.9.6, and worktree.py, fast_checks.py and notify.py crash on it | Sent to the build agent. Session commands use `uv run python`. olliz then warned that a hook failing with any exit code other than 2 lets the call through, so a hook on the venv python turns off silently whenever the venv is missing. So the hooks stay on `/usr/bin/python3`, 3.9-safe and stdlib only, and a test runs them there. I added that guard_bash.py fails closed: any error exits 2. The smoke test sends `git add .` to the live hook and confirms the deny. olliz's next point: an error while the module loads still exits 1, so the hook's top level holds only stdlib imports and constants, and the rule import is wrapped to exit 2. The subprocess test asserts exit 2 on a deny case |
| 2 | Author `duck.py` and `check_questions.py` commands have no allow rule | Sent to the build agent: add exact-shape rules and check `~` vs the expanded path in the smoke test |
| 3 | `duck.py` requires `--log`, but the agent files don't pass it | Sent to the build agent |
| 4 | Commands that don't match a rule: `git push -u`, `git merge-tree`, `ps -o ...`, a `timeout` prefix, bare forms, SendMessage | Sent to the build agent: fix builder.md, add rules, test the prefix and bare forms in the smoke test |
| 5 | The `scripts/b2/**` Edit deny blocks B-4 from writing check_questions.py | Sent to the build agent: narrow the deny to the pinned files |
| 6 | Bash can write pinned files with `sed -i`, redirects, `tee`, `sort -o` and `find -fprint` | Sent to the build agent. A hook bullet was added to the plan |
| 7 | The ug/codex command-word deny is missing from the hook | Sent to the build agent |
| 8 | Nothing fences the main checkout, so `uv sync` or a commit could hit B1 mid-run | Sent to the build agent. A hook bullet was added to the plan |
| 9 | Bash can read `~/.databricks`, `~/.codex`, `~/.ucode` and main's `runs-local/` | Sent to the build agent. The plan's name list was extended. This was a small plan change |
| 10 | `git add -u`, `:/` and `*` pass the broad-staging check | Sent to the build agent |
| 11 | Raw-substring author blocks could stall authors, for example on `echo holdout` | Sent to the build agent: match path parts instead |
| 12 | check_python isn't anchored to the worktree | Sent to the build agent |
| 13 | The fast check's DOCS_NAMED lets every brief edit the plan file | Sent to the build agent |
| 14 | mypy, ruff and ruff format failures, and no failing-query transpile test | Sent to the build agent |
| 15 | A missing trailing slash in brief_paths | Sent to the build agent |
| 16 | CLAUDE.md and lead.md say 2 rekeys, but the plan says 3 | Sent to the build agent, along with the C-6 per-run attempt cap |
| 17 | Four Codex rules are missing from CLAUDE.md and lead.md | Sent to the build agent |
| 18 | The codex-run.sh exception to the timeout rule is missing | Sent to the build agent |
| 19 | Some agent files leave out `set -euo pipefail` and the stall rule | Sent to the build agent |
| 20 | CLAUDE.md Paths leaves out check_questions.py | Sent to the build agent |
| 21 | The kit differs from the plan in 5 places | The kit keeps the plan's `codex-run.sh` and `codex-readcheck.sh`, with an absolute-path rule. I updated the plan text to match the kit on globbed tables, the venv (pyyaml in, pyarrow out), the copied-folder author view and the hook's tool list |
| 22 | Parts still missing mid-build | Expected. The build agent has the list |

olliz confirmed these as OK: pyproject.toml adds no dependency, the secrets grep is clean, the skill copies match, duck.py locks file access, a push to `b2:main` is denied and the sealed-area denies work.

## Waiting on you

- **Pushes:** Every push still needs you.
- **The stage starts:** B2's first stage starts only after you run the launch script.

## Status of other work

- **Phase 1 build agent:** Done. See the Phase 1 section below.
- **olliz:** I sent olliz the kit commits and file list for a re-check.
- **Phase 2:** See the section below.

## Phase 2 progress

- **Design doc draft:** A builder subagent is working the 11 resolved contradictions into the draft's body. It fills the slots the B-2 builder owns that need no live data, and it fixes drift from today's source edits. It edits only `docs/plans/b2-design-draft.md`, in the main checkout, so nothing touches the b2 worktree the Phase 1 agent owns.
- **Builder done:** The draft is 577 lines with no em dashes, and its backup is `/tmp/b2-design-draft.orig.md`. All 11 resolutions are in the body, and section 15 keeps the log. It filled O-9, O-33 and O-35, and it proposed values for O-2, O-6 to O-8, O-10 to O-21, O-28, O-30, O-31, O-34, O-37 and O-38. Slots that need live data, the pilot, the seed or tool names stay open. The O-6 turn limit of 40, the O-15 $0.37 per run and the O-28 cost are the builder's own estimates. The O-12 infra limit of 10% of a phase is proposed from B1's runbook ratio.
- **Open for you:** Proposal 5.3 applies the distinct-needs rule to the 40 scored questions, but brief 5.4 implies all 48, dev included. The draft uses 48. I left the proposal unchanged, because that's a rule change for you to make. The reviewer will give an opinion.
- **Fresh review:** The reviewer returned CHANGES NEEDED with 12 findings.
  - The checks that passed: coverage of all 13 B-2 items, all 11 resolutions present with no contradiction, the statistics and power figures recomputed, and no leaks. It accepted most proposed slots and found no invented measured number.
  - Findings 1 to 9 and 12 fit the sources, so the builder is applying them. They cover: a fixed P1/P2 difficulty move as a proposed slot, which question set each H4/H5 table covers, an analysis if B2.b stops for good, the p-value tie rule, how the scorer matches certified queries, keeping `w_answerable` reasons out of git, track Q stops for two blocked cases, a seeded `tool_shaped` draw, a conditional Genie guard rule, and extraction-only reruns charging the section cap and not the reserve.
- **Open for you, from the review:**
  - **Finding 10:** The brief says only "lean to" for the dev skills (O-30) and "spread" for the skill spread (O-31), but the draft's validator rules are exact. An author who follows the brief could fail the validator. The reviewer suggests writing the exact rules into brief sections 5.1 and 5.2. That changes the brief, so it waits for you.
  - **Finding 11:** The reviewer agrees that distinct needs should cover all 48 questions. Builders tune on dev questions, so a dev question that shares an entity and metric pair with a holdout question would let tuning reach the holdout. The fix changes proposal 5.3 from 40 to "all 48". The draft keeps 48 and logs this as C-12, open for you. The lead copies the result to `docs/b2/design.md`, merges it and records the pre-registered hash after launch.
- **Held for the lead:** Track X deletion branches start in the b2 repo, so they wait for the lead and the finished kit.
- **Review rounds:** The reviewer did 3 more rounds, 5 findings and then 1, all fixes inside the doc, and the builder applied each one.
  - The last fix: a pilot floor (P2) moves only non-C2 questions, and before any pilot move each author needs at least 2 non-C2 questions with 3 or more hops.
  - The hop rule needs at least 3 one-hop and 4 or more 3+ hop questions per author. The reviewer confirmed that 4 is required: with 3, a P2 move can lose the only 3-hop or 4-hop question.
  - I checked the final C2 fix in the doc myself. The draft is 621 lines with no em dashes.
- **Phase 2 status:** The draft is ready for the lead to copy to `docs/b2/design.md`. Only your two open items and the slots that need live data, the pilot or the seed remain. The lead still merges it, records the pre-registered hash and starts the Track X branches once the kit is launched.

## Phase 1 results

- **Commits on `b2`:** The kit is in three local commits in the b2 worktree, none pushed. `b13b31e` holds the three plan docs. `d778b1d` holds the kit and its tests. `dc04e36` holds `docs/b2/approval.md`, which says NOT APPROVED and pins 22 file hashes. `main`, tags and other branches were not touched. I checked that the main checkout's `git status` is unchanged.
- **Offline checks:** All exit 0. The 5 new test files give 146 passed and 1 skipped. The skip waits for `check_questions.py`, which step B-4 writes. ruff, ruff format, mypy, strict mypy on the kit and lint-imports pass.
- **olliz's findings:** The build agent applied all 22. It tested 4 live in the smoke and most of the rest offline. Of olliz's earlier 10 Codex fixes, 9 are done. The token cache check, number 8, was blocked: the agent's command was denied twice. It found that ug writes `~/.codex/ucode.config.toml` and `~/.ucode/state.json` without a lock.
- **Paid smoke:** The authoring run exited 0, the keying run exited 0 and the short-timeout run exited 124 after 22 seconds. Nothing was retried. Claude spend was about $0.04. Codex used about 175k input tokens, 145k of them cached, and 1.7k output tokens. That is far under the $3 limit.
- **Process left over:** After the timeout, no codex or ug process was left. But a `sleep 300` that Codex had started was left behind in its own process group, so the plan's process-group kill would not catch it. The agent killed it. I checked, and no such process is running now. I asked olliz for a fix.
- **Not tested:** The desktop notice hook, a hook timeout, the live watcher and resume, and the CI workflow. CI waits for a push.
- **Cleanup:** The smoke outputs moved out of the sealed area to `semantic-pharma-b2-scratch/smoke/sealed-kept/`. The `wp/smoke` worktree and branch still exist. The hook blocks remote branch deletes, so deleting the smoke branch is left to you.
- **Open questions sent to olliz:** These cover the leftover process, the smoke branch delete, the pytest scope, the weak transpile check, readcheck missing subfolders, Codex still creating a memories file, test-only branches failing the 1.2 test ratio, the agent's own choices and three small drifts between the plan text and the kit. The agent's choices were the lead on opus at high effort, `setup` needing APPROVED and a missing validator exiting 2.

## olliz's kit re-check at `dc04e36`

olliz read the kit and ran only `ls`, `grep` and hook probes that feed JSON to the hook, so no command ran. olliz found 5 must-fix problems, 12 smaller fixes and rulings on the build agent's 7 questions. They all fit the plan, so I accepted all of them. The build agent is applying the kit fixes. I applied the plan text changes myself.

- **Must-fix:**
  - The lead's docs use a `~` path for the Codex script, but the allow rules accept only the expanded path, so the first Codex call would be denied.
  - Author agents could still read outside their view through Bash, for example `cat docs/pharma-schema.md` or a recursive grep from the projects folder.
  - The lead could read main's `runs-local/` through a relative path after `cd`.
  - An auth failure in the middle of a run would use an attempt and could start the Claude fallback.
  - The B1 wait script could not wait through a B1 resume.
- **Smaller fixes:** These cover killing leftover processes by their working folder, a dirty tree showing CLEAN, a crash in the line count, a docs rule that let a branch edit the board or audit log, a resume cap that reset each hour, a read check that missed subfolders, a duplicated `blocked.md` entry, a timeout contradiction in the author files, two meanings of exit 2 and a git gc setting.
- **Plan text I changed:**
  - **Line budgets:** The scripts package now has no test budget. Its tests were already 6868 lines against a 1000-line budget before the kit. The 1.2 test ratio now applies only when a branch adds source lines.
  - **Smoke branch delete:** The plan now says you delete `b2-smoke-*` branches, because the hook blocks every remote delete.
  - **Transpile check:** It is described as catching only parse errors and a few functions. The live key check is the real test.
  - **Memories file:** Codex's `memories_1.sqlite` in the clean home is accepted.
  - **Small drifts:** The brief and proposal now say in-memory tables. The brief's Codex log name is `duck-<stamp>.log`.
- **For you, from olliz's question C2:** The 8 live scripts are still stubs. Their real bodies are written after approval, and only a reviewer subagent reviews them. The plan already allowed that. I added olliz's safeguard: the lead records each merged body's hash in the audit log, and any later change to a merged body goes to `blocked.md`. Do you want to see each live script body before it first runs? If so, that becomes a `blocked.md` stop before each live step.
- **Agent identity:** olliz ruled that the hook must fail closed. A subagent with no type, or with a type outside builder, reviewer, question-author and key-checker, is denied. That includes built-in agents such as Explore, which would otherwise get the lead's reach, sealed folder included. I sent this to the build agent as fix 18.
- **Re-check fixes done:** The build agent applied all 18 fixes in 4 more local commits on `b2`. The tip is `f9f9913`, and the approval record is re-pinned and still NOT APPROVED. ruff, mypy, strict mypy and lint-imports pass, and the 4 kit test files give 210 passed. I sent the tip to olliz for a last check.
- **Gate fix, decided:** olliz says the stale line was olliz's own miss in `c7a0e7b`. It must be fixed on `b2` before approval, because the full gate fails every branch until it is. So the build agent is changing that one line on `b2`. After B1, the same one-line change goes on main and merges cleanly. olliz also asked for two small kit fixes: the leftover kill skips the lead's own shell, and a docstring is reworded. olliz accepted every build agent addition listed below.
- **Gate not clean, for you:** The full gate fails 4 cases of `tests/scripts/test_run_scripts.py::test_phase_resume_reads_its_reference`. The test still expects "to 5" at line 1103, but commit `c7a0e7b` changed B1 to 3 blocks. I checked, and main has the same stale line, so the kit did not cause it. B1 runs from main, so only docs change there now. The fix is one line, changing "to 5" to "to 3". Should it go on main after B1, or on `b2` now so the kit gate is clean?
- **Build agent additions:** It added an allow rule, `Bash(shasum -a 256 scripts/live/*)`, so the lead can hash the live scripts. Two of its hook rules are stricter than asked: a recursive search of the whole main checkout is now blocked for everyone, and any file name starting with `.env` is blocked.
- **Untested:** The smoke did not record whether a background Bash task is a direct child of the `claude` process. If it isn't, the watcher sends the lead a harmless nudge every 30 minutes while it waits on B1.
- **Smoke branch:** Delete the `wp/smoke` worktree and the `b2-smoke-*` branches from your own shell when you're back.

## Phase 1 final state

- **Kit tip:** `41562f9` on `b2`, local only. The full gate passes: its last line is CLEAN, and its rc is 0. I checked the log and the tree myself. ruff, mypy, strict mypy and the 211 kit tests all pass.
- **Last commits:** `d9fdf27` fixes the stale B1 test line, "to 5" becoming "to 3". `853adcd` makes the leftover kill skip the script's parent, with a test, and fixes a docstring. The build agent also found that the kill could hit its own helper commands when started from the Codex folder, so it now runs from `/`. `41562f9` re-pins the approval record, which is still NOT APPROVED.
- **For main after B1:** The same one-line test fix, at `tests/scripts/test_run_scripts.py:1103`, goes on main once B1 is done.
- **Audit log entries for the lead:** `docs/b2/audit-log.md` does not exist yet, so the lead adds these two entries, dated 2026-11-27, when it creates it.
  - The Claude author files differ from brief Part 2 by one line, the generic timeout bullet. GPT keeps that line, and it is harmless there.
  - The leftover kill finds processes by working folder under the sealed `codex/` folder. A child that moves out of that folder escapes the kill. The stall check and `ps` are the backstop.
- **What Phase 1 still needs from you:** You review and approve the record by changing its status line to APPROVED and committing it, push `b2` if you want CI to run, and start the first stage with the launch script.
- **olliz's last word:** olliz checked `41562f9` and found no more problems.
- **Plan status:** I ticked the done Phase 1 items in the main checkout's plan and added status notes. The plan copy on `b2` is now one step behind, so it gets re-copied with the next kit commit.
- **Fresh review:** The plan asks for a fresh reviewer subagent to review the kit. I started one. It only reads files, runs the kit tests and probes the hook. Its verdict goes here when it reports.

## Fresh kit review at `41562f9`

- **Verdict:** CHANGES NEEDED. The reviewer confirmed no blocker but listed 13 should-fix items and 6 nits. It ran the kit tests, 215 passed, and probed the hook with JSON only. All 22 pinned hashes matched.
- **What I did:** Every finding checked out where I looked, so I sent them to the build agent. They cover:
  - **Text:** The Codex-keys-first fallback, "or a floor" in the stop rule, and the infra-stop text in the approval record.
  - **Hook:** A reviewer that is read-only in the hook too, the docs-only rule on merges after B2.a, a git timeout with the hook failing closed, pinned files deleted through `git rm`, `uv --directory` into main, globs that reach the secret and sealed folders, more Bash write forms, `git worktree add` into main and the Grep and Glob roots.
  - **Scripts:** Timeouts on the ug version and auth calls, line budgets overshot by parallel merges, stage names such as O2 in the stop marker, and the session file written before tmux starts.
  - **Pins:** The guard tests are now pinned. I added that to the plan's pinned file list.
- **Discussing with olliz:** The launch script passes `--settings ~/.claude/ucode-settings.json`, which loads a settings file the plan and approval record don't name. Its permissions, hooks and env would reach every session unpinned. olliz read its keys earlier: an API key helper, gateway env and one deny rule. I asked olliz whether any env value is secret and proposed naming and pinning the file, with a launch check that refuses allow rules or hooks in it. I also asked olliz to confirm the parallel-merge budget fix.
- **Unverified by the reviewer:** Whether Claude Code reloads settings mid-session, whether a hook timeout lets a call through in this version, and whether SendMessage needs an allow rule in `dontAsk` mode. The smoke showed SendMessage to a subagent working.
- **olliz's rulings:**
  - **Gateway settings file:** Treat its env as secret, because neither olliz nor the reviewer could check its values. The hook will deny any command that prints the environment and any path that names the file. The launch check will compare the file's key names with a list in the approval record and refuse allow rules, hooks, a default mode or extra folders. The file's hash is not pinned, because a rotated header would stop the launch with no clear reason.
  - **Line budgets:** On `b2`, the gate compares each merge with the `b2` before it. On a failure, the lead does not push and writes a `blocked.md` entry, and the next branch for that package cuts lines.
  - I put both rulings in the plan and sent them to the build agent.
- **For you:** Please check that nothing in `~/.claude/ucode-settings.json` would be a problem if a session could read it. No session has read its values.

## Fresh-review round done

- **Kit tip:** `68f51f7` on `b2`, local only. The full gate is CLEAN with rc 0, and the kit tests give 316 passed. The approval record now pins 27 files, the 5 guard and kit test files included, and is still NOT APPROVED. I checked the tip, the clean tree and the gate log myself.
- **Applied:** All 18 fresh-review fixes and both of olliz's rulings, except the two parts below.
- **For you, blocked by the permission classifier:** The build agent was denied twice, so it stopped as told. I won't route this work around the denial, so it needs you or a session you approve.
  - **Key list:** It could not read the key names of `~/.claude/ucode-settings.json` to write them into the approval record's "Flag settings file" list.
  - **Launch check:** It could not add the launch script's check of that file. The check compares its key names with the approval list and refuses allow rules, hooks, a default mode or extra folders. One Edit try was partly applied, so the agent restored `launch.py` to the last commit. The tree is clean.
  - Until both are done, the plan's "Project settings only" text describes a check the kit doesn't have yet.
- **Next:** I sent the tip to olliz with three gaps the build agent flagged. Two have small fixes I plan to make: the hook's pinned list doesn't cover the test files mid-session, and the lead isn't told to run the gate on `b2` after each merge.
- **olliz on `68f51f7`:** OK. olliz probed the hook and every environment-printing form was denied, including `/usr/bin/env`, `uv run env` and `printenv | head`. The secret file reads and the reviewer's writes were denied too. The first gap needs no fix, because pull, rebase, cherry-pick and revert aren't on the git allow list, so they are denied anyway. The build agent is now making the other two fixes: the hook pins the test files mid-session, and the lead runs the gate on `b2` after each merge and pushes only on CLEAN. olliz also noted that until your two blocked pieces are in, nothing stops a later edit to `ucode-settings.json`. Only you edit that file.

## Kit tip `7d3ab65`

- **State:** `b2` is at `7d3ab65`, local only, with a clean tree. The full gate is CLEAN with rc 0, and the kit tests give 319 passed and 1 skipped. I checked the tip, the gate log and the pins myself. On an APPROVED scratch copy, all 27 pins match. The committed record is still NOT APPROVED.
- **What changed since `68f51f7`:**
  - The hook now pins the B2 test files mid-session.
  - Two new deny rules in the kit's `.claude/settings.json` cover Edit and Write on `tests/scripts/test_b2_*.py`.
  - `lead.md` step 7 now merges, runs the gate on `b2` and pushes only on CLEAN.
  - The approval record is re-pinned.
- **Security warning:** A self-modification warning appeared after this round. I checked:
  - The only settings change is the two added deny rules in the kit worktree's `.claude/settings.json`.
  - The main checkout's `.claude/settings.json` change was already there before this session, and I did not touch it.
  - `~/.claude/settings.json` is unchanged since Nov 26.
- **olliz on `7d3ab65`:** The diff is good, but olliz found one must-fix that predates it. The hook checks a redirect target against the starting folder, before it applies a `cd`. So `cd docs/b2 && cat a > approval.md` got past the pinned-file check. Both `cd` and `cat` are on the allow list, so `dontAsk` would not stop it. I confirmed it in the code and sent the fix to the build agent: the check runs per segment against the tracked folder, with test rows for each form olliz probed, then a re-pin. olliz will re-probe the same list.
- **Fix in at `e93fd5b`:** The redirect-after-`cd` hole is closed. The hook now checks each redirect target from both the start folder and the folder the `cd` commands lead to. There are 12 new test rows, and olliz's 7 failing cases fail on the old code. The gate is CLEAN, and all 27 pins match on an APPROVED scratch copy. The record is still NOT APPROVED.
- **Related gap, being fixed:** The build agent found an older gap of the same kind. A redirect inside a quoted `sh -c` or `eval` body was never checked, so `sh -c 'cat a > CLAUDE.md'` got through. I ruled it a fix under your "apply what makes sense" note and told olliz. olliz will re-test both fixes in one pass.
- **Both fixes in at `453ba82`:** The `sh -c` and `eval` gap is closed. olliz agreed with the fix and asked that it stay small, because `dontAsk` already denies `sh`, `bash`, `zsh` and `eval`, so it is defense in depth. olliz also asked that a body that will not parse be denied, not crash, and that is in. The gate is CLEAN, and all 27 pins match on an APPROVED scratch copy. The record is still NOT APPROVED. olliz is re-testing the combined tip.
- **olliz on `453ba82`:** OK, the kit is ready for your approval. All 10 of olliz's `cd` probes and the nested-body rows now give exit 2. So do these edge cases: a subshell, a brace group, `>|`, `&>>`, an absolute or `~` or `..` cd, and a pipe after cd. The controls, such as a heredoc into `docs/b2/board.md`, still pass. olliz's one optional nit is that `pushd` was not tracked like `cd`. It is a one-word fix, so the build agent is adding it with one row and a re-pin. olliz noted that the two blocked item 1 parts are still yours.
- **`pushd` fix in at `0557b91`:** `pushd` now moves the tracked folder like `cd`, with one blocking row and one control. The gate is CLEAN, and all 27 pins match on an APPROVED scratch copy. The record is still NOT APPROVED. I sent olliz the tip.
- **Plan:** I ticked the fresh review in the main plan's Phase 1 and set its status to tip `0557b91`. The plan copy on `b2` still has the older status lines. It is re-copied with the next kit commit, or by you before approval if you want them to match.

## Where things stand

- **Kit:** `b2` at `0557b91`, local only, clean, gate CLEAN, and NOT APPROVED. olliz says it is ready for your approval.
- **Waiting on you:**
  - the two denied item 1 parts: the key list in `approval.md` and the launch check of `ucode-settings.json`
  - checking `~/.claude/ucode-settings.json`
  - the C2 question on seeing each live script before it first runs
  - C-12 and finding 10 from the earlier rounds
  - the stale test fix on main after B1
  - deleting `wp/smoke` and the `b2-smoke-*` branches
  - the throwaway push
  - approving the record, pushing `b2` and running the launch script's setup and start
- **Phase 2:** It starts only when the lead runs, after your approval, so I can't do any more of it from here. The design draft is ready as its starting doc.
- **olliz on `0557b91`:** OK, with no findings. olliz re-ran the `pushd` probes, including a `pushd` inside `sh -c`, and found both pins match. olliz still calls the kit ready for your approval.

## After your return, 2026-11-27

- **Your answers:**
  - **Blocked fix:** I did both parts.
  - **Live scripts:** The reviewer is enough, so no stop before each live script.
  - **C-12:** Distinct needs now covers all 48 questions.
  - **Finding 10:** The brief now states the exact author rules.
  - **Cleanup and push:** I deleted the smoke worktree and pushed one throwaway branch.
  - **Approval:** I flip the record and push `b2` after olliz OKs the new tip, and you run the launch.
- **Flag settings check:** `launch.py` now compares the key paths of `~/.claude/ucode-settings.json` with a new "Flag settings file" list in `approval.md`. Its `setup` and `start` refuse a file that holds `hooks`, `permissions.allow`, `permissions.defaultMode` or `permissions.additionalDirectories`. Only key names are read or printed. A list counts as one value, so adding a deny rule changes nothing. The real file passes. There are 13 new test cases, and one of them checks that no value is ever printed.
- **C-12 and finding 10:** Proposal 5.3 now covers all 48 questions. Brief 5.1 and 5.2 and the two Claude agent files now give the exact dev skill and hop rules. The draft marks C-12 as resolved and says that O-30 and O-31 are now in the brief.
- **Design draft on `b2`:** The runbook agent found that the lead could not read the draft in main. It is now at `docs/plans/b2-design-draft.md` on `b2`.
- **Throwaway push:** I pushed `b2-smoke-push` at `c7a0e7b`, which was already on origin, under the launch git env. There was no prompt. You deleted it from your shell on 2026-11-27.
- **Smoke cleanup:** The `wp/smoke` worktree and branch are deleted. No `b2-smoke-*` branch existed on origin.
- **Kit tip:** The tip is `fb9bb40`, after `a511c3c` for the launch check, `85d2bc7` for the docs and the re-pin. The record is still NOT APPROVED. The gate is running.
- **Runbook:** It is written at `docs/plans/b2-runbook.md`, 353 lines. Its "launch check missing" note predates the check and is fixed in the ug update below.
- **`ug claude`:** You asked for the lead to start with `ug claude`. A background agent is testing it and will update `launch.py`, the plan, the approval record and the runbook. The classifier blocked my first brief because its test ran `ug claude` in `dontAsk` mode. The agent's live calls now use the default mode only. olliz reviews once, after that change.

## Gate and ug follow-ups, 2026-11-27

- **Gate failures:** The ug change passed every gate step except 19 run-script helper tests. Those tests saw the live B1 phase through the real `pgrep`. They now use the stub `tests/scripts/stubs/pgrep`, which counts only processes under pytest's temp folder. The `stub_pgrep` fixture in `tests/scripts/conftest.py` makes it reusable, in `5aa0d0b`. The 67 affected tests pass. The full gate was not run again, as you asked.
- **Settings sync:** `setup`, `start` and every resume now refuse when the flag settings file and the OS-managed file differ, in `3d809cc`. Otherwise ug would ask for a sudo password in the lead's pane. The runbook says how to sync them.
- **Import dialog:** The lead's first launch stops at the dialog for the `~/.claude/RTK.md` import. You answer it once after `start`. The runbook has the step.
- **Managed file:** The guard denies the `ucode-settings.json` path but not the world-readable `managed-settings.json`. You chose to leave it.
- **Databricks token:** The lead and its Bash children carry the token in `OAUTH_TOKEN`, the same as a Codex run. The guard's env-print rules keep it from being printed.
- **Hook timing:** If tracing is ever turned on, there is a short gap between ug starting and the hooks loading. Tracing is off, so nothing changes now.
- **Test scope:** The fast check now runs only the test folders for the changed paths, plus the packages that import them, the root tests and the `test_b2_*` tests, in `6619fbb`. Shared test setup, dependency files and unmapped paths run the whole suite. CI passes `--full`, and the lead runs `--full` at each stage end and on the final tip before the tag. The 401 kit tests pass, and ruff and mypy are clean.
- **Next:** olliz reviews the combined tip. On an OK, I flip the record to APPROVED, verify the pins and push `b2`. Then you run `setup` and `start`.

## CI gate, 2026-11-27

- **What moved:** The whole test suite now runs in GitHub Actions, not in the sessions. `b2.yml` has a checks job and 5 test shards. The local fast check keeps ruff, mypy, the import contracts, the budgets and the fence. It runs pytest only on the changed test folders, and leaves any `src/` change to CI.
- **Waiting:** `scripts/b2/ci_wait.py <branch> <sha>` finds the run for that exact commit and polls it under its own deadline. It logs one line per poll to `ci_wait.log` in scratch and prints green, or the failed jobs and the end of their logs. Builders and the lead run it in the background.
- **olliz findings:** Any `src/` change needs the whole suite (1). On `b2` the scope diffs from `origin/b2`, and a missing or diverged `origin/b2` means the whole suite (2). The whole suite runs in CI on the trial push (3).
- **Merges:** You chose up-to-date merges. The guard blocks a lead merge of a branch that lacks the `b2` tip, so the merged tree is the tree CI tested. After a merge the lead pushes `b2` and waits for its CI run. A red `b2` run is a stop in `blocked.md`.
- **Trial:** `wp/ci-trial` ran 3 times on Ubuntu, then I deleted it. The first run failed 488 tests and the third failed none. All 5 test shards are green at `cc23c3c`. The checks job still fails at the local `b2` step, because `origin/b2` does not exist until `b2` is pushed. The same `--no-pytest` check is CLEAN locally at that tip.
- **Linux fixes:** The run scripts call `/opt/homebrew/bin/timeout`, so the tests job links that path to GNU timeout. `phase-watch.sh` calls the BSD `stat -f %m`, so a new stub `stat` in `tests/scripts/stubs` runs it as `stat -c %Y` on GNU and passes every call through on macOS. The guard reads real files at its tree paths, so the tests job runs from a copy of the checkout at `~/projects/neo4j-field/semantic-pharma-b2`, next to a stand-in main tree. `TMPDIR` points outside `/tmp`, as on macOS. No test or script was skipped or changed in behavior.
- **Open point:** `duck.py` sets `/tmp` as DuckDB's temp folder, and DuckDB lets a query read that folder even with external access off. So a duck query can read any file under `/tmp` on either machine. I left the pinned `duck.py` unchanged and raised it with olliz.
- **olliz review, round 2:** olliz asked for 6 fixes and 1 nit, and you chose all of them. They are on b2 at `c4c050f`. A newer b2 push never cancels a b2 CI run. The lead pushes b2 before the first builder starts and after each brief. A lead merge also passes when b2 moved on only under `docs/`. After a `git merge b2`, four git checks prove the new tip is that clean merge and nothing else. The lead merges the checked SHA. `duck.py` uses a private temp folder, so a query cannot read `/tmp`. The kit settings allow `git merge-base`. olliz is re-reviewing. Linux CI first runs these at the b2 push, before the record is flipped to APPROVED.
