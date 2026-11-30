# B3 tuned layer plan

**Status:** Draft for olliz's review. The lead wrote it at 2026-11-30T00:07Z, on the user's 23:49Z choice. It is docs only. Nothing in it runs in B3. Every dev run, layer build that changes a deployed layer, redeploy and paid call waits for "After B3" and the user's go.

**Scope:** This file is the plan's "Tuned layer plan" item. It covers how the tuned D layer and the N layer are tuned, on what questions, under what cap, and how each change is recorded. Backlog item 19, the six open knowledge gaps, is folded in. The design file's "Tuned layer plan" and "Tuned arm D plan" sections and pre-registration "Tuning budget" stay the rules. This file adds the steps and the record.

## Inputs

- **Dev set:** The dev set is DEV01 to DEV10 in `eval/questions/dev.yaml`, as `docs/evaluation.md` says. Dev questions have no golden answer, and their runs are never reported. Tuning uses only these 10 questions.
- **Never used:** B3 candidate, pool or scored questions, and their keys. The layer builders and the lead's tuning briefs never read the sealed area.
- **B2 evidence:** The lead proposes that B2's structural evidence may guide which fixes to try. That evidence is daz's per-tool timing split, Table 24's open knowledge items and the diagnosis's routing notes. No fix may encode a B2 question's answer, its SQL or its key. olliz rules on this, as question 3 below.

## Starting state

| Layer | What it is at the start | Source |
|---|---|---|
| Tuned D | B2's arm D tools plus `uc_get_context`, as arm T in `eval/config/arms.yaml` | Fix 1, `uc-context`, merged as `5fce34a9` |
| N | B2's graph layer and arm N tools | B2 as deployed |
| K | Text rendered from the shared knowledge, leaving out the `open_gaps` items | `new-arms`, merged as `bcbc8d96` |
| Untuned D | B2's arm D tools and the B2 layer as deployed. Never tuned | Pre-registration "Knowledge versions" |

Fix 1 was built before the cap exists. Its hours are in the board's `uc-context` lines. The lead proposes that they count against tuned D's cap, as question 1 below asks.

## Steps

1. **Shared knowledge first, backlog item 19.** The held brief `docs/b3/briefs/knowledge-gaps.md` makes both compilers serve the 16 `open_gaps` pairs: every `platforms`, `roles`, `standards` and `teams` item, and the comments of 4 `warehouse_metadata` tables. It is offline code, and `item_parity.yaml` goes to `open_gaps: []`. It lands before any other tuning, in one branch for both layers. K's text then covers the same items.
2. **Baseline dev runs.** These are live and paid, so they come After B3. They are 2 replicates of DEV01 to DEV10 on tuned D and N, on Sonnet, from the step 1 commit. At the design file's per-run costs, $0.280 for D and $0.200 for N, one pass costs about $10.
3. **Gap list.** For each dev run, the lead reads the trace and records each gap in the table below. Dev questions have no key, so a gap is something the trace shows. It is a wrong table or join, a missing business rule, a refused allowed question, a repeated lookup or a slow tool. Each gap names one layer, or both if both traces show it.
4. **Fixes, one branch each.** Each fix has its own brief, review and merge, as any B3 branch does. The candidate D fixes are the design file's 2 to 4: Genie tuning, precomputed policy and lineage tables, and the GQ22 outlier check. N gets fixes only from its own dev gaps, because B2 shows no N speed problem to chase. A gap seen on both layers is fixed in the shared knowledge, under question 2 below.
5. **Recheck.** After each round of fixes, the lead runs one more dev pass, about $10. Tuning stops at the first of these: the layer's hours cap is used, its gap list is empty, or the batch tag.
6. **Freeze.** The knowledge commit, the K text hash and each layer's hours and change list fill their pre-registration slots at the batch tag. The tuned D and N layers are redeployed on the user's go. Then the tuned D readiness test runs, with its smoke run on one dev question per model.

## Record

Each change gets one row in this file's change log, which starts empty. The hours are wall-clock time from the fix brief's commit to its merge, plus the lead's dev-run reading for that fix. Reviews and CI waits count, because both layers pay them alike.

| Layer | Change | Gap it fixes | Dev runs that show the gap | Branch and merge | Hours |
|---|---|---|---|---|---|

| Gap | Layer | Kind | Dev run | What the trace shows |
|---|---|---|---|---|

## Leak guards

- **Example SQL and tables:** Fixes 2 and 3 build example SQL and precomputed tables, which can encode answers. seq reviews each one for overlap with the pool before it merges.
- **Similarity check:** The pool's text-similarity check runs against the dev questions too, as the design file says.
- **Pool authors:** The question authors never see the tuning briefs or the change log.

## Risks

- **Overfitting:** 10 dev questions are a small target. A fix that helps one dev question may help no scored question. The change log names the dev runs behind each fix, so the report can show how narrow each one was.
- **Judging gaps without keys:** The lead judges each gap from the trace, without a key. Each gap row quotes what the trace shows, so olliz or seq can check the call.
- **Untuned D isolation:** Tuned D has its own Genie space under the pre-registration. The lead could not confirm from `eval/config/arms.yaml` that tuned D also reads its own Unity Catalog comments, tags and metric views. If both D arms read one catalog, a tuned D comment change also reaches untuned D. Question 4 below asks for the fix.

## Questions for olliz

1. **The hours cap:** What is the cap for each layer? The lead proposes 6 hours each, with fix 1's hours counted against tuned D's cap.
2. **Item 19:** Does a change to both layers' shared YAML count as tuning? The lead proposes no. It is one change to both layers and K. Its hours go in their own row and count against neither cap. It must land before step 2, so neither layer gets it later than the other.
3. **B2 evidence:** May B2's structural evidence guide which fixes to try, under the rule above?
4. **Catalog isolation:** Does tuned D need its own catalog or schema copy, so that untuned D stays the B2 layer as deployed? If so, that is a deploy step After B3, with its own go.
5. **Dev set size:** Are 10 dev questions enough? More dev questions would need the question authors, and the lead logs that under "Later" unless olliz asks for it.
