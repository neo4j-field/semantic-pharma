# Brief: genie-arm

Branch `op/b3-genie-arm`. Track: lane D of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

Arm G asks a fresh Genie space. This lane makes the Genie space compile from lane A's improved shared knowledge, and writes the script that draws G's 30 questions. The space is deployed later, in phase R4, by the driver. Lane E wires the arm.

## Acceptance rules

1. **The space compiles from the new knowledge:** `semantic/databricks/genie/` compiles from the shared knowledge after lane A, with every existing Genie size limit and its test kept.
2. **Dropped items [S4]:** The compile report lists every shared knowledge item, by its knowledge key, that Genie's limits leave out of the space. A test checks that the list plus the served items equals the whole shared item set.
3. **The subset draw script, plan Decision 7:** A new script, `scripts/b2/g_subset_draw.py`, follows the pattern of `scripts/b2/second_draw.py`.
   - **Usage:** `uv run python scripts/b2/g_subset_draw.py <run folder> <seed> < /dev/null`.
   - **The pool:** It reads every `<run folder>/schemas/*.yaml`. The pool is the files with `set: eval` and no `dropped: true`. Each has a `skill_group` of `raw-schema`, `Graph` or `Databricks`.
   - **The draw:** For each group in that order, it sorts the group's ids, shuffles them with `random.Random(f"{seed}:{group}")`, and takes the first 10.
   - **Output:** It prints the 30 ids in id order, one per line, then one line `sha256 <hex>` of those lines joined by newlines. It exits 0. The same folder and seed always give the same ids.
   - **Errors:** It exits 1 with one line when a group has fewer than 10 questions, or a file does not load or lacks a field. That line never holds a question's text, key or SQL.
   - **Tests:** Use fixture question files that you write, with made-up ids and no real question text. Never read the sealed folder. seq reviews the script before the driver runs it.
4. **No live step:** No deploy, no Genie call and no space id in any file.

## Paths

```paths
src/pharma_semantic/databricks/genie.py
src/pharma_semantic/databricks/genie_check.py
src/pharma_semantic/databricks/genie_examples.py
src/pharma_semantic/databricks/genie_export.py
src/pharma_semantic/databricks/genie_instructions.py
semantic/databricks/genie/
scripts/b2/g_subset_draw.py
```

- **Not yours:** The compile report files belong to lane B. If the dropped-item list must live in `compile_report.json`, give lane B the shape in your report, and keep the list's own test here.

## Stop line

Stop and report if the diff passes 400 changed lines.
