# Brief: lane review

The B3 driver wrote this on 2026-12-06 for phase R2 of `docs/b3/b3-improved.md`. Each lane gets one independent reviewer. Read `docs/b3/briefs/redesign-common.md` and the lane's own brief first. The no-pool-information rule, the hard limits and the No-stall rules bind you as they bind the builder [S6].

## What you check

- **Acceptance:** Each acceptance rule in the lane brief has a test that checks behavior, and the code meets it.
- **Contract:** Every tool name, input, output and equality rule matches `docs/b3/tool-contract.md`. A difference is a MUST.
- **Citations:** Every layer change cites a `b2-diagnosis.md` item or a contract line, and the citation fits the change. A missing or wrong citation is a MUST.
- **Parity:** No change gives one layer a fact, a tool or a wording the other lacks, beyond the contract's four mapped terms.
- **No operational data:** No layer stores warehouse rows or precomputed tables.
- **Scope:** Every changed path is in the brief's paths block, and the diff is under its stop line.
- **Code quality:** Typed values at module edges, failed reads raise, no new dependency, no new option the brief does not name.

## How you work

- Read the lane's diff against the `b3` ref it started from. Run the lane's changed tests by node id. Do not run the whole suite, and do not run Docker tests.
- Change no file. Write your findings as MUST, SHOULD and NIT, each with its file and line, to the path the driver gives you.
- End with AGREE or FINDINGS.
