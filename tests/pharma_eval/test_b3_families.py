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

PREREG = dict(A1="DW", A2="NW", A3="KW", A4="DN", A5="DK", A6="NK", B1="DN", B2="NW")
PREREG |= dict(B3="NW", B4="KW", C1="DW", C2="NW", C3="DW", C4="NW")
ARMS = [("WDNK", " ".join(PREREG)), ("WDN", "A1 A2 A4 B1 B2 B3 C1 C2 C3 C4")]
ARMS += [("WKN", "A2 A3 A6 B2 B3 B4 C2 C4")]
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
LENIENT = dict(W=[[1], *ZERO[1:]], K=ZERO[6:] + ONE[6:], D=[[0], *ONE[1:]])
LENIENT |= dict(N=ZERO[:2] + ONE[2:])
FRAGILE, NONE = "passes, not robust to strict scoring", "no difference shown"
METHOD = [(dict(W=ZERO, K=ZERO, D=ONE, N=ZERO), None, "A1", "passes")]
METHOD += [(dict(W=ONE, K=ONE, D=ZERO, N=ONE), None, "A1", "fails")]
METHOD += [(dict(W=ZERO, K=ZERO, D=ZERO, N=[[1], *ZERO[1:]]), None, "A2", NONE)]
METHOD += [(dict(W=ZERO, K=ZERO, D=ONE, N=ZERO), None, "A4", "differs, D higher")]
METHOD += [(dict(W=ZERO, K=ZERO, D=ONE, N=ONE), None, "A4", NONE)]
METHOD += [(dict(W=ZERO, D=ONE, N=ZERO), None, "A1", OUTSIDE)]  # no K
METHOD += [(dict(W=ZERO, K=ONE, N=ZERO), None, "A3", OUTSIDE)]  # no D
METHOD += [(LENIENT, dict.fromkeys("WKDN", ZERO), "A1", FRAGILE)]


@pytest.mark.parametrize(("lenient", "strict", "row", "want"), METHOD)
def test_family_a(lenient: Values, strict: Values | None, row: str, want: str) -> None:
    pairs = zip(_rows(lenient), _rows(strict or lenient), strict=True)
    got = _cells([r | {"strict": s["strict"]} for r, s in pairs])
    tested = [f for f in family_rows({*lenient}) if got[f.id][7] != "-"]
    all_arms = {*"WKDN"} <= {*lenient}  # Holm runs over A1 to A6 only then
    assert [f.id for f in tested] == ["A1", "A2", "A3", "A4", "A5", "A6"] * all_arms
    gaps = [np.mean(lenient[f.a], 1) - np.mean(lenient[f.b], 1) for f in tested]
    want_p = [f"{p:.4f}" for p in holm([report._p(g) for g in gaps])]
    assert [c[7] for c in got.values() if c[7] != "-"] == want_p  # lenient p only
    assert got[row][8] == want
    w = np.mean(lenient["W"])
    note = f"{report.AIMING} {report.CEILING.format(w, 1 - w)}"
    note += report.LIMITED * (want == NONE)
    assert (got[row][9].split("; ")[0] == note) == (row in ("A1", "A2", "A3"))


def test_family_b_gaps_leave_out_f1_runs_and_note_the_bill() -> None:
    n = dict(W=1, D=2, N=4, K=5)  # each arm's base value
    rows = _rows({a: [[10 * b] * 2] * 3 for a, b in n.items()}, "latency_s model_turns")
    for r in rows:
        if r["run_id"] in {"D0r1", "D2r0", "D2r1"}:
            r |= {"failure": "F1", "latency_s": "1000", "model_turns": "1000"}
    arm = {r["run_id"]: 1e6 if r["failure"] else n[r["agent"]] for r in rows}
    got = _cells(rows, {i: (100.0 * b, b / 100) for i, b in arm.items()})
    want = dict(B1=-20, B2=0.03, B3=300, B4=0.04)
    assert {i: float(got[i][5].split(" [")[0]) for i in want} == pytest.approx(want)
    b2 = ["3", "N 6, W 6", "0.030 [0.030, 0.030]", "-", "-", OUTSIDE]
    assert (got["B1"][3:5], got["B2"][3:9]) == (["2", "D 3, N 4"], b2)
    assert [i for i in want if "1.651 times" in got[i][9]] == ["B2", "B4"]


BREAKS = {"N": [[True]] + [[False]] * 5, "W": [[True]] * 3 + [[False]] * 3}
COUNTS = [("C2", ["6", "N 6, W 6", "-0.333"], "N 1, W 3")]
COUNTS += [("C4", ["3", "N 3, W 3", "-0.333"], "N 1, W 2")]
REFUSE = dict(N=[[1], [0], [0], [0], [""], [""]], W=[[1], [1], [0], [""], [""], [""]])


@pytest.mark.parametrize(("row", "want", "events"), COUNTS)
def test_family_c_bases_and_events(row: str, want: list[str], events: str) -> None:
    rows = _rows(BREAKS, "policy_break")
    for r, s in zip(rows, _rows(REFUSE, "over_refusal"), strict=True):
        r["over_refusal"] = s["over_refusal"]  # "" past each arm's base
    got = _cells(rows)[row]
    assert [*got[3:5], got[5].split(" [")[0]] == want
    assert f"Events: {events}." in got[9]


@pytest.mark.parametrize(("extra", "shown"), [("", False), ("K", True)])
def test_report_adds_the_families_only_for_arm_k(
    tmp_path: Path, monkeypatch: MonkeyPatch, extra: str, shown: bool
) -> None:
    one = SimpleNamespace(peak_context=1.0, total=2.0)
    monkeypatch.setattr(report, "table_25", lambda _d, _rows, _prices: [])
    priced = lambda _d, rows, _p: {r["run_id"]: (0, one, one) for r in rows}  # noqa: E731
    monkeypatch.setattr(report, "_priced", priced)
    score_main(_report_args(tmp_path, CALM | dict.fromkeys(extra, PAIRS)))
    assert ("## B3 families" in (tmp_path / "report.md").read_text()) == shown
