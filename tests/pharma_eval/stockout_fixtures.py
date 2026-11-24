from __future__ import annotations

from .checker_fixtures import KEY

Q7_HEAD = "Yes, DC-EAST is at risk. On hand 69 vs safety 724, and 54 vs safety 386.\n"

NAMED_KEY = {
    **KEY["Q7"],
    "packs": [
        {
            **p,
            "product": {
                "FG-1001": "LACRIVIA 0.1% 5 mL",
                "FG-1002": "LACRIVIA 0.1% 10 mL",
            }[p["material"]],
        }
        for p in KEY["Q7"]["packs"]
    ],
}
FG_1002_LINE = "- LACRIVIA 0.1% 10 mL: 1.9 days of supply\n"
