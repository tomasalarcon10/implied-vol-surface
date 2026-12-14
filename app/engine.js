// JavaScript twin of src/vol.py (Black-76, implied vol by bisection, raw SVI, surface interpolation); checked by tests/parity_test.js.
(function () {
  function erfc(x) {
    if (x < 0) return 2 - erfc(-x);
    if (x < 3) {   // Taylor series of erf
      let term = x, sum = x, n = 0;
      while (Math.abs(term) > 1e-17 * Math.abs(sum)) { n++; term *= -x * x / n; sum += term / (2 * n + 1); }
      return 1 - 2 / Math.sqrt(Math.PI) * sum;
    }
    // continued fraction (modified Lentz)
    const tiny = 1e-300; let f = x, C = x, D = 0;
    for (let i = 1; i < 300; i++) {
      const a = i / 2; D = x + a * D; D = D === 0 ? tiny : D; C = x + a / C; C = C === 0 ? tiny : C; D = 1 / D;
      const d = C * D; f *= d; if (Math.abs(d - 1) < 1e-16) break;
    }
    return Math.exp(-x * x) / Math.sqrt(Math.PI) / f;
  }
  const ncdf = x => 0.5 * erfc(-x / Math.SQRT2);
  function black(F, K, T, vol, df, call) {
    if (vol <= 0 || T <= 0) return call ? df * Math.max(F - K, 0) : df * Math.max(K - F, 0);
    const s = vol * Math.sqrt(T), d1 = (Math.log(F / K) + 0.5 * s * s) / s, d2 = d1 - s;
    return call ? df * (F * ncdf(d1) - K * ncdf(d2)) : df * (K * ncdf(-d2) - F * ncdf(-d1));
  }
  function impliedVol(price, F, K, T, df, call) {
    let lo = 1e-4, hi = 5.0;
    const intrinsic = call ? df * Math.max(F - K, 0) : df * Math.max(K - F, 0), upper = call ? df * F : df * K;
    if (!(intrinsic < price && price < upper)) return null;
    if (black(F, K, T, lo, df, call) - price > 0 || black(F, K, T, hi, df, call) - price < 0) return null;
    for (let i = 0; i < 200; i++) {
      const mid = 0.5 * (lo + hi);
      if (black(F, K, T, mid, df, call) - price < 0) lo = mid; else hi = mid;
      if (hi - lo < 1e-10) break;
    }
    return 0.5 * (lo + hi);
  }
  function sviW(p, k) { const [a, b, rho, m, sig] = p, x = k - m; return a + b * (rho * x + Math.sqrt(x * x + sig * sig)); }
  function surfaceIv(slices, k, T) {   // slices: [[T, params], ...] sorted by T
    const n = slices.length;
    if (T <= slices[0][0]) return Math.sqrt(Math.max(sviW(slices[0][1], k), 1e-12) / slices[0][0]);
    if (T >= slices[n - 1][0]) return Math.sqrt(Math.max(sviW(slices[n - 1][1], k), 1e-12) / slices[n - 1][0]);
    for (let i = 0; i < n - 1; i++) {
      const [t0, p0] = slices[i], [t1, p1] = slices[i + 1];
      if (t0 <= T && T <= t1) { const w0 = sviW(p0, k), w1 = sviW(p1, k), w = w0 + (w1 - w0) * (T - t0) / (t1 - t0); return Math.sqrt(Math.max(w, 1e-12) / T); }
    }
    return null;
  }
  window.Vol = { erfc, ncdf, black, impliedVol, sviW, surfaceIv };
})();
