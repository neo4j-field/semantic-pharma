# B3 benchmark design

The design file for Phase 4 of `docs/plans/b3-plan.md`. Phase 4 is Not started. This file starts early with one item, by toq's ruling of 2026-11-29T15:55Z, made at the user's request. The other Phase 4 items join it when Phase 4 starts. It holds no question text, no keys and no SQL.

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
