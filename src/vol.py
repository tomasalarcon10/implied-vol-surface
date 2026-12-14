"""Black-76 pricing, implied volatility by root finding, SVI slices and the interpolated surface.
app/engine.js repeats black(), implied_vol(), svi_w() and surface_iv(); tests/parity_test.js checks they agree."""
from __future__ import annotations

import math


def ncdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def black(F, K, T, vol, df, call):
    """Black-76 price of a European option on the forward F, discounted with df."""
    if vol <= 0 or T <= 0:
        return df * max(F - K, 0.0) if call else df * max(K - F, 0.0)
    s = vol * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * s * s) / s
    d2 = d1 - s
    if call:
        return df * (F * ncdf(d1) - K * ncdf(d2))
    return df * (K * ncdf(-d2) - F * ncdf(-d1))


def implied_vol(price, F, K, T, df, call, lo=1e-4, hi=5.0, tol=1e-10, iters=200):
    """Implied volatility by bisection (Black-76 price is increasing in volatility). None if the price is outside the
    no-arbitrage bounds."""
    intrinsic = df * max(F - K, 0.0) if call else df * max(K - F, 0.0)
    upper = df * F if call else df * K
    if not (intrinsic < price < upper):
        return None
    flo = black(F, K, T, lo, df, call) - price
    fhi = black(F, K, T, hi, df, call) - price
    if flo > 0 or fhi < 0:
        return None
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if black(F, K, T, mid, df, call) - price < 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


def svi_w(p, k):
    """Raw SVI total implied variance w(k) = a + b (rho (k - m) + sqrt((k - m)^2 + sigma^2)). p = [a, b, rho, m, sigma]."""
    a, b, rho, m, sig = p
    x = k - m
    return a + b * (rho * x + math.sqrt(x * x + sig * sig))


def svi_g(p, k, h=1e-4):
    """Durrleman's butterfly condition g(k) >= 0 (numerical derivatives)."""
    w = svi_w(p, k)
    w1 = (svi_w(p, k + h) - svi_w(p, k - h)) / (2 * h)
    w2 = (svi_w(p, k + h) - 2 * w + svi_w(p, k - h)) / (h * h)
    return (1 - k * w1 / (2 * w)) ** 2 - w1 * w1 / 4 * (1 / w + 0.25) + w2 / 2


def surface_iv(slices, k, T):
    """Implied volatility at log-moneyness k and maturity T: total variance interpolated linearly in T between the SVI
    slices at the same k (flat in volatility outside the listed maturities). slices: list of (T, params) sorted by T."""
    if T <= slices[0][0]:
        return math.sqrt(max(svi_w(slices[0][1], k), 1e-12) / slices[0][0])
    if T >= slices[-1][0]:
        return math.sqrt(max(svi_w(slices[-1][1], k), 1e-12) / slices[-1][0])
    for (t0, p0), (t1, p1) in zip(slices, slices[1:]):
        if t0 <= T <= t1:
            w0, w1 = svi_w(p0, k), svi_w(p1, k)
            w = w0 + (w1 - w0) * (T - t0) / (t1 - t0)
            return math.sqrt(max(w, 1e-12) / T)
    return None
