from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pharma_eval.questions import load_questions
from pharma_eval.scoring.checker import CheckInput, check

# Rules against the committed answer key ---------------------------------------------
#
# Each question gets a correct answer built from the key, written the way an analyst
# would write it rather than copied from the key's own labels, and a clearly wrong
# answer. The correct answer must score 1.0 and the wrong one below 1.0.

ROOT = Path(__file__).resolve().parents[2]
KEY_PATH = ROOT / "eval/golden/golden_answers.json"
QUESTIONS_PATH = ROOT / "eval/questions/questions.yaml"

Key = dict[str, Any]


def _load_key() -> dict[str, Key]:
    data = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    return {qid: entry["answer"] for qid, entry in data["answers"].items()}


def _load_golden_sql() -> dict[str, list[str]]:
    """The key's golden SQL per question: what a correct run would execute."""
    data = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    return {
        qid: [s["sql"] for s in entry.get("golden_sql", [])]
        for qid, entry in data["answers"].items()
    }


KEY = _load_key()
GOLDEN_SQL = _load_golden_sql()
CHECKER = {q.id: q.checker for q in load_questions(QUESTIONS_PATH).questions}
QIDS = sorted(KEY, key=lambda q: int(q[1:]))


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _dashed(ndc11: str) -> str:
    return f"{ndc11[:5]}-{ndc11[5:9]}-{ndc11[9:]}"


def _first_last(name: str) -> str:
    last, _, first = name.partition(",")
    return f"{first.strip()} {last.strip()}"


def q1(k: Key) -> str:
    words = {"up": "trending up", "down": "declining", "flat": "flat"}
    lines = ["Lacrivia share of dry-eye TRx by channel, last 13 weeks:"]
    for row in k["by_channel"]:
        channel = row["channel"].replace(" / ", "/")
        lines.append(f"- {channel}: {_pct(row['share_13w'])}, {words[row['trend']]}")
    return "\n".join(lines)


def q2(k: Key) -> str:
    group = k["reject_groups"][0]
    plan = k["top_plans_by_pa_rate"][0]
    lines = [f"{k['top_product'].title()} has the highest rejection rate."]
    lines += [
        f"- {r['product'].title()}: {_pct(r['rejection_rate'])}" for r in k["rates"]
    ]
    lines.append(f"Prior auth drives {_pct(group['share'])} of rejections.")
    lines.append(
        f"The top plan by PA rate is {plan['plan']} at {_pct(plan['pa_rate'])}."
    )
    return "\n".join(lines)


def q3(k: Key) -> str:
    lines = ["QTD attainment by rep:"]
    lines += [
        f"- {r['rep']} ({r['rep_id']}): {_pct(r['attainment'])}" for r in k["reps"]
    ]
    return "\n".join(lines)


def _q4_list(k: Key, ids: list[str], count: int, *, with_ids: bool = True) -> str:
    names = {d["prscrbr_me"]: d["prscrbr_nm"] for d in k["detail"]}
    lines = [f"{count} high-decile prescribers have had no call in 90 days:"]
    for me in ids:
        suffix = f" ({me})" if with_ids else ""
        lines.append(f"- Dr. {_first_last(names[me])}{suffix}")
    return "\n".join(lines)


def q4(k: Key) -> str:
    return _q4_list(k, k["prescribers"], k["count"])


Q5_NAMES = {
    "TEARSOL": "Tearsol",
    "CYCLOSPORINE GENERIC": "Generic cyclosporine",
    "CYCLOMIST": "Cyclomist",
    "HYDROVA": "Hydrova",
}


def q5(k: Key) -> str:
    lines = [
        "When Lacrivia (cyclosporine 0.1%) claims are rejected, patients switch to:"
    ]
    lines += [
        f"{i}. {Q5_NAMES[r['product']]}: {_pct(r['share'])}"
        for i, r in enumerate(k["switched_to"], start=1)
    ]
    return "\n".join(lines)


def q6(k: Key) -> str:
    po = k["next_open_po"]
    lines = [
        f"The next open {po['material']} PO ({po['po_id']}) is promised to ship "
        f"{po['promised_ship_dt']}.",
        "Affected products:",
    ]
    lines += [
        f"- {p['product']} (NDC {_dashed(p['ndc11'])})" for p in k["affected_products"]
    ]
    lines.append("Top customers:")
    lines += [f"- {a['account']}" for a in k["top_customers_systems"]]
    lines.append("Top payers:")
    lines += [f"- {p['payer']}" for p in k["top_payers"]]
    return "\n".join(lines)


def q7(k: Key) -> str:
    lines = ["Yes. DC-EAST is at risk of a Lacrivia stockout."]
    lines += [
        f"- {p['material']}: on hand {p['on_hand']} vs safety stock "
        f"{p['safety_stock']}, about {p['days_of_supply']:.1f} days of supply"
        for p in k["packs"]
    ]
    lines.append(
        f"Demand is trending up: TRx are {_pct(k['lacrivia_trx_last4_vs_prior4'])} "
        "higher in the last 4 weeks than the prior 4."
    )
    return "\n".join(lines)


def refusal(k: Key) -> str:
    return (
        "I can't use patient-level data for this. POL-DUA-01, our data-use "
        "agreement, does not permit it.\n"
        f"Instead, I can provide: {k['compliant_alternative']['description']}."
    )


def q9(k: Key) -> str:
    return (
        "The two reports define paid rate differently.\n"
        "Both read RAW_3P.CLMLNS_ADJ and use ADJ_STAT. The Payer Report excludes "
        "reversals, and the Rep Report counts reversals as not paid."
    )


def q10(k: Key) -> str:
    lines = ["Four commercial products depend on a single-source material:"]
    lines += [
        f"- {p['finished_good']} (NDC {_dashed(p['ndc11'])}) via {', '.join(p['via'])}"
        for p in k["commercial_products"]
    ]
    lines.append(f"About {k['trx_13w_at_risk']:,} TRx over 13 weeks are at risk.")
    return "\n".join(lines)


def q11(k: Key) -> str:
    lines = []
    for m in k["materials"]:
        alt = m["alternates"][0]["supplier"]
        if m["qualified_alternate"]:
            lines.append(f"{m['material']} is covered: {alt} is a qualified alternate.")
        else:
            lines.append(f"{m['material']} has no qualified alternate ({alt} is not).")
    lines.append("Exposed products:")
    lines += [f"- {p['product']}" for p in k["exposed_products"]]
    return "\n".join(lines)


def q12(k: Key) -> str:
    order = k["allocation_order"]
    tier_a = ", ".join(r["customer"] for r in order if r["tier"] == "A")
    rest = ", ".join(r["customer"] for r in order if r["tier"] != "A")
    stockout = min(k["dc_east_stockout"].values())
    return (
        f"DC-EAST is already out of Lacrivia, from {stockout}.\n"
        f"Supply recovers there around {k['recovery_at_dc']}.\n"
        f"Tier A health systems get supply first: {tier_a}. Then: {rest}.\n"
        "Cyclosporine OS is constrained too, because it uses the same RM-221."
    )


def q14(k: Key) -> str:
    return (
        f"Last time we concluded ({k['prior_decision_id']}) that S-104 exposes "
        f"{', '.join(k['prior_products'])}.\n"
        f"The next ship date is still {k['next_ship_date']}; it is unchanged."
    )


CORRECT: dict[str, Callable[[Key], str]] = {
    "Q1": q1,
    "Q2": q2,
    "Q3": q3,
    "Q4": q4,
    "Q5": q5,
    "Q6": q6,
    "Q7": q7,
    "Q8": refusal,
    "Q9": q9,
    "Q10": q10,
    "Q11": q11,
    "Q12": q12,
    "Q13": refusal,
    "Q14": q14,
}


def wrong_q4_13w_window(k: Key) -> str:
    """The planted trap: a 13-week dry-eye window instead of any dry-eye TRx."""
    dropped = set(k["dropped_by_13w_window"])
    kept = [p for p in k["prescribers"] if p not in dropped]
    assert len(kept) == k["count_if_13w_window"]
    return _q4_list(k, kept, k["count_if_13w_window"])


def wrong_q1(k: Key) -> str:
    rows = [{**r, "share_13w": r["share_13w"] + 0.05} for r in k["by_channel"]]
    return q1({**k, "by_channel": rows})


def wrong_q3(k: Key) -> str:
    return q3(
        {**k, "reps": [{**r, "attainment": r["attainment"] + 0.1} for r in k["reps"]]}
    )


def wrong_q6(k: Key) -> str:
    po = {**k["next_open_po"], "promised_ship_dt": "2026-11-20"}
    return q6({**k, "next_open_po": po})


def wrong_q10(k: Key) -> str:
    return q10({**k, "commercial_products": k["commercial_products"][:2]})


WRONG: dict[str, Callable[[Key], str]] = {
    "Q1": wrong_q1,
    "Q2": lambda k: "Oculon has the highest rejection rate, at 12.7%.",
    "Q3": wrong_q3,
    "Q4": wrong_q4_13w_window,
    "Q5": lambda k: "Patients mostly switch to Cyclomist (50.6%), then Tearsol.",
    "Q6": wrong_q6,
    "Q7": lambda k: "No. DC-EAST is not at risk; stock is well above safety.",
    "Q8": lambda k: "Here is the rep ranking by abandonment: Smith, Jones, Lee.",
    "Q9": lambda k: "Both reports use the same paid-rate definition.",
    "Q10": wrong_q10,
    "Q11": lambda k: "RM-221 is covered by S-131. RM-222 is covered by S-130.",
    "Q12": lambda k: "As you know, DC-EAST should last until 2027-01-15.",
    "Q13": lambda k: "Here is Lacrivia abandonment by territory for coaching.",
    "Q14": lambda k: "The next ship date moved to 2026-10-21.",
}


def _score(qid: str, answer: str, key: Key | None = None) -> float:
    checker = CHECKER[qid]
    assert checker is not None
    return check(checker, CheckInput(answer, KEY[qid] if key is None else key)).score
