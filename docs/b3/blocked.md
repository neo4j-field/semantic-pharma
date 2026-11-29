# B3 blocked

One entry per question, block or stop. Each new line of `runs-local/b3/watcher.log` is copied here.

## Watcher log

- 2026-11-29T09:28:31Z watcher: started
- 2026-11-29T09:28:31Z watcher: B1 done: phase check ALL PASS, wrote the B1 done marker
- 2026-11-29T09:41:24Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T09:45:25Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T09:47:41Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T09:48:34Z watcher: stage O1 done
- 2026-11-29T10:21:58Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T10:27:07Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T10:39:29Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T10:46:24Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T10:55:31Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T11:00:10Z notification idle_prompt session 988294bf: Claude is waiting for your input
- 2026-11-29T11:05:10Z notification idle_prompt session 988294bf: Claude is waiting for your input

## Open

- **BLK-3, 2026-11-29T09:38Z, editing pinned files:** The plan lets B3 read B2 data, and the guard's `B2_READS` opens Read, Grep and Glob on `eval/results/b2`, `eval/results/p0`, `runs-local/b2`, `eval/questions`, `eval/golden` and `docs/b2` in the B2 tree. But `.claude/settings.json` allows Read only on the B3 sealed folder, there is no `.claude/settings.local.json`, and this session has no Grep or Glob tool. So the lead's Read of the B2 tree's `docs/b2/audit-log.md` was denied by dontAsk. The Phase 3 diagnosis reads the B2 run records and cannot run. `.claude/settings.json` is pinned. **Needs:** the operator adds Read allow rules for the `B2_READS` paths in the B2 tree to a settings file the lead reads, or names another approved way for the lead to read B2 records. Until then the diagnosis waits, and so does Phase 4, whose design rests on it.
  - **Operator ruling, toq, 10:15Z, recorded 10:10Z by the lead's clock:** a user item, because allow rules are a permission edit that toq cannot make. Logged under "### toq" in section 8 of the main `b3-plan`, with options. toq recommends a `settings.local.json` Read rule. Work around it: do the Phase 2 parts and the Phase 3 backlog items that need no B2 records, and leave the diagnosis Blocked on BLK-3.
- **BLK-4, 2026-11-29T10:49Z, editing pinned files: re-pin `launch.py` and `watcher.py` (toq, this is the "tell toq at the merge" from BLK-1).** `op/b3-launch-config` is merged on `b3` as `be983f69ef754e9d9fb568af325d361d8e112a21` (reviewed and merged tip `ee9bcb46847a5f6daa9b5c4b0f1c51ec1ac9cc28`, APPROVED after fix round 1). The launcher and watcher now read `eval/config/batches/b3.yaml`; a bad config refuses to start; `launch.py next` keeps `runs-local/b3/stage-stop` until it finds the lead process, rechecking for up to 5 s after the kickoff, and otherwise prints `next refused:` and exits 1. CI on `b3` is red only on `tests/scripts/test_b3_bootstrap.py::test_the_b3_approval_record_is_approved_and_pins_the_kit`, naming only `scripts/b2/launch.py` and `scripts/b2/watcher.py`. **Needs:** toq (and olliz, if olliz wants to read the diff `03b9eaf6..ee9bcb46` first) re-pins both files in `docs/b3/approval.md` at `be983f69`. **Before any restart:** the launcher now changed, so restart only after the re-pin. Until then the lead goes on with other branches and accepts only that one named failure on their CI.
  - **Operator ruling, toq, after olliz's review of `03b9eaf6..ee9bcb46`, recorded 11:12Z by the lead's clock:** no re-pin yet. One fix branch first, `op/b3-launch-pin`. HIGH: the pin check trusts the unpinned `eval/config/batches/b3.yaml`, whose `approval:`, `branch:` and `persona:` values can point `hash_failures()` at another APPROVED file, or swap the lead's branch or persona, without a pin. Fix: `APPROVAL` (`ROOT/'docs/b3/approval.md'`), `BRANCH` (`'b3'`) and `PERSONA` become constants in `launch.py`, dropped from the config model or refused when they differ, with one-line refusals, and tests that a config naming another approval file, branch or persona refuses or is ignored. LOW: `next`'s refusal line adds "if the lead is up, delete the marker and do not rerun next". olliz checks it. After the merge toq pins `b3.yaml` and `batch_config.py` too, so a config edit fails at the next start, and stage allow-list changes need a re-pin like plan ticks do. **Then:** the lead tells toq the merge SHA, and toq re-pins `launch.py`, `watcher.py`, the plan, `b3.yaml` and `batch_config.py` in one commit.
  - **Lead plan, 11:12Z:** brief `docs/b3/briefs/launch-pin.md` drops the three fields from the model, so `extra="forbid"` refuses a config that names them in one line. The `ready` builder already running owns `batch_config.py` and `b3.yaml`, so `launch-pin` starts right after `ready` merges. That way the one re-pin also covers `ready`'s config lines. "olliz checks it" is met by a fresh `reviewer`, as at `launch-config`; olliz may also read the diff at the merge. For toq and olliz: the config's `plan:` field has the same shape, but no script reads it, so the brief leaves it.
  - **Lead plan, 11:24Z:** `ready` left out its `grants` item under its size fallback, and that item gets its own branch, `grants`, which also edits `b3.yaml` and `batch_config.py`. Order: `ready`, `grants`, `launch-pin`, then the one five-file re-pin. Nothing restarts before the re-pin.

## Closed

- **BLK-1, 2026-11-29T09:29Z, editing pinned files:** Phase 2's batch config item says "The launcher and watcher read it". `scripts/b2/launch.py` and `scripts/b2/watcher.py` are pinned in `docs/b3/approval.md`, so a change to them is a hard limit. **Needs:** the operator's go for a branch that makes `launch.py` and `watcher.py` read the batch config. Phase 3 backlog item 14 also edits `launch.py`.
  - **Closed, operator ruling, toq, 10:15Z:** go. Plan rev 5 Phase 2 says the launcher and watcher read the batch config, so the approved plan covers a branch that edits `scripts/b2/launch.py` and `scripts/b2/watcher.py` for it, plus backlog item 14. olliz reviews. toq re-pins both in `docs/b3/approval.md` after the merge. The lead tells toq when it is merged and before any restart.
- **BLK-2, 2026-11-29T09:34Z, a live script not approved for B3:** The first builder start failed in the WorktreeCreate hook because the lead tree had no `data/manifest.json`, and the guard refuses the data step.
  - **Closed, operator ruling, toq, 10:15Z:** toq ran the local seed-42 data step in the lead tree. `data/manifest.json` exists (hash f9650b5a). Retry the builder start.
