# B2 step notes

## C-4

- **Delivered:** The dev pilot ran all 8 dev questions once on arms W, D and N, through `scripts/live/bench.py`. All 24 runs ended ok. The four `pharma-score` steps then ran with no failed extract and no audit violation. The go rules pass for `b2-pilot`, and the pilot rules gave no stop. The result is in design slot O-39, and the spreads are in section 11.3.
- **Spend:** The agent runs cost $5.02 against the $15 cap. Extraction made 24 gateway calls, which are not priced in the run records. Two earlier start attempts stopped before any run and spent $0.
- **Rulings and BLKs:** BLK-28 set the bench script's allowed steps. BLK-29 added the role keys, BLK-30 granted the role groups CAN_USE on the bench warehouse, and BLK-31 compiled the deployed layer for the arm D guard. The BLK-30 rerun passed the BLK-26 check, so BLK-26 is closed. BLK-27 (a) let slow dev question CQ21 run in the pilot.
- **Departures from the plan:** Six questions moved off the role COMMERCIAL_ANALYST before the pilot, with no query, text or key change, against the design 7.1 rule that no dev question changes between C-3 and the pilot. The go rules (B-9) merged during the run, and the lead held that merge until the run ended.
- **Follow-ups:** The pilot revision batch rewrites CQ02, CQ12, CQ21 and GQ19 for speed before C-5 seals, and C-7 rechecks them. The W gap spread for O-24 from C-1 is due before the tag.
