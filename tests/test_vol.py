import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vol as V  # noqa: E402


def test_put_call_parity():
    F, K, T, df, s = 100.0, 95.0, 0.5, 0.98, 0.3
    assert V.black(F, K, T, s, df, True) - V.black(F, K, T, s, df, False) == pytest.approx(df * (F - K), abs=1e-12)


def test_implied_vol_round_trip():
    for s in (0.05, 0.2, 0.8, 2.0):
        for K in (60.0, 100.0, 150.0):
            for call in (True, False):
                p = V.black(100.0, K, 0.75, s, 0.97, call)
                intrinsic = 0.97 * max(100.0 - K, 0.0) if call else 0.97 * max(K - 100.0, 0.0)
                if p - intrinsic > 1e-6:   # otherwise the price carries no information about volatility
                    assert V.implied_vol(p, 100.0, K, 0.75, 0.97, call) == pytest.approx(s, abs=1e-8)


def test_implied_vol_rejects_arbitrage():
    assert V.implied_vol(4.0, 100.0, 95.0, 0.5, 1.0, True) is None   # below intrinsic
    assert V.implied_vol(101.0, 100.0, 95.0, 0.5, 1.0, True) is None  # above the forward


def test_svi_minimum_and_butterfly():
    p = [0.02, 0.1, -0.5, 0.05, 0.1]
    k_min = p[3] - p[2] * p[4] / math.sqrt(1 - p[2] ** 2)
    assert V.svi_w(p, k_min) == pytest.approx(p[0] + p[1] * p[4] * math.sqrt(1 - p[2] ** 2), abs=1e-12)
    assert all(V.svi_g(p, k / 10) >= 0 for k in range(-5, 6))


def test_surface_interpolates_total_variance():
    a, b = [0.01, 0.1, -0.3, 0, 0.1], [0.04, 0.1, -0.3, 0, 0.1]
    sl = [(0.25, a), (1.0, b)]
    w = 0.5 * (V.svi_w(a, 0.1) + V.svi_w(b, 0.1))
    assert V.surface_iv(sl, 0.1, 0.625) == pytest.approx(math.sqrt(w / 0.625), abs=1e-14)
    assert V.surface_iv(sl, 0.1, 0.25) == pytest.approx(math.sqrt(V.svi_w(a, 0.1) / 0.25))


@pytest.fixture(scope="module")
def outputs():
    p = ROOT / "outputs" / "metrics.json"
    if not p.exists():
        pytest.skip("run src/run.py first")
    return json.loads(p.read_text()), json.loads((ROOT / "outputs" / "surfaces.json").read_text())


def test_fits_are_clean(outputs):
    m, S = outputs
    assert m["totals"]["butterfly_ok"] == m["totals"]["expiries"]
    assert m["totals"]["reprice_worst_rel_error"] < 1e-6
    for t, v in m["tickers"].items():
        assert v["fit_rmse_vol_pts_median"] < 2.0, t


def test_headline_claims(outputs):
    m, _ = outputs
    f = m["findings"]
    assert f["all_put_skew"]
    assert f["spy_skew_ratio"] > 3 * f["single_stock_skew_ratio_median"]
    assert m["tickers"]["NVDA"]["term_slope_30_365"] < -0.05
