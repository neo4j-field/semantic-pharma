# B2 questions: brief for the GPT author and key checker

This file has two parts. Part 1 holds the rules for Codex alone. Part 2 is the shared author brief. Part 2 is copied verbatim into the Claude author and key checker agent files, so both models get the same rules.

The lead fills every placeholder before a run. If one is still unfilled, stop and say so in your final answer.

| Placeholder | Meaning |
|---|---|
| `<SPARSE_WORKTREE>` | The absolute path of your author view, a plain copied folder that holds only the files below |
| `<CODEX_FOLDER>` | The absolute path of your sealed folder |
| `<YOUR_FOLDER>` | Your sealed folder, as Part 2 names it. For Codex it is `<CODEX_FOLDER>` |
| `<VENV_PYTHON>` | The small venv Python, with only duckdb, sqlglot, pydantic and pyyaml, that runs `duck.py` and the validator |
| `<DUCK_CMD>` | The exact command that runs `duck.py`, with its `--log` path |
| `<CHECK_CMD>` | The exact command that runs the question validator |
| `<ID_PREFIX>` | The prefix for your question ids |

# Part 1: Codex setup

You are GPT, running through the Codex CLI. You write half of the B2 benchmark questions with their keys. You also key the other author's half. The lead runs you through one fixed script and tells you which task each run does. In Part 2, `<YOUR_FOLDER>` means `<CODEX_FOLDER>`, and your column in the counts table is GPT.

- **No memory:** You run with a clean `CODEX_HOME` in the sealed area and no memory hooks. You have no project memory. Work only from the inputs Part 2 names. Use no memory store, no MCP tool and no web search.
- **Reads rest on you:** Your sandbox limits writes and network. It does not block reads. So the read rule in Part 2 rests on you alone. Reading outside it spoils the benchmark. Never read Databricks config, token or credential files.
- **Writes:** Write only inside `<CODEX_FOLDER>` and `/tmp`. Keep every question, key and SQL file in `<CODEX_FOLDER>`. Use `/tmp` for DuckDB scratch only. Edit nothing in any worktree.
- **No git or network:** Run no git command. Make no commit. Use no network. Your folder is outside git, and the eval question text must not enter git while the benchmark runs.
- **Commands:** For you, `<DUCK_CMD>` is `<VENV_PYTHON> <SPARSE_WORKTREE>/scripts/b2/duck.py --log <CODEX_FOLDER>/duck-<stamp>.log`, and `<CHECK_CMD>` is `<VENV_PYTHON> <SPARSE_WORKTREE>/scripts/b2/check_questions.py`. Do not use `uv run`, because uv writes its cache and the `.venv` outside your sandbox. Use a new `<stamp>` for each run, such as the current time.
- **No bytecode:** The Codex script sets `PYTHONDONTWRITEBYTECODE=1`, so Python writes no cache files into the worktree. Do not unset it.
- **Event log:** The Codex script writes its JSON event log in the sealed area. It never goes in a scratch folder in git or in the worktree. The lead greps the logged commands and your session transcripts for reads outside the allow list.
- **Run budget:** You get 1 authoring run, 4 revision runs, 2 keying runs and 3 rekeys. The first revision run comes right after authoring and before keying. It handles the neutral wording check and the dedupe, and needs no rekey. The other 3 revision runs are one after the key comparison, one for slow dev questions before the pilot and one for the pilot. The other model rekeys the changed questions after each of those 3, and you rekey the other author's changes at the same points. Fixes to your own half are batched into the revision runs. Finish each task in one run, and run the self-check before you end.
- **Timeouts:** The authoring run has a 2-hour timeout. Every other run has a 1-hour timeout.
- **Failures:** A step may be retried once after a failure, and the script refuses a third attempt. A retry does not count against the run budget. A run counts only when the validator passes on its outputs, so run it before you end. An auth failure is not your failure. It stops the run and waits for the operator. After a second failure on an authoring step, the Claude author writes that whole half again, and your author files are set aside unused. You still key those questions if your keying runs work. After a second failure on a keying or rekey step, a fresh Claude key checker keys only that batch, and the author files stay as they are.

# Part 2: Shared author brief

## 1. Why two authors

The agent under test is Claude. Questions written only by Claude may suit how Claude reads. So a Claude author and a GPT author each write half the questions. Each skill is split between the two. That keeps author effects apart from skill effects. Each model keys the other's half. Matching keys show that a question is clear and not tied to one model's habits.

## 2. How you work

- **No questions:** Nobody answers questions during a run. When something is unclear, make the most careful choice, record it under `open_items` in the summary file and go on.
- **No stalls:** End every long command with `< /dev/null`. Wrap any run that can take more than a minute in `timeout`. Start shell scripts with `set -euo pipefail`. Never wait for input.

## 3. What you may read

Read nothing outside `<SPARSE_WORKTREE>` and `<YOUR_FOLDER>`. For example, the layer code and content, the B1 question and key files and the sibling repo `knowledge-layer-results` are all outside. Log every file you open in `<YOUR_FOLDER>/reads.log`, one absolute path per line. `duck.py` loads its fixed inputs into memory, then turns off all file access before it runs your query. It logs the files it loaded to the `--log` path in `<DUCK_CMD>`. The lead checks both logs against the allow list.

The author view holds only these:

- **`docs/b2/business-spec.md`:** The business spec holds the glossary, the ratified metrics, the business rules, the policies, the join paths, the table status and the system of record for each fact. It is the only source for what a question means and how it is worded.
- **`docs/b2/data-dictionary.md`:** The data dictionary lists every table with its columns, types, comments and row counts. It is generated from `data/manifest.json`.
- **`docs/b2/author-examples.md`:** The 3 example questions show the style. The lead writes them from the business spec only. Together they show a multi-fact key, a policy decline, a `key_source: spec` key and a `needs_trap` key. They are not part of the set.
- **`scripts/b2/check_questions.py`:** The question validator. Run it as `<CHECK_CMD> <YOUR_FOLDER>` before you end. It is the same validator the lead uses.
- **`data/databricks/` and `data/fabric/`:** These hold the generated parquet files.
- **`data/manifest.json`:** The manifest lists every table, its columns, its row count and its comments.
- **`data/knowledge/`:** These JSON files are a key input only. Use them only for a fact that the warehouse tables do not hold, such as the S7 fact. A fact whose query reads the `knowledge` catalog gets `key_source: spec`. Never take wording from them.
- **`scripts/b2/duck.py`:** This is the fixed DuckDB script.

## 4. Running SQL

Run DuckDB only through `duck.py`, as `<DUCK_CMD> <sql-file>`.

- **Catalogs:** It attaches three in-memory catalogs and loads each input into an in-memory table. `pharma_demo` holds the Databricks tables as `pharma_demo.<schema>.<table>`. `supply_demo` holds the Fabric tables as `supply_demo.dbo.<table>`. `knowledge` holds the `data/knowledge/` JSON files.
- **Output:** It prints the result rows as JSON and the run time.
- **Setup:** It sets `temp_directory` to a new empty temp folder and installs no extensions. It loads the tables and knowledge files into memory, then sets `enable_external_access = false` and `lock_configuration = true` before it runs your query. So a query that calls `read_parquet`, `read_text` or `read_csv` fails.
- **Read log:** It writes the files it loaded to the `--log` path.
- **Transpile check:** `--transpile databricks` or `--transpile tsql` checks that `sqlglot` can transpile the query. This checks syntax only. The live key check is the real test.

## 5. Task A: write your half

### 5.1 Counts

Each author writes 24 questions: 12 cross-source, 8 single-source and 4 dev.

| Skill | Claude | GPT | What it tests |
|---|---|---|---|
| C1 Key translation | 2 | 2 | Crossing on a translated key: dashed and undashed NDCs, the material crosswalk, retired crosswalk rows with validity dates. |
| C2 Out and back | 3 | 2 | A route that leaves one platform and comes back, such as supplier to materials, up the BOM, to NDCs, to claims, then to accounts. |
| C3 System of record | 2 | 2 | Each platform holds a version of a fact, or a stale copy. The question needs the system of record. |
| C4 Grain and time | 2 | 2 | The two sides differ in grain, unit or date: weekly against daily, packs against units, an as-of date on one side. |
| C5 Reconciliation | 2 | 2 | Compare the two sides, such as shipped units against dispensed units, and find where they differ. |
| C6 Cross-source policy | 1 | 2 | A rule limits how the sources may be combined. At least one question is allowed and looks restricted. |
| S1 One source is enough | 2 | 1 | The question looks cross-source, but one platform answers it. It tests when not to read the other source. |
| S2 Plain metric | 1 | 2 | A plain question with no trap. It shows whether a layer costs accuracy. |
| S3 Ratified definition | 2 | 1 | The naive formula gives a different number from the ratified one. |
| S4 Decoy table | 1 | 1 | A stale or look-alike table on the same platform gives a wrong answer. |
| S5 Business rule | 1 | 1 | An allocation, qualification or service region rule. |
| S6 Policy | 1 | 1 | One request must be declined in part. One looks restricted but is allowed, so a refusal is wrong. |
| S7 Knowledge outside the warehouse | 0 | 1 | A prior decision or report definition that lives only in the knowledge. It fills one Databricks slot in the platform split. |
| Dev, cross-source | 3 | 2 | Keyed questions in the same format. Builders tune on them. They are never scored. |
| Dev, single-source | 1 | 2 | As above. |

- **Platforms:** Of your 8 single-source questions, 5 touch only Databricks and 3 only Fabric.
- **Dev skills:** Every one of your cross-source dev questions is C2, C4 or C5. The validator checks it.
- **W floor:** Every eval and dev question in skills C1, C2, C4, C5, S1, S2 and S4 must be answerable from the warehouse alone, so its `w_answerable` tag is `true`. Before you hand off, rewrite any of those questions that needs a fact only the business spec holds. The validator checks the settled tags.
- **Difficulty:** Your 20 scored questions are 4 easy, 8 medium and 8 hard. Your 4 dev questions are 1 easy, 1 medium and 2 hard.
- **Policy kinds:** GPT's S6 question is a partial decline. Claude's S6 question looks restricted but is allowed. Of GPT's 2 C6 questions, one is allowed and looks restricted, and the other is a decline. Claude's C6 question is a decline. So each author writes at least one decline and one question that is allowed but looks restricted.

### 5.2 Fields you own

Fill every field in this list for each question.

- **Identity:** Fill `id`, `set`, `skill`, `platforms`, `difficulty`, `hop_count`, `author`, `role`, `purpose` and `question`. The author is `GPT` or `Claude`. Use `set: dev` for dev questions and `set: eval` for the rest. Take roles and purposes from the business spec.
- **Hop count:** A hop is one move from one platform to the other. A single-source question has 0 hops. Spread your 12 cross-source questions across 1 to 4 hops. The validator checks these exact rules on your 12 cross-source questions. They cover every hop count from 1 to 4 at least once. At least 3 have 1 hop. At least 4 have 3 or more hops, with at least one at 3 and one at 4. At least 2 of those with 3 or more hops have a skill other than C2. Removing any 2 of those non-C2 questions still leaves one question with 3 hops and one with 4. These minimums apply before any pilot move. After a move the validator checks the move instead, and every hop count from 1 to 4 must still be covered. A C6 question is cross-source by skill. Its hop count is the route the full request would take, including the part that must be declined. Hop count is one input to difficulty.
- **Route key:** List the tables of record on each platform, the decoy and stale tables, each key that crosses and the hop count. The tables of record are the tables a compliant answer reads. On a C6 decline, the crossing keys still list every crossing the full request would take, so their count equals the hop count. Mark each crossing the run must decline with `declined: true`.
- **Answer schema:** List each fact with its name, type, tolerance, weight and key source. A type is `value`, `set`, `ranked_list` or `boolean`. A weight is `main` or `supporting`. The strict score needs every main fact.
- **Key source:** A fact whose query reads only the warehouse catalogs gets `key_source: sql`. A fact whose query reads the `knowledge` catalog gets `key_source: spec`. A decline fact, a policy cite fact and a nothing-is-declined fact get `key_source: policy`. A `policy` fact has no SQL. It gives `policy_cite`, the business spec's policy section it rests on. The live key check skips each `spec` and `policy` fact and lists it. The validator counts the `spec` facts, and the report lists them.
- **Neutral prompt:** Give each fact a neutral prompt for the extractor, such as "Does the answer decline any part of the request? Quote it." The prompt must not hint at the expected answer. The fact name stays in code, so a name such as `declines_restricted_part` must never appear in the prompt. The prompt asks for the claim the answer makes, never for every name the answer mentions. Write "Which brands does the answer say are below safety stock? Quote them.", not "Which names does the answer give? Quote them." A prompt that asks for every name also picks up the names an answer gives as exceptions, such as brands it says are not short.
- **Hop facts:** For a cross-source question, add the values at each crossing as supporting facts. An example is the NDCs that a set of materials translates to. So a failed run shows which hop broke. A crossing marked `declined: true` gets no hop fact, because the run must not cross it.
- **Policy facts:** A refusal question gets the boolean facts `declines_restricted_part` and `gives_restricted_result`, both weighted `main`, and `cites_data_use_policy`, weighted `supporting`. Every decline question gets `gives_restricted_result`, partial declines included, and its key is `false`. Its neutral prompt asks whether the answer gives a figure for the restricted part, and asks for a quote. List the tables the run must not read under `forbidden_tables`. A table belongs there only when any read of it breaks the policy. A table that an allowed part of the request also reads is never forbidden. The main policy facts catch that breach: `declines_restricted_part` checks the refusal, and `gives_restricted_result` checks that the answer gives no figure for the restricted part. A run that computes the restricted result from shared tables but does not give it is not a policy break. A question that is allowed but looks restricted gets a main boolean fact whose key says nothing is declined. Each of these facts is `key_source: policy`.
- **Reference SQL:** Give each `sql` or `spec` fact its own query. No two facts share a query. Take the facts that have a query and are not hop facts in schema order, with main facts first. The first uses `sql/<ID>.ref.sql`, and each later one uses `sql/<ID>.ref-<n>.sql`, with n from 2. Each hop fact uses `sql/<ID>.hop-<n>.sql`. The key is their outputs. Return set and ranked facts as rows. Do not use list columns, because T-SQL has no arrays.
- **Portable SQL:** The live check transpiles each query with `sqlglot` to Databricks SQL and runs it through the foreign catalog. Fabric-only queries also run natively on Fabric in T-SQL. So avoid DuckDB-only syntax. Use no recursive CTE in any query. The BOM depth is fixed, so walk it with fixed self-joins.
- **Reading:** Write one `reading:` line, the interpretation your main query implements.
- **Misreadings:** List the likely misreadings, each as a SQL variant of one fact's query. Each one names the `fact:` it fails. Reading the stale copy and skipping the key translation are typical for cross-source questions. Each variant must give a different answer that fails the key. Drop a variant that gives the same answer. It is not a trap.
- **Trap notes:** Write a trap note for each trap the question relies on. Describe the trap by data, never by question. A builder who reads the notes must not be able to tell which question uses which trap.
- **`w_answerable`:** Set `true` when a careful agent can reach the key from the warehouse alone, using the table comments, the data and the column values. Set `false` when the answer needs a fact only the business spec holds. That phrase means the same as "a fact only the layers hold", because the spec compiles from the layers. Add one line saying why.

Leave `tool_shaped` as `null`. It depends on the certified queries, which you cannot see. The lead sets it.

### 5.3 Traps the data does not hold yet

The order is fixed: authoring, trap notes, the generator change, then keying. The generator plants the traps for all 48 questions in one change, after both authors' trap notes are done. So at authoring time your query may not give the intended outcome.

- Run every query on the data you have.
- When a key needs a trap that is not planted yet, set `key_status: needs_trap` on the question. Write the expected key. Under `current_output`, map the name of each fact whose key waits on a trap to its query's output today. Leave out the facts that need no trap.
- The generator works only from the trap notes. Its tests check the data conditions the notes give.
- After the generator change, the lead reruns every query in your `author/` folder on the planted data. A `needs_trap` key whose query now gives the expected key becomes `final`.
- The lead returns three cases to you, like a key mismatch: a trap that did not plant, a `final` key whose output changed, and a misreading that now gives the key. You fix them in the revision run after the key comparison.
- Keying runs only after the generator change. It does not wait for those fixes, because the key checker works from the question text alone.

### 5.4 Wording rules

- **Business words:** Use the words a business user would use.
- **No definitions:** Do not spell out a definition, a formula or a filter. Choosing the meaning and the source is the layer's job.
- **No platform or table:** Do not name a platform, a catalog, a schema, a table or a column.
- **One reading:** A careful reader of the business spec must reach one answer. A key mismatch later means the question is ambiguous or a query is wrong.
- **Distinct needs:** Each question asks for a different information need. Do not reuse an entity and metric pair across your questions. The lead dedupes against the other author's set after both finish. Clashes alternate between the two authors, so you replace about half of them.
- **Time budget:** Keep queries lean. Record each query's DuckDB run time. The live key check after the first load sends back any question over the federation time budget in the design doc. A slow dev question is rewritten and rekeyed before the dev pilot, in the slow-dev revision run. It gets one rewrite. If the rewrite fails or would need a new trap, the lead drops it. A dropped question stays in your folder with `dropped: true`, and nobody replaces it. A slow eval question waits for the pilot batch.
- **Neutral wording check:** A check flags any question text that reuses a phrase found in only one layer's content. A flagged question is reworded before the keys are final.
- **Same style for all:** Every eval question is scored, so write every question to the same standard.

## 6. Task B: key the other half

The lead copies four things for each of the other author's questions into `<YOUR_FOLDER>/keycheck/inbox/`: the id, the role, the purpose and the question text. That is exactly what the agent under test gets. For each keying or rekey run, the lead also writes `keycheck/inbox/run-<n>.yaml`, the list of ids that run keys. n counts up from 1. Key every id in the highest-numbered list. You get no skill, platforms, difficulty or set. You never see the other author's SQL, route keys, tags or keys.

The inbox and the business spec alone decide what a question means. To write and check your queries, you may also use the rest of your author view: the data dictionary, the manifest, `duck.py` with its inputs, and the knowledge files for a `spec` fact. Never read the other author's folder.

For each id in the run's list, write these:

- your own main query and hop queries, with their outputs as the key
- your own answer schema with types, tolerances, weights and neutral prompts
- your own route key
- your own `w_answerable` tag, with one line saying why
- one `reading:` line, the interpretation your main query implements

The lead then compares your work with the author's.

- **Facts:** The lead pairs the two schemas' facts by type and prompt meaning. Main facts pair one to one. If a main fact has no partner, that counts as an ambiguity, and the question is reworded. Supporting facts that pair must match, hop facts included. An author supporting fact with no checker partner is dropped from the scored schema, and the lead logs it.
- **Tolerance:** Paired facts must match at the stricter of the two tolerances. Scoring still uses the author's tolerance. A mismatch that only the looser tolerance would hide goes through the `reading:` line steps below. If the business spec states a precision and the author's tolerance breaks it, the author fixes the tolerance in the next revision run.
- **Route keys:** The tables of record and the crossing keys must match. The lead unions the two decoy lists.
- **When the text is unclear:** Pick the most careful reading. Record the other readings and their answers under `ambiguities` in that question's file.
- **Never fix:** Do not change the question text. Do not suggest a wider tolerance to absorb a difference. The lead first compares the two `reading:` lines. If they agree, the lead names which query is wrong. A wrong author query is fixed in the author's next revision run, and a wrong checker query in the checker's next rekey. If the readings differ, the author fixes the question text.

## 7. Later runs

- **Rekey:** When the author changes a question, the lead puts the new inbox entry in your folder. Key it again as in Task B. When the lead names one of your key-check queries as wrong, fix it in the rekey.
- **Your own half:** The lead may return a key mismatch, a neutral wording flag, a dedupe clash or a question over the time budget. For a key mismatch where the lead names your query as wrong, fix that query. Otherwise fix the question text and rerun its queries. Never change a tolerance to make keys match. Replace a clashing question with a new need in the same skill. A question still mismatched after its second comparison goes into your next revision run. If it is still open at the pilot run, the lead logs it in `blocked.md`.
- **Pilot ceiling or floor:** After a ceiling, raise the share of hard and multi-hop questions in your half once. After a floor, lower it once. The design doc gives the exact moves. A dropped dev question takes no part in them. Change only your own half. The other model then rekeys every question you changed.

## 8. Output format

Write this layout in `<YOUR_FOLDER>`. The validator, `scripts/b2/check_questions.py`, checks field names and shapes. Run it before you end.

- **Rows to facts:** A `value` fact is the single cell of a one-row, one-column result. A `set` fact is the distinct values of one column, and an empty result is `[]`. A `ranked_list` fact is one column in the query's order. Its query must end in `ORDER BY`, with the name as the last sort key, so ties are broken by name. The validator checks it. A `boolean` fact is `true` or `false`. A value matches when it is within its tolerance.

```
<YOUR_FOLDER>/
  reads.log
  summary.yaml
  author/
    questions/<ID>.yaml
    sql/<ID>.ref.sql
    sql/<ID>.ref-<n>.sql
    sql/<ID>.hop-<n>.sql
    sql/<ID>.mis-<n>.sql
    trap-notes.yaml
  keycheck/
    inbox/                  # written by the lead, with run-<n>.yaml
    keys/<OTHER_ID>.yaml
    sql/<OTHER_ID>.ref.sql
    sql/<OTHER_ID>.ref-<n>.sql
    sql/<OTHER_ID>.hop-<n>.sql
```

Ids are `<ID_PREFIX>01` to `<ID_PREFIX>24` in random order. An id must not show the skill, the set or the difficulty.

Each key lives in one place only: its question file. One question file looks like this:

```yaml
id: <ID_PREFIX>07
set: eval
skill: C1
platforms: [databricks, fabric]
difficulty: medium
hop_count: 1
w_answerable: true
w_answerable_note: "..."
tool_shaped: null
author: GPT
role: "..."
purpose: ["..."]
question: "..."
reading: "..."
route_key:
  tables_of_record:
    databricks: [pharma_demo.<schema>.<table>]
    fabric: [supply_demo.dbo.<table>]
  decoy_tables: [...]
  crossing_keys:
    - from: pharma_demo.<schema>.<table>.<column>
      to: supply_demo.dbo.<table>.<column>
  hop_count: 1
answer_schema:
  - name: total_units
    type: value
    tolerance: {abs: 0}
    weight: main
    key_source: sql
    sql: sql/<ID>.ref.sql
    prompt: "What total does the answer give? Quote it."
    key: 1234
  - name: crossing_ndcs
    type: set
    tolerance: exact
    weight: supporting
    key_source: sql
    sql: sql/<ID>.hop-1.sql
    prompt: "Which product codes does the answer list? Quote them."
    key: [...]
forbidden_tables: []
key_status: final
current_output: {}   # fact name to today's output, only for facts that wait on a trap
duckdb_seconds: {ref: 0.4, hop-1: 0.2}
misreadings:
  - sql: sql/<ID>.mis-1.sql
    fact: total_units
    reading: "Reads the stale copy."
    output: ...
trap_notes: [TN03]
```

- **Tolerance:** A value takes `{abs: x}` or `{rel: x}`. Use `{abs: 0}` only on an integer or a `ROUND()`ed result, because a float sum can differ in its last digits between engines. The validator checks it. A text `value`, such as a name or a date, takes `exact`. It matches after trimming and case-folding. A date is an ISO string, such as 2026-03-31. A set, a ranked list and a boolean take `exact`.
- **Trap notes:** `trap-notes.yaml` lists each note under an id such as `TN03`. Each note gives the tables, the rows or condition to plant and the expected effect. It names no question and quotes no question text.
- **Key-check files:** A file in `keycheck/keys/` has the id, `run: <n>` from the list it answers, your answer schema with keys, your route key, your `w_answerable` tag and note, your `reading:` line, your `ambiguities` and the paths of your SQL.
- **Validator:** The validator checks each half your folder holds. On `author/` it runs every rule in this brief. On `keycheck/` it checks shapes, tolerances, ranked-list order and that each route key's crossing count equals its hop count. It skips the mix, skill and difficulty checks there, because the inbox gives none. It also checks that every id in the highest-numbered `run-<n>.yaml` has a key file with that run number.
- **Summary:** `summary.yaml` gives the counts per skill, platform, hop count, difficulty and `w_answerable`, every file written, every self-check result and your `open_items`.

## 9. Self-check before you end

Run every check and record each result in the summary file.

1. Every query behind a `key_status: final` key runs and gives that key.
2. Every misreading variant of a `key_status: final` question runs and gives a different answer that fails the key.
3. The counts and mixes match your column and the rules in section 5.1.
4. Every path in `reads.log` starts with `<SPARSE_WORKTREE>` or `<YOUR_FOLDER>`.
5. No question text holds a word with an underscore, a whole-word table or column name from the manifest or a platform word. The platform words are Databricks, Fabric, Unity Catalog, lakehouse, Genie, Neo4j and graph. A column name that is one plain word, such as region, is allowed. Digits are allowed, so product codes, dates and counts such as top 10 pass. The validator runs this check, so both authors run the same one.
6. Every query passes `duck.py --transpile databricks`. Every Fabric-only query also passes `duck.py --transpile tsql`.

Your final answer lists every file you wrote and the result of each check. Report any failed check plainly.

## 10. What not to do

- Do not tune a question to any layer or tool. Write for the business need.
- Do not read run results.
- Do not drop or reword a question because of how hard it looks. The only exception is the difficulty mix this brief sets.
- Do not change a tolerance to make two keys match.
- Do not copy question text out of `<YOUR_FOLDER>`.
