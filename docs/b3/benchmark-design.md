# B3 benchmark design

The design file for Phase 4 of `docs/plans/b3-plan.md`. Phase 4 is Not started. This file started early with the answer format contract, by toq's ruling of 2026-11-29T15:55Z, made at the user's request. The tuned arm D plan joined it at 16:22Z, by plan rev 7. The other Phase 4 items join it when Phase 4 starts. It holds no question text, no keys and no SQL.

## Answer format contract

**Decision:** The next benchmark fixes the answer format at the source. Either the answer contract or each question states the format it wants:

- **Rates:** Rates are given to 4 decimals.
- **Dates:** Dates are given as ISO dates.
- **Signs:** The sign convention is stated.
- **Entities:** The question says whether it wants the name or the code.

**B2 evidence:**

- daz hand-sorted the B2 extracts. Most strict-0 runs gave a right answer in a format the scorer rejects: W 16 of 25, D 16 of 21 and N 17 of 21.
- `GQ24` is a sign error, and `b2_D_GQ24_r1` and `b2_N_GQ24_r1` scored differently with the same figures. See `docs/b3/b2-diagnosis.md`.
- For B2's answers, the B2 report uses daz's lenient score, which replaces O-16. Backlog item 26 ports it onto `b3`. Its rules cover code-to-name aliases, digits-only keys, a fixed list of date formats, a rate tolerance of half a unit of the last stated digit with a 0.1 pp floor, and the first number after a digit-free lead-in.

**Both scores pre-registered:** By toq's ruling of 2026-11-29T16:01Z, the Phase 4 pre-registration fixes both the strict and the lenient score for every hypothesis. Lenient is strict OR lenient, so it never turns a pass into a fail. On B2, it flipped 48 runs from 0 to 1, and the headline moved to W 0.882, D 0.934 and N 0.934.

**Why at the source:** Each scorer rule accepts one more format after the fact. A stated format removes the miss before the run, so a format miss stops looking like a wrong answer.

## Fact prompts

**Rule:** A fact's extract prompt asks for the claim the answer makes, never for every name it mentions. A good example is "Which brands does the answer say are below safety stock? Quote them." A bad example is "Which names does the answer give? Quote them." This comes from the user's go, relayed by toq at about 17:12Z.

**B2 evidence:** On GQ17 the key was right, and all 6 runs named only the key's brand as short. The bad prompt also picked up the brands each answer named as not short, so the extract failed the set. See `docs/b3/b2-diagnosis.md`.

**Versioning, by olliz:**

- **B3 version:** The new fact prompt rule is a B3 prompt version. The B2 prompt is never edited in place.
- **B2 replay:** The B2 scoring replay keeps the B2 prompt or the recorded extracts.
- **Pre-registration:** The pre-registration names the prompt version.
- **Rescore label:** Any B2 rescore with the new prompt is labelled a rescore.

**Where it goes:** The rule is in all three Part 2 copies, word for word. toq added it at the user's request to `.claude/agents/question-author.md` in `6a3546da`, then to `.claude/agents/key-checker.md` and `docs/plans/codex-questions.md` in `33485cd6`. Author briefs no longer copy it by hand. The operator item is closed.

## Tuned arm D plan

**Status:** Planning only, by plan rev 7 (`5ea03d39`, toq, olliz's go). The user chose "Send as a B3 proposal" in daz's dialog at about 16:35Z. Each of these needs the user's go, asked through daz: fix 1's tool code, the layer changes, every live call and the redeploy. No builder is briefed for this item until then.

**B2 evidence:** In B2's 228 headline runs, arm D took 32.5 s more per run than arm N. daz split the gap from the raw logs, per tool against N's matching tools:

| Part | D | N | Note |
|---|---|---|---|
| Model time | 50.3 s | 34.1 s | 7.5 turns at 6.7 s against 5.8 turns at 5.9 s |
| Genie | 8.6 s | none | 0.32 calls a run at 27 s each, slowest 62 s. All 24 runs with a Genie call were fully right |
| `describe_table` | 6.5 s | 3.4 s | 4.2 calls against 2.8 |
| `uc_*` functions | 5.6 s | 0.4 s | `uc_check_policy` 2.7 s a call against 0.56 s for `check_policy`. `uc_trace_supply_exposure` 13 s a call |
| `run_sql` | 10.4 s | 9.4 s | D is faster per call, 1.9 s against 2.6 s, so the SQL is not the cause |

The parts sum to about 34 s, because N's own `get_context` and `check_policy` time offsets them. The biggest part is model time from extra turns, so fewer turns is the main lever. The lead reruns daz's timing script, `semantic-pharma-b3-scratch/tool_time.py`, on the archived B2 records to confirm these numbers before the pre-registration fixes them.

**Candidate fixes, in order of the time each can save:**

1. **UC context tool:** An arm D tool like N's `get_context`. It returns comments, tags, metric views and join paths in one call, to cut turns and `describe_table` calls. The tool code is an offline build. Its brief and size estimate go to the user through daz first.
2. **Genie tuning:** Instructions, example SQL and trusted assets. The other option is metric views in place of Genie for simple metrics.
3. **Precomputed tables:** Policy and lineage tables in place of the slow `uc_*` functions.
4. **The GQ22 outlier:** A look at the GQ22 run of 689.5 s, where no single tool call took over 62 s. The lead does this offline from the B2 raw log, and the result goes in `docs/b3/b2-diagnosis.md`.

**Warehouse:** A serverless or warmed warehouse is an infrastructure change, not layer tuning. If the design uses one, every SQL arm runs on the same warehouse setup. The report shows the warehouse change apart from the layer change. It is a live step after B3, with its own cost estimate.

**Fairness:** D and N get the same tuning budget, recorded as hours plus a list of changes, as the tuned layer plan item says. The pre-registration fixes this before any scored run. Tuning uses only the dev questions, never scored or pool questions. Fixes 2 and 3 build example SQL and precomputed tables, which can encode answers. So the pool's text-similarity check runs against the dev questions too, and seq reviews each fix's example SQL and tables for overlap with the pool.

**Arms and comparisons:** The B3 batch adds an untuned D arm on the same B3 pool, with the B2 layer as deployed. The pre-registered paired gaps are tuned D against untuned D, N and W, all within the B3 batch. B2's D numbers appear only as descriptive context, because B2 ran other questions. Context and cost metrics 1, 2 and 7 apply to tuned D as well, so a turn saving that costs tokens shows up.

**Power and size:** The untuned D arm is one more arm in the run count. With the knowledge-only arm, the two layer-only arms, tuned D and untuned D, each model runs on 7 arms. The power estimate counts all 7 for each model. If the cost passes the user's cap, the fixed-budget fallback keeps tuned D against untuned D and tuned D against N as the comparisons with the most runs, because they are what this plan tests.
