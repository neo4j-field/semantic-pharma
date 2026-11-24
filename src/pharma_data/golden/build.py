"""Build eval/golden/golden_answers.json and check_rule_changes.md from the data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pharma_data.golden.checks import CHECKS, change_log
from pharma_data.golden.db import Session, connect, load_knowledge
from pharma_data.golden.questions import QUESTIONS, Context
from pharma_data.spec import KNOWLEDGE_FILES, LAST_WEEK_END
from pharma_semantic.shared.manifest import load_manifest

ANSWERS_FILE = "golden_answers.json"
CHANGES_FILE = "check_rule_changes.md"


def compute_answers(data: Path) -> dict[str, dict[str, Any]]:
    """Run every question against the parquet in data and return the entries."""
    knowledge = {name: load_knowledge(data, name) for name in KNOWLEDGE_FILES}
    con = connect(data)
    try:
        ctx = Context(Session(con), knowledge)
        entries: dict[str, dict[str, Any]] = {}
        for qid, question in QUESTIONS.items():
            answer = question(ctx)
            entries[qid] = {
                "answer": answer,
                "check": CHECKS[qid],
                "golden_sql": ctx.session.take(),
            }
    finally:
        con.close()
    return entries


def build_golden(data: Path, out: Path) -> dict[str, dict[str, Any]]:
    """Compute the golden answers and write them with the check rule log."""
    manifest = load_manifest(data / "manifest.json")
    entries = compute_answers(data)
    document = {
        "as_of": manifest.as_of,
        "last_week_end": LAST_WEEK_END.isoformat(),
        "manifest_hash": manifest.manifest_hash,
        "answers": entries,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / ANSWERS_FILE).write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    )
    answers = {qid: e["answer"] for qid, e in entries.items()}
    (out / CHANGES_FILE).write_text(change_log(answers, manifest.manifest_hash))
    return entries
