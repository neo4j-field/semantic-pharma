from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from pharma_eval.records import CONTEXT_TOO_LONG, Arm, Role, RunRecord

_GOLDEN_KEY = Path(__file__).resolve().parents[2] / "eval/golden/golden_answers.json"
_MANIFEST_HASH = json.loads(_GOLDEN_KEY.read_text())["manifest_hash"]


def _record(
    run_id: str, *, arm: Arm = Arm.WAREHOUSE, qid: str = "Q1", infra: str | None = None
) -> RunRecord:
    return RunRecord(
        run_id=run_id,
        batch="B1",
        arm=arm,
        question_id=qid,
        category="commercial",
        role=Role.FIELD_SALES,
        replicate=1,
        holdout=False,
        model="claude-opus-5-5",
        manifest_hash=_MANIFEST_HASH,
        layer_snapshot="none",
        started_at="2026-11-01T12:00:00+00:00",
        latency_s=10.0,
        model_turns=3,
        tool_calls=2,
        sql_queries=1,
        sql_errors=0,
        genie_calls=0,
        genie_sql_statements=0,
        cost_usd=0.1,
        compute_usd=None,
        final_answer="answer",
        transcript_path=f"transcripts/{run_id}.json",
        raw_path=f"raw/{run_id}.jsonl",
        infra_error=infra,
    )


def _too_long(run_id: str, *, arm: Arm = Arm.WAREHOUSE, qid: str = "Q1") -> RunRecord:
    return replace(_record(run_id, arm=arm, qid=qid), stop_reason=CONTEXT_TOO_LONG)


def _section(text: str, heading: str) -> str:
    """The body of one ``## heading`` section of a report."""
    body = text.split(f"## {heading}\n", 1)[1]
    return body.split("\n## ", 1)[0]


def _write_key(path: Path, answers: Mapping[str, object]) -> Path:
    """An answer key with the golden key's manifest_hash and these entries."""
    entries = {qid: {"answer": answer} for qid, answer in answers.items()}
    path.write_text(json.dumps({"manifest_hash": _MANIFEST_HASH, "answers": entries}))
    return path
