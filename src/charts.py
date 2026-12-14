"""README charts: PNG (kaleido) and interactive HTML."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import plotly.graph_objects as go

import vol as V

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "charts"
INK, MUTED, GRID = "#1F2430", "#5B6475", "#E3E7EE"
TEAL, ORANGE, RED, LIGHT = "#00798C", "#D9822B", "#B3412E", "#7FB8C2"
SERIES = {"SPY": INK, "AAPL": TEAL, "NVDA": ORANGE, "MSFT": "#4B6FB5", "AMZN": "#8A6BBE", "TSLA": RED, "JPM": "#5E9E4A"}


def style(fig, title, subtitle=None, h=560, w=1000):
    t = f"<b>{title}</b>" + (f"<br><span style='font-size:13px;color:{MUTED}'>{subtitle}</span>" if subtitle else "")
    fig.update_layout(title=dict(text=t, x=0.01, xanchor="left", y=0.96), font=dict(family="Calibri, Carlito, Arial", size=14, color=INK),
                      paper_bgcolor="white", plot_bgcolor="white", height=h, width=w, margin=dict(l=70, r=30, t=100, b=60))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.write_html(OUT / f"{name}.html", include_plotlyjs="cdn")
    fig.write_image(OUT / f"{name}.png", scale=2)


def sl(o):
    return [(s["T"], s["params"]) for s in o["slices"]]


def surface_grid(o, m_lo=0.7, m_hi=1.3, n=41, d_lo=7):
    s = sl(o)
    mny = np.linspace(m_lo, m_hi, n)
    days = np.unique(np.concatenate([np.linspace(max(s[0][0] * 365, d_lo), min(s[-1][0] * 365, 730), 40)]))
    z = [[V.surface_iv(s, math.log(x), d / 365) * 100 for x in mny] for d in days]
    return mny * 100, days, np.array(z)


def surface3d(S):
    o = S["SPY"]
    x, y, z = surface_grid(o, 0.8, 1.15, d_lo=20)
    pts = [p for p in o["points"] if 0.8 <= math.exp(p["k"]) <= 1.15 and 20 <= p["T"] * 365 <= 730]
    fig = go.Figure([go.Surface(x=x, y=y, z=z, colorscale=[[0, "#E6F2F4"], [0.5, LIGHT], [1, TEAL]], opacity=0.92, colorbar=dict(title="IV %", len=0.6),
                                contours=dict(z=dict(show=True, color="white", width=1, start=8, end=40, size=2)), cmin=10, cmax=35),
                     go.Scatter3d(x=[math.exp(p["k"]) * 100 for p in pts], y=[p["T"] * 365 for p in pts], z=[p["iv"] * 100 for p in pts], mode="markers",
                                  marker=dict(size=1.8, color=INK, opacity=0.55), name="market quotes")])
    fig.update_layout(scene=dict(xaxis_title="Strike / forward (%)", yaxis_title="Days to expiry", zaxis_title="Implied vol (%)",
                                 camera=dict(eye=dict(x=1.7, y=-1.4, z=0.7)), aspectmode="manual", aspectratio=dict(x=1.2, y=1.2, z=0.7)), showlegend=False)
    style(fig, "SPY implied volatility surface (SVI fit per expiry, 11 Dec 2026 close)",
          "Expiries from 20 days to 2 years, strikes 80-115% of the forward. Dots are market quotes (out-of-the-money mids); the surface interpolates total variance", h=720, w=1000)
    save(fig, "surface_3d_spy")


def skew(S, m):
    fig = go.Figure()
    mny = np.linspace(0.75, 1.25, 81)
    for t, o in S.items():
        s = sl(o)
        fig.add_trace(go.Scatter(x=mny * 100, y=[V.surface_iv(s, math.log(x), 90 / 365) * 100 for x in mny], mode="lines", name=t,
                                 line=dict(color=SERIES[t], width=2.6 if t == "SPY" else 2)))
    fig.add_vline(x=100, line=dict(color=GRID, dash="dot"))
    fig.update_xaxes(title="Strike / forward (%)"); fig.update_yaxes(title="Implied vol, 90 days (%)")
    style(fig, "90-day skew: every name charges more for downside protection",
          f"Puts at 90% of the forward vs calls at 110%: SPY +{m['tickers']['SPY']['skew_90d'] * 100:.1f} vol pts; relative to its level, the index skew is the steepest")
    save(fig, "skew_90d")


def term(S, m):
    fig = go.Figure()
    for t, o in S.items():
        fig.add_trace(go.Scatter(x=[s["T"] * 365 for s in o["slices"]], y=[s["atm_iv"] * 100 for s in o["slices"]], mode="lines+markers", name=t,
                                 line=dict(color=SERIES[t], width=2), marker=dict(size=8)))
    fig.update_xaxes(title="Days to expiry", type="log", tickvals=[7, 14, 30, 60, 90, 180, 365, 730]); fig.update_yaxes(title="At-the-money implied vol (%)")
    inv = ", ".join(m["findings"]["inverted_term"]) or "none"
    style(fig, "Term structure: at-the-money vol by expiry", f"1-year ATM vol more than 1 pt below 30-day (near-term risk priced higher): {inv}")
    save(fig, "term_structure")


def fit_quality(S):
    o = S["SPY"]
    pick = [o["slices"][i] for i in (1, len(o["slices"]) // 2, len(o["slices"]) - 1)]
    fig = go.Figure()
    for s, c in zip(pick, (TEAL, ORANGE, INK)):
        pts = [p for p in o["points"] if p["expiry"] == s["expiry"]]
        fig.add_trace(go.Scatter(x=[math.exp(p["k"]) * 100 for p in pts], y=[p["iv"] * 100 for p in pts], mode="markers", marker=dict(size=8, color=c, opacity=0.45,
                                 line=dict(color="white", width=1)), name=f"{s['expiry']} quotes"))
        k = np.linspace(*s["k_range"], 120)
        fig.add_trace(go.Scatter(x=np.exp(k) * 100, y=[math.sqrt(V.svi_w(s["params"], x) / s["T"]) * 100 for x in k], mode="lines",
                                 line=dict(color=c, width=2.4), name=f"{s['expiry']} SVI (RMSE {s['rmse_vol'] * 100:.2f} pts)"))
    fig.update_xaxes(title="Strike / forward (%)"); fig.update_yaxes(title="Implied vol (%)")
    style(fig, "SVI fit vs market: SPY, three expiries", "Implied vols inverted from bid/ask mids by bisection on the Black-76 price")
    save(fig, "svi_fit_spy")


def all_charts(S, m):
    surface3d(S); skew(S, m); term(S, m); fit_quality(S)
