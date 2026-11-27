# Future harness: a generic autonomous build harness

**Status:** Proposal only. Nothing here is approved or built. The work starts after B2 ends, and only from the B2 evidence that section 6 asks for.

## 1. Purpose

Setting up B2 to run on its own took about a day. Most of that work is not specific to the benchmark. This doc proposes turning the reusable parts into a Claude Code plugin. Given a project spec, the plugin would run a project's build autonomously, with the same safety and audit rules B2 uses.

## 2. What B2 built

The B2 kit in the `b2` worktree has these parts. The line counts are from tip `555fc61`.

| Part | Files | Lines |
|---|---|---|
| Guard hook | `.claude/hooks/guard_rules.py`, `guard_bash.py` | 1,157 and 37 |
| Other hooks | `make_worktree.py`, `notify.py` | 100 and 46 |
| Lead persona | `.claude/personas/lead.md` | 99 |
| Agents | `builder.md`, `reviewer.md`, `question-author.md`, `key-checker.md` | 66, 57, 276 and 276 |
| Session rules | `CLAUDE.md` | 130 |
| Approval record | `docs/b2/approval.md`, with 29 hash pins | 167 |
| Launch and watch | `scripts/b2/launch.py`, `watcher.py` | 455 and 302 |
| Gates | `scripts/b2/fast_checks.py`, `ci_wait.py`, `wait_b1.py` | 489, 212 and 87 |
| Second model | `scripts/b2/codex-run.sh`, `codex-readcheck.sh` | 176 and 101 |
| Author tools | `scripts/b2/worktree.py`, `duck.py` | 109 and 123 |

The settings run in `dontAsk` mode with exact allow rules. The pinned files cannot change without a new approval.

## 3. Lessons from the B2 setup

The day went into three kinds of work.

1. **Benchmark integrity.** This covers the blind authors, the sealed keys, the cross-model keying, the holdout secrecy, the quote rule and the tolerance rules. Any way of running B2 needs these. Several review findings were real design bugs that would otherwise have shown up as bad results. So this work was not wasted.
2. **The cost of running alone.** This covers the guard hook, the exact command shapes in the allow list, the hash pins and each re-pin round, the launch and watch scripts, the stage marker, `blocked.md`, the no-stall rules, and the brief copied word for word into two agent files. This is the part a framework should make cheap.
3. **Scripts that should exist anyway.** The validator, the DuckDB script, the Codex budget and the runner must give the same result every time and leave a record. Scripts are right for these in any mode.

Four lessons follow from this.

- **Every decision must be made up front.** An unattended run cannot ask. So each gap in the spec costs a review round, a fix and often a re-pin. In a supervised session the same gap costs a minute. Most of the day went into closing such gaps.
- **Copies drift.** The same rule lived in the brief, two agent files, the lead persona, `CLAUDE.md` and the design draft. Keeping them in step caused many of the re-pin rounds.
- **Command parsing is a weak wall.** The guard reads shell commands with regex and `shlex`. It catches mistakes well, but a creative agent can find a shape it misses. The kit already admits that Codex's sandbox does not block reads, so it relies on a read check after the fact.
- **The spec is the hard part.** The plan became runnable only after several adversarial review rounds by a second model and a reviewer session. The harness alone would just run a vague spec faster.

## 4. Proposal: a Claude Code plugin

### 4.1 Shape

Ship the harness as one Claude Code plugin. A plugin can bundle hooks, agent definitions, skills and slash commands. One config file in each project tells the plugin about that project.

A likely layout:

```text
autonomous-harness/
  .claude-plugin/plugin.json
  agents/          lead, builder, reviewer, second-opinion templates
  skills/          spec-review, checkpoint-report, blocked-entry, no-stalls
  commands/        /harness-setup, /harness-start, /harness-next, /harness-status
  hooks/           guard, notify, worktree setup
  scripts/         launch, watch, fast checks, CI wait, second-model runner
  templates/       approval record, stage report, blocked.md, CLAUDE.md section
```

### 4.2 Project config

Each project gives one file, such as `.claude/harness.yaml`. Everything project-specific lives there, not in code.

```yaml
roles:
  lead:     {writes: [worktree], reads: [worktree]}
  builder:  {writes: [worktree/src, worktree/tests], reads: [worktree]}
  reviewer: {writes: [], reads: [worktree]}
sealed:
  - {name: authors, owners: [question-author]}
never_read: [".env*", "~/.databrickscfg", "runs-local/"]
pins: [CLAUDE.md, .claude/agents/*.md, scripts/harness/*]
checks: {fast: "uv run python scripts/harness/fast_checks.py", ci: github}
caps: {usd_total: 236, wall_cost_per_hour: 3.36}
stages: {checkpoint_hours: 5}
second_model: {tool: codex, budget: {author: 1, revise: 4, key: 2}}
stop_rules: [new dependency, live or paid call, push to main]
```

### 4.3 Parts and their B2 source

| Part | What it does | B2 source |
|---|---|---|
| Roles | The lead plans and merges. Builders write code. Reviewers only read. A second model gives an independent view. | `lead.md`, `builder.md`, `reviewer.md`, `codex-run.sh` |
| Guard | Confines each role to its folders, blocks the never-list and secret paths, and blocks git writes for roles that must not make them. | `guard_rules.py` |
| Pins and approval | Hashes the rule files. Launch refuses to start until the record says approved and every hash matches. | `approval.md`, `launch.py setup` |
| Launch and watch | Starts the lead, writes stage reports, resumes after a crash, and stays quiet while a stop marker exists. | `launch.py`, `watcher.py` |
| Stages | The lead writes a checkpoint report about every 5 hours and goes on. A stop rule stops only its track. The run stops when every track is blocked. | lead persona Stages rules |
| `blocked.md` | Holds one entry per question for the operator, with the choices and a recommendation. | plan and lead persona |
| Fast checks | One script runs tests, lint, format and type checks, and writes `CLEAN` or `NOT CLEAN`. CI runs the same script. | `fast_checks.py`, `ci_wait.py` |
| Caps | Tracks run spend plus wall cost and stops at the cap. | B1 spend watcher, B2 caps |
| No stalls | Each command ends with `< /dev/null`, long runs get a timeout, and logs are checked for 10 minutes with no new line. | `CLAUDE.md` No stalls section |

## 5. Changes from the B2 design

### 5.1 Real isolation first

The guard hook stays, but as a guard against mistakes, not as the security wall. Isolation comes from the operating system.

- Run each role in the Claude Code sandbox, or in its own container, with only its folders mounted.
- Mount the sealed folders read-only for their owners, and do not mount them at all for anyone else.
- Run the second model in its own container with no access to the sealed folders. Then "Codex cannot read the keys" holds by construction, and the after-the-fact read check becomes a backup.
- Keep secrets out of every container except the one tool call that needs them.

With this in place, the allow list can match broad command families, not exact shapes. That cuts much of the B2 re-pin work.

### 5.2 The process is the product

The framework ships the process that made B2 runnable, not just the scripts.

1. **Spec:** The operator writes the project spec and the plan.
2. **Adversarial review:** A second model and a fresh reviewer session each review the plan. Each finding gets a choice from the operator in one dialog.
3. **Readiness check:** A checklist skill confirms that every decision the run may hit has an answer. Examples are fallbacks, tolerances, empty values and what a validator counts.
4. **Pin and approve:** The operator approves once. Launch checks the pins.
5. **Run:** The lead works through the stages and writes checkpoint reports.
6. **Blocked:** Questions go to `blocked.md`. The operator answers, then runs `next`.
7. **Retro:** After the run, a report lists every blocked entry, guard denial, stall and pin change, to feed the next spec.

### 5.3 One source for each rule

Each shared rule lives in one source file. A build step writes the copies into the agent files, the persona and the `CLAUDE.md` section, and a check fails if a copy differs. Pins then cover the source and the build output together. One edit then means one re-pin, not a hunt through six files.

### 5.4 Use native Claude Code features

Before porting `launch.py` and `watcher.py`, check what Claude Code now does natively. Candidates are background agents, `/loop` with self-paced wake-ups, workflows with resume, hooks and managed settings. Keep a custom script only where a native feature does not fit, such as a crash resume across machine restarts.

### 5.5 Checkpoints at natural gates

Offer two modes. **Unattended** mode works like B2. **Gated** mode stops for a human check at a few natural gates, such as after the spec review, after the first build stage and before any paid run. Gated mode needs far less up-front precision, so it suits a first run of a new project.

## 6. What stays project-specific

These parts become project adapters or stay in the project.

- The blind question authors, the key checkers and the author views.
- DuckDB, the benchmark arms, Aura, Databricks and Genie.
- The scoring rules, the validator and the runner.
- The paths and tool names now hard-coded in `guard_rules.py`.

## 7. Plan

### Phase 0: Evidence from B2

Do this after B2 ends. Collect:

- every `blocked.md` entry, with how long it waited;
- every guard denial, with whether it caught a real problem or a false alarm;
- every stall and every resume;
- every pin change during the run;
- the operator's hours, split by setup, watching and answering.

Then sort each kit part into "used and needed", "used but replaceable by a native feature", and "never used".

### Phase 1: Extract

1. Move the parts that earned their place into the plugin, driven by the config in section 4.2.
2. Make the guard rules data-driven from the config. Keep the B2 guard tests as the first test suite, run against a B2 config.
3. Add the single-source build for shared rules.
4. Add the container or sandbox profiles from section 5.1.
5. Write the spec-review, readiness-check and retro skills.

### Phase 2: Prove it on a second project

Pick a small project with a clear spec. Run it in gated mode first, then unattended. Measure the setup time against the B2 day. The plugin is worth keeping only if a second project sets up in a few hours.

## 8. Open questions

1. Should the plugin live in this repo first, or in its own repo from the start?
2. Should containers be required, or optional with the hook-only mode kept as a fallback?
3. Which second model is the default, and how is its spend capped and billed?
4. Who owns the readiness checklist: the plugin, or each project?
5. Should gated mode be the default for every new project?

## 9. Risks

- **Too general too soon.** A harness built before the B2 evidence will carry parts nobody needs. Phase 0 guards against this.
- **Weak isolation.** Without containers, the guard is only as strong as its command parser. A framework used on other projects should not rely on that.
- **Spec quality.** No harness fixes a vague spec. The review and readiness steps must stay part of the product.
- **Feature drift.** Claude Code's own features change often. Each release may make a custom script redundant, so the plugin needs a review against new features at each release.
