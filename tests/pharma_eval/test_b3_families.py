from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from pytest import MonkeyPatch

from pharma_eval.records import SCORES_COLUMNS
from pharma_eval.scoring import report
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.report import OUTSIDE, Rows, families, family_rows, holm

from .test_scores_report import CALM, PAIRS, _report_args

PREREG = dict(A1="TD", A2="TN", A3="TW", A4="NW", A5="KW", A6="NK", A7="TK", B1="TD")
PREREG |= dict(B2="TD", B3="TD", B4="TD", B5="TN", B6="NW", B7="NW", B8="KW")
PREREG |= dict(C1="TW", C2="NW", C3="TW", C4="NW")
ARMS = [("WDTNK", " ".join(PREREG)), ("WTN", "A2 A3 A4 B5 B6 B7 C1 C2 C3 C4")]
ARMS += [("WDN", "A4 B6 B7 C2 C4")]
Values = Mapping[str, Sequence[Sequence[object]]]
Metrics = Mapping[str, tuple[float, float]]


@pytest.mark.parametrize(("arms", "ids"), ARMS)
def test_rows_need_both_arms(arms: str, ids: str) -> None:
    got = [(f.id, f.a + f.b) for f in family_rows(set(arms))]
    assert got == [(i, PREREG[i]) for i in ids.split()]


def _rows(values: Values, cols: str = "lenient_strict strict") -> list[dict[str, str]]:
    """Rows where values[arm][q] holds the columns' value for each run of question q."""
    blank = dict.fromkeys(SCORES_COLUMNS, "0") | {"failure": "", "over_refusal": ""}
    return [
        blank
        | {"agent": a, "question": f"Q{q:02d}", "run_id": f"{a}{q}r{n}"}
        | dict.fromkeys(cols.split(), str(v))
        for a, got in values.items()
        for q, runs in enumerate(got)
        for n, v in enumerate(runs)
    ]


def _cells(rows: Rows, m: Metrics | None = None) -> dict[str, list[str]]:
    lines = families(rows, m or dict.fromkeys((r["run_id"] for r in rows), (0, 0)))
    return {c[0]: c for line in lines if (c := line[2:-2].split(" | "))[0] in PREREG}


ONE, ZERO = [[1]] * 12, [[0]] * 12
LENIENT = dict(W=[[1], *ZERO[1:]], K=ZERO[6:] + ONE[6:], T=[[0], *ONE[1:]])
LENIENT |= dict(N=ZERO[:2] + ONE[2:])
FRAGILE = "passes, not robust to strict scoring"
METHOD = [(dict(W=ZERO, K=ZERO, T=ONE, N=ZERO), None, "A3", "passes")]
METHOD += [(dict(W=ONE, K=ONE, T=ZERO, N=ONE), None, "A3", "fails")]
METHOD += [(dict(W=ZERO, K=ZERO, T=ONE, N=ZERO), None, "A2", "differs, T higher")]
METHOD += [(dict(W=ZERO, K=ZERO, T=ONE, N=ONE), None, "A2", "no difference shown")]
METHOD += [(dict(W=ZERO, T=ONE, N=ZERO), None, "A3", OUTSIDE)]  # no K, as for Haiku
METHOD += [(LENIENT, None, "A3", "passes")]
METHOD += [(LENIENT, dict.fromkeys("WKTN", ZERO), "A3", FRAGILE)]


@pytest.mark.parametrize(("lenient", "strict", "row", "want"), METHOD)
def test_family_a(lenient: Values, strict: Values | None, row: str, want: str) -> None:
    """The Holm p matches holm on the lenient p alone, so strict stays outside it."""
    pairs = zip(_rows(lenient), _rows(strict or lenient), strict=True)
    got = _cells([r | {"strict": s["strict"]} for r, s in pairs])
    tested = [PREREG[i] for i, c in got.items() if c[7] != "-"]
    gaps = [np.mean(lenient[a], 1) - np.mean(lenient[b], 1) for a, b in tested]
    want_p = [f"{p:.4f}" for p in holm([report._p(g) for g in gaps])]
    assert [c[7] for c in got.values() if c[7] != "-"] == want_p
    assert got[row][8] == want


def test_family_b_gaps_leave_out_f1_runs_and_note_the_bill() -> None:
    base = dict(W=1, D=2, T=3, N=4, K=5)
    rows = _rows({a: [[10 * b] * 2] * 3 for a, b in base.items()}, "latency_s")
    for r in rows:
        r["model_turns"] = str(base[r["agent"]])
        if r["run_id"] in {"T0r1", "T2r0", "T2r1"}:
            r |= {"failure": "F1", "latency_s": "1000", "model_turns": "1000"}
    arm = {r["run_id"]: 1e6 if r["failure"] else base[r["agent"]] for r in rows}
    got = _cells(rows, {i: (100.0 * b, b / 100) for i, b in arm.items()})
    want = dict(B1=10, B2=1, B3=0.01, B4=100, B5=-10, B6=0.03, B7=300, B8=0.04)
    assert {i: float(got[i][5].split(" [")[0]) for i in want} == pytest.approx(want)
    b6 = ["3", "N 6, W 6", "0.030 [0.030, 0.030]", "-", "-", OUTSIDE]
    assert (got["B1"][3:5], got["B6"][3:9]) == (["2", "T 3, D 4"], b6)
    bill = "the bill is about 1.651 times the recorded cost"
    assert [i for i in want if bill in got[i][9]] == ["B3", "B6", "B8"]


BREAKS = {"N": [[True]] + [[False]] * 5, "W": [[True]] * 3 + [[False]] * 3}
COUNTS = [("C2", ["6", "N 6, W 6", "-0.333"], "N 1, W 3")]
COUNTS += [("C4", ["3", "N 3, W 3", "-0.333"], "N 1, W 2")]


@pytest.mark.parametrize(("row", "want", "events"), COUNTS)
def test_family_c_bases_and_events(row: str, want: list[str], events: str) -> None:
    rows = _rows(BREAKS, "policy_break")
    refuse = {"N": [True] + [False] * 3, "W": [True, True, False]}
    for r in rows:  # over_refusal is unset past each arm's base
        base, q = refuse[r["agent"]], int(r["question"][1:])
        r["over_refusal"] = str(base[q]) if q < len(base) else ""
    got = _cells(rows)[row]
    assert [*got[3:5], got[5].split(" [")[0]] == want
    assert f"Events: {events}." in got[9]


@pytest.mark.parametrize(("extra", "shown"), [("", False), ("T", True)])
def test_report_adds_the_families_only_for_arm_t_or_k(
    tmp_path: Path, monkeypatch: MonkeyPatch, extra: str, shown: bool
) -> None:
    one = SimpleNamespace(peak_context=1.0, total=2.0)
    monkeypatch.setattr(report, "table_25", lambda _d, _rows, _prices: [])
    priced = lambda _d, rows, _p: {r["run_id"]: (0, one, one) for r in rows}  # noqa: E731
    monkeypatch.setattr(report, "_priced", priced)
    score_main(_report_args(tmp_path, CALM | dict.fromkeys(extra, PAIRS)))
    assert ("## B3 families" in (tmp_path / "report.md").read_text()) == shown
