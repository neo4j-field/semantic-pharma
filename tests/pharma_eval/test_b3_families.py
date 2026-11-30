from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from pytest import MonkeyPatch

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import SCORES_COLUMNS
from pharma_eval.scoring import report
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.report import families, family_rows, holm

from .test_scores_report import CALM, PAIRS, _report_args

PREREG = dict(A1="TD", A2="TN", A3="TW", A4="NW", A5="KW", A6="NK", B1="TD", B2="TD")
PREREG |= dict(B3="TD", B4="TD", B5="TN", B6="NW", B7="NW", B8="KW", C1="TW", C2="NW")
PREREG |= dict(C3="TW", C4="NW")
HAIKU = "A2 A3 A4 B5 B6 B7 C1 C2 C3 C4"
ARMS = [("WDTNK", True, " ".join(PREREG)), ("WTN", True, HAIKU), ("WDN", False, HAIKU)]
ARMS += [("WDNK", False, "A2 A3 A4 A5 A6 B5 B6 B7 B8 C1 C2 C3 C4")]
ARMS += [("WDNK", True, ""), ("WDTNK", False, "")]  # the two mismatches raise
Values = Mapping[str, Sequence[Sequence[object]]]


@pytest.mark.parametrize(("arms", "ready", "ids"), ARMS)
def test_family_rows_follow_the_arms_and_readiness(
    arms: str, ready: bool, ids: str
) -> None:
    if not ids:
        with pytest.raises(ConfigError, match="tuned D"):
            family_rows(arms, ready)
        return
    swap, label = ("TT", "") if ready else ("TD", "untuned D, tuned D not ready")
    want = [(i, *p.replace(*swap), label * ("T" in p)) for i, p in PREREG.items()]
    want = [w for w in want if w[0] in ids.split()]
    assert [(f.id, f.a, f.b, f.label) for f in family_rows(arms, ready)] == want


def _rows(values: Values, column: str = "lenient_strict") -> list[dict[str, str]]:
    """Rows where values[arm][q] holds the column's value for each run of question q."""
    blank = dict.fromkeys(SCORES_COLUMNS, "0") | {"failure": "", "over_refusal": ""}
    return [
        blank
        | {"agent": a, "question": f"Q{q}", "run_id": f"{a}{q}r{n}", column: str(v)}
        for a, got in values.items()
        for q, runs in enumerate(got)
        for n, v in enumerate(runs)
    ]


Metrics = Mapping[str, tuple[float, float]]


def _cells(
    rows: list[dict[str, str]], ready: bool = False, m: Metrics | None = None
) -> dict[str, list[str]]:
    lines = families(
        rows, ready, m or dict.fromkeys((r["run_id"] for r in rows), (0, 0))
    )
    return {c[0]: c for line in lines if (c := line[2:-2].split(" | "))[0] in PREREG}


def _p(gap: np.ndarray) -> float:
    boots = report._boots(gap)
    return float(min(1, 2 * min((boots <= 0).mean(), (boots >= 0).mean())))


def _outcomes(rows: list[dict[str, str]], values: Values) -> dict[str, str]:
    """Each family A row's outcome, once its Holm p matches holm on the lenient p."""
    got = {i: c for i, c in _cells(rows).items() if i[0] == "A"}
    pairs = [PREREG[i].replace("T", "D") for i in got]
    gaps = [np.mean(values[a], axis=1) - np.mean(values[b], axis=1) for a, b in pairs]
    assert [c[7] for c in got.values()] == [
        f"{p:.4f}" for p in holm(list(map(_p, gaps)))
    ]
    return {i: c[8] for i, c in got.items()}


N, W = [[0, 0]] + [[1, 1]] * 11, [[1, 0]] + [[0, 0]] * 11
LENIENT = dict(D=[[0, 0]] + [[1, 0]] * 3 + [[1, 1]] * 8, N=N, W=W)
ZERO = dict.fromkeys("DNW", [[0, 0]] * 12)
FRAGILE = "passes, not robust to strict scoring"


@pytest.mark.parametrize(
    ("strict", "one_sided"), [(LENIENT, "passes"), (ZERO, FRAGILE)]
)
def test_family_a_tests_lenient_and_strict_only_as_a_check(
    strict: Values, one_sided: str
) -> None:
    pairs = zip(_rows(LENIENT), _rows(strict, "strict"), strict=True)
    rows = [lenient | {"strict": s["strict"]} for lenient, s in pairs]
    want = {"A2": "no difference shown", "A3": one_sided, "A4": one_sided}
    assert _outcomes(rows, LENIENT) == want


ONES, NONE = [[1]] * 12, [[0]] * 12
METHOD = [(dict(D=ONES, N=ONES, W=NONE), "A4", "passes")]
METHOD += [(dict(D=ONES, N=NONE, W=ONES), "A4", "fails")]
METHOD += [(dict(D=ONES, N=NONE, W=ONES), "A2", "differs, D higher")]
METHOD += [(dict(D=ONES, N=ONES, W=NONE), "A2", "no difference shown")]
A6 = f"{report.H2_ENDS[2]}, 90 percent range [1.000, 1.000]"
METHOD += [(dict(K=NONE, N=ONES, W=NONE), "A6", A6)]


@pytest.mark.parametrize(("values", "row", "want"), METHOD)
def test_family_rows_use_the_b2_test_method(
    values: Values, row: str, want: str
) -> None:
    assert _outcomes(_rows(values), values)[row] == want


def test_family_b_gaps_leave_out_f1_runs_and_note_the_bill() -> None:
    base = dict(W=1, D=2, T=3, N=4, K=5)
    rows = _rows({a: [[10 * b] * 2] * 3 for a, b in base.items()}, "latency_s")
    for r in rows:
        r["model_turns"] = str(base[r["agent"]])
        if r["run_id"] in {"T0r1", "T2r0", "T2r1"}:
            r |= {"failure": "F1", "latency_s": "1000", "model_turns": "1000"}
    arm = {r["run_id"]: 1e6 if r["failure"] else base[r["agent"]] for r in rows}
    got = _cells(rows, True, {i: (100.0 * b, b / 100) for i, b in arm.items()})
    want = dict(B1=10, B2=1, B3=0.01, B4=100, B5=-10, B6=0.03, B7=300, B8=0.04)
    assert {i: got[i][5].split(" [")[0] for i in want} == {
        i: f"{g:.3f}" for i, g in want.items()
    }
    assert (got["B1"][3:5], got["B6"][3:5]) == (["2", "T 3, D 4"], ["3", "N 6, W 6"])
    bill = "the bill is about 1.651 times the recorded cost"
    assert [i for i in want if bill in got[i][9]] == ["B3", "B6", "B8"]


DESCRIPTIVE = "descriptive, fewer than 5 questions"
COUNTS = [(4, "C4", ["4", "N 4, W 4", DESCRIPTIVE], "N 1, W 2")]
COUNTS += [(5, "C4", ["5", "N 5, W 5", "no difference shown"], "N 1, W 2")]
COUNTS += [(4, "C2", ["6", "N 6, W 6", "fails"], "N 1, W 3")]
BREAKS = {"N": [[True]] + [[False]] * 5, "W": [[True]] * 3 + [[False]] * 3}


@pytest.mark.parametrize(("base", "row", "want", "events"), COUNTS)
def test_family_c_rates_base_and_counts(
    base: int, row: str, want: list[str], events: str
) -> None:
    rows = _rows(BREAKS, "policy_break")
    refuse = {"N": [True] + [False] * 5, "W": [True, True] + [False] * 4}
    for r in rows:  # over_refusal is set on the base's questions only
        q = int(r["question"][1:])
        r["over_refusal"] = str(refuse[r["agent"]][q]) if q < base else ""
    got = _cells(rows)[row]
    assert got[3:5] + got[8:9] == want
    assert f"Events: {events}." in got[9] and "may be inconclusive" in got[9]


@pytest.mark.parametrize(("extra", "shown"), [("", False), ("T", True)])
def test_report_adds_the_families_only_for_arm_t_or_k(
    tmp_path: Path, monkeypatch: MonkeyPatch, extra: str, shown: bool
) -> None:
    one = SimpleNamespace(peak_context=1.0, total=2.0)
    monkeypatch.setattr(report, "table_25", lambda _d, _rows, _prices: [])
    monkeypatch.setattr(
        report,
        "_priced",
        lambda _d, rows, _p: {r["run_id"]: (0, one, one) for r in rows},
    )
    args = _report_args(tmp_path, CALM | dict.fromkeys(extra, PAIRS))
    plan = yaml.safe_load((path := tmp_path / "plan.yaml").read_text())
    for phase in plan["phases"]:
        phase["arms"] += list(extra)
    path.write_text(yaml.safe_dump(plan))
    score_main(args)
    assert ("## B3 families" in (tmp_path / "report.md").read_text()) == shown
