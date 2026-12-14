# Implied Volatility Surface

**How does the options market price risk across strikes and maturities?** This project takes real option chains for the S&P 500 ETF (SPY) and six large US stocks (Apple, NVIDIA, Microsoft, Amazon, Tesla, JPMorgan Chase). It inverts Black-76 by root-finding to get an implied volatility for every quote and fits a raw SVI smile to each expiry. The smiles are joined into a 3D surface you can rotate, slice and query in the browser.

All numbers come from `outputs/metrics.json`.

![SPY implied volatility surface](outputs/charts/surface_3d_spy.png)

## Answer

The snapshot is the close of 11 December 2026: 8,370 out-of-the-money quotes across 132 expiries, from 7 days to 2 years.

1. **Every name charges more for downside protection than for upside.** For 90-day options, a put struck at 90% of the forward trades 10.7 vol points above a call at 110% for SPY. The gap is 4.1 to 7.1 points for the single stocks.
2. **Relative to its own level, the index skew is far steeper.** SPY's 90-day skew is 56% of its at-the-money vol. For the median single stock it is about 12%. Index puts insure against a market-wide crash, which diversification cannot remove, so investors pay most for them. Single stocks carry more idiosyncratic risk on both sides: they can jump up as well as down.
3. **Maturity tells a story per name.**
   - NVIDIA's at-the-money vol falls from 59.8% at 30 days to 51.7% at one year, and JPMorgan's from 30.6% to 26.4%: near-term risk is priced higher than long-run risk.
   - Apple and Amazon slope upward (+3.6 and +3.5 points).
   - Apple, Microsoft and Amazon show a step up at the expiries just after late January, where their next earnings reports are expected (see the term structure chart).
   - SPY is flat at 19.5%.

| Ticker | Name | Expiries | Quotes | ATM vol 30d | ATM vol 1y | 1y minus 30d (pts) | 90d skew (pts) | Skew / ATM | Fit RMSE (vol pts, median) | Calendar breaks | Corr. with Yahoo IV |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SPY | S&P 500 ETF | 25 | 3,680 | 19.5% | 19.5% | -0.0 | 10.7 | 56% | 1.08 | 6 | 0.98 |
| AAPL | Apple | 20 | 731 | 24.4% | 28.0% | +3.6 | 7.1 | 26% | 0.23 | 0 | 0.91 |
| NVDA | NVIDIA | 21 | 959 | 59.8% | 51.7% | -8.2 | 4.2 | 7% | 0.58 | 1 | 0.94 |
| MSFT | Microsoft | 21 | 1,119 | 35.8% | 36.3% | +0.5 | 4.8 | 12% | 0.29 | 0 | 0.73 |
| AMZN | Amazon | 19 | 686 | 35.1% | 38.6% | +3.5 | 4.4 | 11% | 0.35 | 0 | 0.83 |
| TSLA | Tesla | 18 | 1,051 | 49.0% | 48.4% | -0.6 | 4.1 | 8% | 0.67 | 1 | 0.88 |
| JPM | JPMorgan Chase | 8 | 144 | 30.6% | 26.4% | -4.1 | 7.0 | 26% | 0.43 | 0 | 0.75 |

*90d skew is the implied vol of a 90% strike minus a 110% strike, 90 days out, read from the fitted surface. Calendar breaks count consecutive expiry pairs where total variance falls with maturity within the strikes both expiries quote.*

![90-day skew](outputs/charts/skew_90d.png)

![Term structure](outputs/charts/term_structure.png)

## Method

1. **Quotes.** `src/fetch.py` downloads every call and put up to two years out with yfinance, plus spot, dividend yield and the 13-week, 5-year and 10-year Treasury yields. Prices are bid/ask mids. Quotes are kept only if:
   - they have a positive bid and a bid/ask spread under 50% of the mid;
   - they are out of the money (puts below the forward, calls above);
   - they are within a few standard deviations of the forward.

   Expiries under 7 days are dropped.
2. **Forward and rate.** The forward for each expiry comes from put-call parity on the six strikes nearest the spot (median of K + (C - P) / DF). This absorbs dividends and borrow costs without having to model them. The discount factor uses the Treasury curve interpolated linearly in maturity.
3. **Implied vol by root-finding.** The Black-76 price is monotone in volatility, so bisection on [0.01%, 500%] always converges. A price outside the no-arbitrage bounds returns no vol rather than a wrong one. Repricing every quote at its implied vol reproduces the mid to a worst relative error of 2.4e-09.
4. **SVI per expiry.** Raw SVI, w(k) = a + b(rho(k - m) + sqrt((k - m)^2 + sigma^2)), is fitted to total variance by weighted least squares (tighter spreads weigh more) from several starting points.
5. **Arbitrage checks.**
   - Durrleman's butterfly condition g(k) >= 0 holds on all 132 fitted expiries.
   - The calendar condition (total variance non-decreasing in maturity) fails on 8 of 125 consecutive pairs within quoted strikes. It fails on 27 if the check extends to log-moneyness of plus or minus 0.3, where the smiles are extrapolated. The fits are per expiry and do not impose the calendar condition; doing so (for example with SSVI) is the natural next step.
6. **Surface.** Between expiries, total variance is interpolated linearly in maturity at fixed log-moneyness, so the surface goes exactly through every fitted smile.

![SVI fit vs market](outputs/charts/svi_fit_spy.png)

## Checks

- `tests/test_vol.py` (pytest, 7 tests):
  - put-call parity;
  - implied-vol round trips;
  - rejection of arbitrage prices;
  - the SVI minimum and butterfly condition;
  - surface interpolation;
  - the fit quality and the headline claims against `outputs/metrics.json`.
- `tests/parity_test.js` (Node + Playwright) checks that `app/engine.js` matches `src/vol.py`:
  - prices and implied vols for 339 real quotes;
  - 392 surface points across the seven tickers.

  Then it opens the built page in Chromium, enters an NVIDIA put in the calculator and checks the vol shown against the engine. The worst gap is 1.0e-12.
- The implied vols correlate 0.73 to 0.98 with the ones Yahoo reports. The median absolute gap is 1.6 to 3.1 vol points. Yahoo's figures use its own rate, dividend and price conventions, so the two are not expected to match exactly.

## Limits

- The snapshot was downloaded on a Sunday, so quotes are Friday's close. Mids from the close can be stale for illiquid strikes; the spread filter removes the worst. One snapshot shows how risk is priced today, not how the surface moves.
- US options are American. The puts here are out of the money, where the early-exercise premium is small, and they are treated as European. Deep in-the-money options are not used.
- JPMorgan has only 8 usable expiries and 144 quotes after filtering, so its surface is coarser.
- The earnings step is read off the term structure, not matched to announced dates.
- This is a description of market prices, not investment advice.

## Run it

```bash
pip install -r requirements.txt
python src/fetch.py              # option chains and rates into data/raw (not committed; about 1-2 minutes)
python src/run.py                # IVs, SVI fits, metrics, charts, app (a few minutes); --cached reuses outputs/surfaces.json
python -m pytest -q tests
python -m playwright install chromium && node tests/parity_test.js
python src/video.py              # optional: outputs/demo.mp4 (needs ffmpeg)
```

The interactive app is `outputs/vol_surface.html`, a single file that you open in a browser. It lets you:

- choose a ticker;
- rotate the surface;
- read skew and term-structure slices;
- use the calculator, which gives the surface vol and model price for any strike and expiry, or turns a price back into an implied vol.

| Path | What it holds |
|---|---|
| `src/fetch.py` | yfinance download of chains, spots, dividends and Treasury yields |
| `src/vol.py` | Black-76, implied vol by bisection, raw SVI, butterfly function, surface interpolation |
| `src/build.py` | Filters, put-call-parity forwards, IV inversion, SVI fits, calendar check |
| `src/run.py` | Pipeline, metrics and app build |
| `src/charts.py` | Plotly charts (PNG and HTML in `outputs/charts`) |
| `app/engine.js`, `app/index.html` | JavaScript twin of `vol.py` and the app page |
| `outputs/` | Metrics, fitted surfaces, app, charts, demo video |

## Development process and use of AI

I built this with Claude (Anthropic) as a pair programmer. I chose the question and the tickers, and ran the data download on my own machine. Claude helped write:

- the IV inversion and SVI fitting;
- the JavaScript twin and the parity tests;
- the charts and the demo video.

Several choices came from checking the output rather than assuming:

- **Calendar check.** On a wide strike grid it flagged 27 pairs, mostly in extrapolated wings. It is now reported both within quoted strikes and on the wide grid.
- **Inverted term structure.** It is defined with a 1-point threshold so that SPY's flat curve does not count.
- **Round-trip test.** It skips deep in-the-money cases, where the price carries no information about volatility.

## Sources

- Option chains, spot prices, dividend yields and Treasury yields (^IRX, ^FVX, ^TNX): Yahoo Finance via yfinance, https://github.com/ranaroussi/yfinance
- Black, F. (1976). The pricing of commodity contracts. Journal of Financial Economics 3(1-2).
- Gatheral, J. (2004). A parsimonious arbitrage-free implied volatility parameterization with application to the valuation of volatility derivatives. Global Derivatives and Risk Management, Madrid.
- Gatheral, J. and Jacquier, A. (2014). Arbitrage-free SVI volatility surfaces. Quantitative Finance 14(1).
- Durrleman, V. (2005). From implied to spot volatilities. PhD thesis, Princeton University.
- Bollen, N. and Whaley, R. (2004). Does net buying pressure affect the shape of implied volatility functions? Journal of Finance 59(2).
