"""Cases for tests/parity_test.js: Black-76 prices, implied vols from real quotes, and surface points, all from Python."""
from __future__ import annotations

import json
import math
from pathlib import Path

import vol as V

ROOT = Path(__file__).resolve().parents[1]
KS = [-0.4, -0.2, -0.1, -0.05, 0, 0.05, 0.1, 0.2]
DAYS = [10, 30, 60, 90, 180, 365, 540]


def write(S):
    iv_cases, surf = [], []
    for t, o in S.items():
        by = {s["expiry"]: s for s in o["slices"]}
        for p in o["points"][::25]:
            s = by[p["expiry"]]
            df = math.exp(-s["rate"] * s["T"])
            call = p["type"] == "call"
            iv_cases.append({"price": p["mid"], "F": s["forward"], "K": p["strike"], "T": s["T"], "df": df, "call": call,
                             "iv": V.implied_vol(p["mid"], s["forward"], p["strike"], s["T"], df, call),
                             "bs": V.black(s["forward"], p["strike"], s["T"], p["iv"], df, call), "vol": p["iv"]})
        sl = [(s["T"], s["params"]) for s in o["slices"]]
        surf.append({"ticker": t, "iv": [[V.surface_iv(sl, k, d / 365) for k in KS] for d in DAYS]})
    (ROOT / "outputs" / "parity_cases.json").write_text(json.dumps({"ks": KS, "days": DAYS, "iv": iv_cases, "surface": surf}))
    return len(iv_cases) + len(surf) * len(KS) * len(DAYS)
