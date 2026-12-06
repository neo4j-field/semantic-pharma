# Resume note for a pool author run

Written 2026-12-06 by the B3 driver for step B3-3. The driver puts this note before `pq-1.md` in every pool run after a group's first. Where this note and `pq-1.md` differ, this note wins. The driver fills `<GROUP>` and `<DRAFTS>`. `<DRAFTS>` names the ids of the group that have SQL files but no question file, or says there are none. It holds no question text, keys or SQL.

## This run is a resume

An earlier run for `<GROUP>` stopped before all 30 questions were written. Start from what is on disk in `<YOUR_FOLDER>`. Read `summary.yaml` and any plan file that the earlier run left in `explore/` for this group, then go on from there. Do not redo work that is on disk unless a self-check fails on it.

- **Drafts first:** Finish any id of your group that already has files in `author/` before you start a new one. <DRAFTS> Never delete or rename a file under `author/`.
- **Exact read log:** Log each path exactly as you open it. If `summary.yaml` does not show both inbox files, `inbox/cal1-w-answers.yaml` and `inbox/cal2-w-answers.yaml`, as read, read them first.
- **Tools:** Use the Read tool for files in your folder, not Bash `cat` or `grep`. You have no Grep tool, so do the open-gap name check by reading each file you write. The driver also scans every new file after the run.

## Write and save one question at a time

- **A partial set is expected:** Never stop early to avoid handing over a partial set. The driver's gate counts the question files on disk and starts another run for the rest. Stopping early wastes the money already spent.
- **One at a time:** Finish one question before you start the next: its question file, its keys and every SQL file the kind rules need. Then save it, log it in `summary.yaml`, and go on.
- **No extra SQL:** Write only the SQL that a key, a hop or a misreading needs. Explore only as much as the next question needs.
- **Hop mix:** Keep to the hop mix in `pq-1.md` across the group's 30. If this run cannot finish the group, prefer the 3- and 4-hop questions the plan still needs, so the group can meet its share.

## The validator on a partial set

The validator fails two lines on your folder that are expected:

- `author/: ids mix prefixes`, because the validator wants one id prefix per folder and yours holds both the KQ and PQ sets. It then stops before its other checks and runs no query.
- The count line for `<GROUP>`, while the group holds fewer than 30.

So the validator cannot check your pool questions in place. After each run, the driver runs it on a copy of the folder that holds only the PQ files, with `--rerun`, and sends you any failure in the next run's prompt. During the run, check each question yourself: run each of its queries with the allowed `duck.py` command, one query per call, and compare the result with the key.

## Report

Add to the report the ids written in this run and the ids of this group still open.
