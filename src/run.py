"""Whole pipeline: python src/run.py  (fits take a few minutes on a laptop; --cached reuses outputs/surfaces.json)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

import vol as V

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
NAMES = {"SPY": "S&P 500 ETF", "AAPL": "Apple", "NVDA": "NVIDIA", "MSFT": "Microsoft", "AMZN": "Amazon", "TSLA": "Tesla", "JPM": "JPMorgan Chase"}


def sl(o):
    return [(s["T"], s["params"]) for s in o["slices"]]


def calendar_in_range(o):
    """Pairs of consecutive expiries where total variance falls with maturity somewhere inside both expiries' quoted strikes."""
    bad = 0
    for a, b in zip(o["slices"], o["slices"][1:]):
        lo, hi = max(a["k_range"][0], b["k_range"][0]), min(a["k_range"][1], b["k_range"][1])
        bad += int(any(V.svi_w(b["params"], x) < V.svi_w(a["params"], x) - 1e-6 for x in np.linspace(lo, hi, 40)))
    return bad


def summarize(S, mk):
    tick = {}
    for t, o in S.items():
        s = sl(o)
        pts = o["points"]
        iv = np.array([p["iv"] for p in pts]); y = np.array([p["yahoo_iv"] for p in pts])
        at = lambda k, d: V.surface_iv(s, k, d / 365)
        tick[t] = {
            "name": NAMES[t], "spot": o["spot"], "expiries": len(o["slices"]), "quotes": len(pts),
            "fit_rmse_vol_pts_median": float(np.median([x["rmse_vol"] for x in o["slices"]]) * 100),
            "butterfly_ok": sum(x["butterfly_ok"] for x in o["slices"]), "calendar_violations_quoted": calendar_in_range(o), "calendar_violations_wide": o["calendar_violations"],
            "atm_30d": at(0, 30), "atm_90d": at(0, 90), "atm_365d": at(0, 365),
            "skew_90d": at(math.log(0.9), 90) - at(math.log(1.1), 90),          # 90% put minus 110% call vol
            "put_wing_90d": at(math.log(0.9), 90) - at(0, 90),
            "term_slope_30_365": at(0, 365) - at(0, 30),
            "yahoo_corr": float(np.corrcoef(iv, y)[0, 1]), "yahoo_median_abs_gap_pts": float(np.median(np.abs(iv - y)) * 100),
        }
    # root-finding check: reprice every quote at its implied vol
    worst = 0.0
    for o in S.values():
        for s in o["slices"]:
            df = math.exp(-s["rate"] * s["T"])
            for p in o["points"]:
                if p["expiry"] != s["expiry"]:
                    continue
                pr = V.black(s["forward"], p["strike"], s["T"], p["iv"], df, p["type"] == "call")
                worst = max(worst, abs(pr - p["mid"]) / p["mid"])
    single = [t for t in S if t != "SPY"]
    return {
        "valuation_time": "2026-12-11 close (downloaded " + mk["downloaded_utc"][:16] + " UTC)",
        "rates": mk["rates"], "tickers": tick,
        "totals": {"quotes": sum(len(o["points"]) for o in S.values()), "expiries": sum(len(o["slices"]) for o in S.values()),
                   "butterfly_ok": sum(v["butterfly_ok"] for v in tick.values()), "calendar_violations_quoted": sum(v["calendar_violations_quoted"] for v in tick.values()),
                   "calendar_violations_wide": sum(v["calendar_violations_wide"] for v in tick.values()),
                   "calendar_pairs": sum(len(o["slices"]) - 1 for o in S.values()), "reprice_worst_rel_error": worst},
        "findings": {
            "all_put_skew": all(v["skew_90d"] > 0 for v in tick.values()),
            "spy_skew_ratio": tick["SPY"]["skew_90d"] / tick["SPY"]["atm_90d"],
            "single_stock_skew_ratio_median": float(np.median([tick[t]["skew_90d"] / tick[t]["atm_90d"] for t in single])),
            "inverted_term": [t for t, v in tick.items() if v["term_slope_30_365"] < -0.01],
        },
    }


def app_payload(S):
    out = {}
    for t, o in S.items():
        out[t] = {"name": NAMES[t], "spot": o["spot"],
                  "slices": [{"expiry": s["expiry"], "T": s["T"], "F": s["forward"], "r": s["rate"], "p": s["params"], "kr": s["k_range"]} for s in o["slices"]],
                  "pts": [[round(p["k"], 5), round(p["iv"], 5), round(p["T"], 5)] for p in o["points"]]}
    return out


def main():
    if "--cached" in sys.argv:
        S, mk = json.loads((OUT / "surfaces.json").read_text()), json.loads((ROOT / "data" / "raw" / "market.json").read_text())
    else:
        import build
        S, mk = build.build()
        OUT.mkdir(exist_ok=True)
        (OUT / "surfaces.json").write_text(json.dumps(S))
    m = summarize(S, mk)
    (OUT / "metrics.json").write_text(json.dumps(m, indent=1))
    import charts, parity
    charts.all_charts(S, m)
    app = app_payload(S)
    (OUT / "app_data.json").write_text(json.dumps(app, separators=(",", ":")))
    html = (ROOT / "app" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "app" / "engine.js").read_text(encoding="utf-8")
    html = html.replace("/*ENGINE_JS*/", js).replace("/*DATA*/null", json.dumps({"data": app, "metrics": m}, separators=(",", ":")).replace("</", "<\\/"))
    (OUT / "vol_surface.html").write_text(html, encoding="utf-8")
    print("parity cases", parity.write(S))
    print(json.dumps(m["totals"]), json.dumps(m["findings"]))


if __name__ == "__main__":
    main()
