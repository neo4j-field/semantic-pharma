# B3 tool contract, phase R1

**Status:** Draft for seq's review, 2026-12-06. The B3 driver wrote it for phase R1 of `docs/b3/b3-improved.md`. It binds lanes A to E. A change to this file needs seq's check before any lane builds on it.

## What this contract fixes

- **Every tool:** Each tool of arms W, K, D, N and G is listed, with its inputs, its outputs and the lane that builds it.
- **Mirrors:** Every D tool has an N mirror, and every N tool has a D mirror. No tool lives on one layer only [M1].
- **Equal behavior:** Each mirrored pair returns equal results on the same fixture inputs, under the comparison rule in its row [M7].
- **Descriptions:** The two tools in a pair have the same description, except for the platform terms listed below [M7].
- **No operational data:** No layer stores warehouse rows. A tool that returns data runs SQL on the bench warehouse at call time.

The schemas themselves live in one place, `src/pharma_semantic/shared/tool_contract.py`, as today. Lane E owns that file. This contract says what the schemas must be. The code is the record.

## Base tools

| Arm | `list_tables` | `describe_table` | `run_sql` |
|---|---|---|---|
| W, K | Yes | Yes | Yes, refuses semantic-layer statements |
| D | Yes | Yes | Yes, may read the metric views |
| N | Yes | Yes | Yes, refuses semantic-layer statements |
| G | No | No | No |

- **G gets no base tools:** Decision 6 of the plan says every G answer comes through Genie. The harness gains a per-arm switch for the base tools, which lane E builds. W, K, D and N keep today's behavior.
- **D's `run_sql`:** It may read the metric views, as today. N cannot read them, but `query_metric` gives N the same metrics.

## The mirrored pairs

Each row is one pair. "D" is the arm D tool and "N" is the arm N tool. Lane B builds the D side, lane C builds the N side, and lane E writes the schema and the cross-layer test.

| # | D | N | State today | Inputs | Output | Equal when |
|---|---|---|---|---|---|---|
| P1 | `uc_get_context` | `get_context` | Both exist with different inputs | `question`, `role`, optional `focus` list | Concepts, metrics, tables, join paths, business rules, policies, prior decisions and certified query names that apply | The sets of knowledge item keys are equal |
| P2 | `uc_describe` | `describe_object` | N side is new | `object`: a table, metric or certified query name | Comment, columns with type, comment, allowed values, unit and status, tags, constraints. A metric adds its definition. A certified query adds its inputs and text | Equal after the platform-term mapping |
| P3 | `uc_query_metric` | `query_metric` | Both new | `metric`, `role`, optional `dimensions` list, optional `filters` list of `{column, op, value}` | The SQL it ran and up to 200 rows | Equal rows on the fixture warehouse |
| P4 | `uc_join_path` | `join_path` | Both new | `from`, `to`: each a concept or a table name | The ordered steps of the chosen approved join paths, with each transform | Equal output |
| P5 | `uc_trace_supply_exposure` | `trace_supply_exposure` | N side is new | `supplier_id`, optional `material_id` | The certified query's rows | Equal rows on the fixture warehouse |
| P6 | `uc_shortest_bom_path` | `shortest_bom_path` | N side is new | `material_id`, `finished_good` | The certified query's rows | Equal rows on the fixture warehouse |
| P7 | `uc_get_reference` | `get_reference` | Both exist | `set_name`, optional `key` | The reference rows | Equal rows, as today's test checks |
| P8 | `uc_check_policy` | `check_policy` | Both exist | `tables`, `role`, `purpose` | Allowed or not, the policies and the compliant alternative | Equal output, as today's test checks |

### Notes on the pairs

- **P1, one input shape:** `uc_get_context` took a list of object names in arm T. It now takes the same inputs as N's `get_context`. A matcher in `src/pharma_semantic/shared/` turns the question and focus into concept names, so both layers pick the same concepts. Each layer then serves those concepts' content from its own store. Lane A builds the matcher from N's current `context_terms` rule.
- **P2, richer facts:** Allowed values, units and status come only from the shared knowledge. Lane A declares them there, each citing its `b2-diagnosis.md` item. No layer samples the warehouse to find allowed values, because that would copy data into the layer.
- **P3, the metric tool:** The metrics are the ratified metrics in the shared knowledge, given as an enum in the schema. Dimensions and filter columns must be ones the metric declares. D runs `MEASURE()` over the metric view. N builds plain SQL from the same shared metric spec. Both run on the bench warehouse.
- **P3, checking equal rows:** D's `MEASURE()` cannot run offline. The offline test checks that both sides compile from the same shared spec: the same source table, expression, dimensions and filters. The R5 smoke pass runs one fixed call per metric on both sides and checks equal rows. That call uses no question, so it fits Decision 9.
- **P4, the join path rule:** This rule is fixed for both sides:
  1. **Direct paths:** Return every approved path in `join_paths.yaml` whose two ends match `from` and `to`, in either direction. A table name matches a path when one of its steps reads that table. Sort them by path name.
  2. **Chained paths:** If there is no direct path, return the shortest chain of approved paths that join end to end, by number of paths, up to 3. If chains tie, return the one whose path names, read in order, sort first.
  3. **No path:** Return the error "no approved join path". Never build a join that the shared knowledge does not hold.
  - N walks its JoinPath nodes. D reads the same paths from its compiled layer. Neither side may use any other join source.
- **P5 and P6, certified queries:** Both sides run the same SQL from `semantic/shared/certified/`. D calls its Unity Catalog function. N reads the certified query text from its graph node and runs it on the warehouse. The graph holds no supply or bill-of-materials rows. The report says that N's mirrors run warehouse SQL, not graph walks [N5].
- **New certified queries:** Lane A may add a certified query to `semantic/shared/certified/` only with a citation. Each one becomes a new named pair under this pattern, through a change to this contract and seq's check.

## Arm G

| Tool | Inputs | Output | Built by |
|---|---|---|---|
| `genie_ask` | `question`, `role` | Genie's answer text, its SQL and up to 200 rows | Lane E wires the arm. Lane D builds the space |

- **Space:** G's Genie space is fresh, compiled from the shared knowledge after lane A.
- **Identity:** G runs as each question's role principal, with CAN_RUN only [S3].
- **Dropped items:** The compile report lists every shared item that Genie's limits drop [S4].
- **Out of D:** `genie_ask` leaves arm D. Arm T is removed.

## Arms after R3

| Arm | Prompt | Tools beyond the base tools |
|---|---|---|
| W | `warehouse` | None |
| K | `knowledge` | None. The knowledge text is in its prompt |
| D | `databricks` | P1 to P8, D side |
| N | `neo4j` | P1 to P8, N side |
| G | `genie` | `genie_ask` only, with no base tools |

## Descriptions and prompts

- **The prompts:** Each arm's system prompt is the same base text, plus one line per tool built from the tool descriptions. So equal descriptions give equal prompts, apart from the tool names.
- **The platform-term map:** The two descriptions in a pair must be equal once the D side's terms are swapped for the N side's terms:

| D term | N term |
|---|---|
| `uc_` tool-name prefix | No prefix |
| Unity Catalog object | knowledge graph node |
| metric view | metric |
| Unity Catalog function | certified query |

- **The check:** Lane E's test applies this map to every pair and checks that the descriptions are equal. A difference not in the map fails the test. Adding a row to the map needs seq's check.
- **Memory writes:** The N-only memory sentence appears only when `memory_writes` is on. The B3 plans leave it off, so it is not a difference in B3.

## Who builds what

| Lane | Builds |
|---|---|
| A | The shared matcher for P1. The allowed values, units and status for P2. The ratified metric specs for P3. Any new certified query. The 16 gap items. Lane A owns `KNOWLEDGE_OPEN_GAPS` and K's text in `prompts.py` [N4] |
| B | The D side of P1 to P6. Its metric views and functions |
| C | The N side of P1 to P6. Its Cypher statements and graph nodes |
| D | G's Genie space compile, the dropped-item list and the subset draw script |
| E | Every schema in `tool_contract.py`, `arms.yaml`, the adapters, the base-tool switch for G, the rest of `prompts.py`, and the cross-layer and description tests |

## Rules for every lane

- **No pool information:** Builders and lane reviewers never read the sealed folder, the pool, its keys, the B2 records, the pre-registration pool slot or `eval/results/b3-cal*` [M3, S6].
- **Citations:** Each layer change cites its `b2-diagnosis.md` item or its line in this contract. The lane reviewer checks the citation.
- **Tests first:** Each pair's cross-layer test is written before either side is built. It fails until both sides pass it.
- **No-stall rules:** Each brief copies the No-stall rules from `CLAUDE.md`.

## Questions for seq

1. **P1:** Is a shared question matcher right for parity? The other way keeps each layer's own matching, which would let a score gap come from matching, not knowledge.
2. **P3:** Is the offline spec-equality test plus one R5 equality call per metric enough to show equal behavior?
3. **G:** Is dropping the base tools from G right, so that every G answer comes through Genie?
4. **The platform-term map:** Does it hold the right four rows?
