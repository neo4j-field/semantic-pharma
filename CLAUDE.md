# Agent rules for semantic-pharma

These rules come from the lessons at the top of `docs/plans/langgraph.md`. They apply to every session that changes code in this repository.

## Library first

- Before writing a parser, client, retry loop, tokenizer, or config reader, search the vendor SDKs and PyPI for a maintained library. Record what you found in the change description.
- Use the Databricks SDK for Databricks auth. Read `~/.databrickscfg` profiles only through `pharma_settings/databricks_profiles.py`. Do not add another reader.
- Do not parse `az` or `fab` text output. Use an SDK or REST API, or request JSON output and validate it.
- A new dependency needs user approval before it is added.

## Typed boundaries

- Values that pass between modules have declared types. Use frozen dataclasses for internal values. Use Pydantic models where outside data enters the code, such as keys, records, tool envelopes, and CLI or API output.
- Do not pass `dict[str, Any]` between modules in new code.
- A failed read raises an error. Never return an empty value that looks like "not found".
- Load the `python-focus` skill before writing or changing Python.

## Tests first

- Write the acceptance rules and a failing test before the code. Use a recorded fixture for anything that calls a live service.
- Run the offline checks before any live check: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, and `uv run mypy`.
- While you build, run only the tests you changed, by node id: `uv run pytest tests/x.py::test_name`. Never run a whole slow file to check one test. `tests/scripts/test_run_scripts.py` has 675 cases at 2 to 5 seconds each, about 10 minutes. The whole suite runs once, in CI or as the last offline check before a live step.
- A test checks behavior, not only that IDs or keys exist. Committed generated files must match a fresh build.
- Do not add a regex to handle one more answer wording. If prose needs parsing, raise it with the user as a design question.

## Small changes

- Each file has one owner at a time. Do not edit files another session owns.
- Keep each change small enough for one review round, about 400 changed lines.
- Measure before optimizing. Profile with `cProfile` or `pyinstrument`, and add a time budget test for any path that was slow.

## No stalls

A command that waits for input never exits, so no notice ever comes and the agent waits forever. Every session and every subagent follows these rules:

- End every script or long command with `< /dev/null`. A stray `cat` or prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run python mutants.py < /dev/null`. It is at /opt/homebrew/bin/timeout. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`, so an unset variable raises an error instead of reading input.
- Never prompt. Use `GIT_EDITOR=true`, `git --no-pager`, `PAGER=cat` and `-y` flags.
- Mutant, replay and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- A parent agent watches its subagents' logs the same way.
- Poll GitHub at most once every 60 seconds. This covers `gh run`, `gh api`, `gh pr checks` and any loop that waits on CI. Every session on this laptop shares one gh account, and that account gets 5,000 core API calls an hour. On 2026-11-29 at 07:16Z another project used them all, so any CI wait would have failed until the reset at 07:35Z. A 30-second poll uses the quota twice as fast as a 60-second one.
- Copy these rules into every subagent brief.

## Questions and standing approvals

- Send questions to sem1, not the user. sem1 answers design, scope, ownership and review questions, and takes the rest to the user.
- Fixes that fab1, fab2 or sem1 decide in review are approved. Implement them without asking.
- The user approves these in advance, for every session:
  - Running the Docker tests, when `docker ps` shows no running container first. Run them one session at a time.
  - Adding a dependency named in the library plan in `docs/plans/langgraph.md`: `pydantic`, `sqlglot`, `hypothesis`, `azure-identity`, `azure-mgmt-databricks`, `msgraph-sdk` and `azure-storage-file-datalake`.
  - Committing fixes directly on `main` in the main checkout. With one session, no branch or worktree is needed. Every push still needs the user.
- Everything else that needs approval still goes to the user: other dependencies, live or paid calls, and load, deploy, grant or teardown actions.
