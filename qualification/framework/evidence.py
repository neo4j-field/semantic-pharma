"""Write the framework qualification record as an index and readable JSON files."""

import json
from itertools import groupby
from pathlib import Path
from typing import Any

MAX_LINES = 500
DETAIL_FIELDS = ("events", "exported_transcript", "graph_transcript")


def _json_text(data: Any) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def write_evidence(index_path: Path, evidence: dict[str, Any]) -> None:
    """Write the original evidence fields across case files and a relative index."""
    directory = (
        index_path.with_suffix("")
        if index_path.suffix
        else index_path.with_name(f"{index_path.name}.cases")
    )
    case_index = {}
    files = {}

    def add(name: str, data: Any) -> str:
        path = directory / name
        files[path] = _json_text(data)
        return path.relative_to(index_path.parent).as_posix()

    for name, result in evidence["cases"].items():
        if _json_text(result).count("\n") <= MAX_LINES:
            case_index[name] = add(f"{name}.json", result)
            continue

        summary = {
            field: value
            for field, value in result.items()
            if field not in DETAIL_FIELDS
        }
        case_index[name] = {
            "summary": add(f"{name}.json", summary),
            "events": [
                add(f"{name}.events-turn-{step}.json", list(events))
                for step, events in groupby(
                    result["events"], key=lambda event: event["step"]
                )
            ],
            "exported_transcript": add(
                f"{name}.exported-transcript.json", result["exported_transcript"]
            ),
            "graph_transcript": add(
                f"{name}.graph-transcript.json", result["graph_transcript"]
            ),
        }

    files[index_path] = _json_text({**evidence, "cases": case_index})
    for path, content in files.items():
        if content.count("\n") > MAX_LINES:
            raise ValueError(f"{path} exceeds {MAX_LINES} lines")
    directory.mkdir(parents=True, exist_ok=True)
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
