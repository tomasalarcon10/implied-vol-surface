"""From option quotes to fitted surfaces: forwards by put-call parity, implied vols from out-of-the-money mid prices,
an SVI fit per expiry, and arbitrage checks."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

import vol as V

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
VALUATION = pd.Timestamp("2026-12-11 16:00")   # quotes are Friday's close (downloaded on Sunday)
MIN_DAYS = 7
MAX_SPREAD = 0.5   # (ask - bid) / mid


def market():
    return json.loads((RAW / "market.json").read_text())


def rate(T, rates):
    """Treasury yield interpolated linearly in maturity, flat outside; continuously compounded."""
    xs = sorted((float(k), v) for k, v in rates.items())
    if T <= xs[0][0]:
        y = xs[0][1]
    elif T >= xs[-1][0]:
        y = xs[-1][1]
    else:
        for (t0, y0), (t1, y1) in zip(xs, xs[1:]):
            if t0 <= T <= t1:
                y = y0 + (y1 - y0) * (T - t0) / (t1 - t0)
                break
    return math.log(1 + y)


def quotes():
    d = pd.read_csv(RAW / "chains.csv.gz")
    d["T"] = (pd.to_datetime(d["expiry"]) + pd.Timedelta(hours=16) - VALUATION).dt.total_seconds() / (365 * 86400)
    d["mid"] = (d["bid"] + d["ask"]) / 2
    d["spread"] = (d["ask"] - d["bid"]) / d["mid"]
    return d


def forward(g, spot, T, r):
    """Forward implied by put-call parity, from the strikes nearest the spot that have both a call and a put quote."""
    c = g[(g["type"] == "call") & (g["bid"] > 0)].set_index("strike")["mid"]
    p = g[(g["type"] == "put") & (g["bid"] > 0)].set_index("strike")["mid"]
    both = c.index.intersection(p.index)
    if len(both) == 0:
        return None
    near = sorted(both, key=lambda k: abs(k - spot))[:6]
    df = math.exp(-r * T)
    return float(np.median([k + (c[k] - p[k]) / df for k in near]))


def fit_svi(k, w, weights):
    """Raw SVI by weighted least squares on total variance, with the usual parameter bounds."""
    a0 = max(min(w) * 0.9, 1e-6)
    x0 = [a0, 0.1, -0.5, 0.0, 0.1]
    lo = [-1.0, 1e-6, -0.999, -1.0, 1e-4]
    hi = [5.0, 5.0, 0.999, 1.0, 2.0]

    def res(p):
        model = np.array([V.svi_w(p, x) for x in k])
        pen = max(0.0, -(p[0] + p[1] * p[4] * math.sqrt(1 - p[2] ** 2))) * 1e3   # keeps w >= 0
        return np.append((model - w) * weights, pen)
    best = None
    for rho0 in (-0.7, -0.3, 0.0):
        for s0 in (0.05, 0.2):
            r = least_squares(res, [a0, 0.1, rho0, 0.0, s0], bounds=(lo, hi), max_nfev=4000)
            if best is None or r.cost < best.cost:
                best = r
    return [float(v) for v in best.x]


def build():
    mk = market()
    d = quotes()
    out = {}
    for t, info in mk["tickers"].items():
        spot = info["spot"]
        slices, points = [], []
        for e, g in d[d["ticker"] == t].groupby("expiry"):
            T = float(g["T"].iloc[0])
            if T * 365 < MIN_DAYS:
                continue
            r = rate(T, mk["rates"])
            F = forward(g, spot, T, r)
            if F is None:
                continue
            df = math.exp(-r * T)
            q = g[(g["bid"] > 0) & (g["ask"] > g["bid"]) & (g["spread"] < MAX_SPREAD)]
            q = q[((q["type"] == "put") & (q["strike"] < F)) | ((q["type"] == "call") & (q["strike"] >= F))]
            rows = []
            for _, o in q.iterrows():
                k = math.log(o["strike"] / F)
                if abs(k) > max(0.15, 3.5 * 0.5 * math.sqrt(T)):   # keep strikes within a few standard deviations
                    continue
                iv = V.implied_vol(o["mid"], F, o["strike"], T, df, o["type"] == "call")
                if iv is None or iv > 3:
                    continue
                rows.append({"k": k, "iv": iv, "strike": float(o["strike"]), "type": o["type"], "mid": float(o["mid"]), "spread": float(o["spread"]),
                             "yahoo_iv": float(o["impliedVolatility"]), "volume": float(o["volume"]) if o["volume"] == o["volume"] else 0.0})
            if len(rows) < 8:
                continue
            kk = np.array([x["k"] for x in rows])
            w = np.array([x["iv"] ** 2 * T for x in rows])
            wt = 1 / np.maximum(np.array([x["spread"] for x in rows]), 0.02)
            p = fit_svi(kk, w, wt / wt.mean())
            fit = np.array([math.sqrt(max(V.svi_w(p, x), 1e-12) / T) for x in kk])
            rmse = float(np.sqrt(np.mean((fit - np.array([x["iv"] for x in rows])) ** 2)))
            gmin = min(V.svi_g(p, x) for x in np.linspace(kk.min(), kk.max(), 200))
            slices.append({"expiry": e, "T": T, "forward": F, "rate": r, "params": p, "n": len(rows), "rmse_vol": rmse,
                           "butterfly_ok": bool(gmin >= -1e-6), "k_range": [float(kk.min()), float(kk.max())],
                           "atm_iv": math.sqrt(max(V.svi_w(p, 0.0), 1e-12) / T)})
            points += [{**x, "expiry": e, "T": T} for x in rows]
        # calendar arbitrage: total variance must not fall with maturity at fixed k
        cal = 0
        grid = np.linspace(-0.3, 0.3, 25)
        for s0, s1 in zip(slices, slices[1:]):
            cal += int(any(V.svi_w(s1["params"], x) < V.svi_w(s0["params"], x) - 1e-6 for x in grid))
        out[t] = {"spot": spot, "dividend_yield": info["dividend_yield"], "slices": slices, "points": points, "calendar_violations": cal}
    return out, mk
