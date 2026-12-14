// app/engine.js against src/vol.py (outputs/parity_cases.json), then the built page in Chromium.
const fs = require("fs"), path = require("path");
const root = path.resolve(__dirname, "..");
global.window = {};
eval(fs.readFileSync(path.join(root, "app/engine.js"), "utf8"));
const V = window.Vol;
const P = JSON.parse(fs.readFileSync(path.join(root, "outputs/parity_cases.json"), "utf8"));
const D = JSON.parse(fs.readFileSync(path.join(root, "outputs/app_data.json"), "utf8"));
let n = 0, bad = 0, worst = 0;
const near = (a, b, tol, w) => { n++; const d = a === null || b === null ? (a === b ? 0 : Infinity) : Math.abs(a - b); if (d > worst && d !== Infinity) worst = d; if (!(d <= tol)) { bad++; if (bad < 6) console.log("mismatch", w, a, b); } };
P.iv.forEach(c => {
  near(V.black(c.F, c.K, c.T, c.vol, c.df, c.call), c.bs, 1e-9 * Math.max(1, c.bs), "price");
  near(V.impliedVol(c.price, c.F, c.K, c.T, c.df, c.call), c.iv, 1e-7, "iv");
});
P.surface.forEach(c => {
  const sl = D[c.ticker].slices.map(s => [s.T, s.p]);
  P.days.forEach((d, i) => P.ks.forEach((k, j) => near(V.surfaceIv(sl, k, d / 365), c.iv[i][j], 1e-12, "surface")));
});
console.log(`engine parity: ${P.iv.length} quotes priced and inverted, ${P.surface.length * P.ks.length * P.days.length} surface points; ${n} values, worst gap ${worst.toExponential(2)}, ${bad} mismatches`);
(async () => {
  const { chromium } = require("playwright");
  const b = await chromium.launch(process.env.BP ? { executablePath: process.env.BP } : {});
  const p = await b.newPage({ viewport: { width: 1500, height: 1000 } });
  const errs = []; p.on("pageerror", e => errs.push(String(e)));
  if (process.env.PLOTLY_JS) await p.route(/cdnjs/, r => r.fulfill({ path: process.env.PLOTLY_JS, contentType: "text/javascript" }));
  await p.goto("file://" + path.join(root, "outputs/vol_surface.html"));
  await p.waitForTimeout(1200);
  await p.click('#tabs button[data-t="NVDA"]');
  await p.fill("#cK", "120"); await p.fill("#cD", "90"); await p.selectOption("#cC", "put");
  await p.waitForTimeout(200);
  const shown = await p.$eval("#calcIv", e => e.textContent);
  const sl = D.NVDA.slices, T = 90 / 365;
  let F; for (let i = 0; i < sl.length - 1; i++) if (sl[i].T <= T && T <= sl[i + 1].T) F = sl[i].F + (sl[i + 1].F - sl[i].F) * (T - sl[i].T) / (sl[i + 1].T - sl[i].T);
  const want = (V.surfaceIv(sl.map(s => [s.T, s.p]), Math.log(120 / F), T) * 100).toFixed(2) + "%";
  console.log(`browser: NVDA 120 put, 90 days shows ${shown}, engine ${want}; ${errs.length} page errors`);
  await b.close();
  const ok = bad === 0 && shown === want && errs.length === 0;
  console.log(ok ? "PASS" : "FAIL"); process.exit(ok ? 0 : 1);
})();
