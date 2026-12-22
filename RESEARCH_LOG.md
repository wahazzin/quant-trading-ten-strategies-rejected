# Research Log

Permanent record of every signal/factor test run in this project, in order,
with the key statistics and final verdict for each. **Read this before
proposing any new backtest.** If a configuration below is already tested
and rejected, do not re-test it without a genuinely new hypothesis, a
different universe/asset class, or materially different data — and never
treat the sealed 2019+ holdout on `data/yf_universe.parquet` as fresh data
for a new test on that same universe; it has been spent (see Test 8).

Project layout after reorganization:
- `research/data_fetch/` — data acquisition scripts (IBKR + yfinance)
- `research/signal_tests/` — short-horizon signal tests, 13/36-stock universes
- `research/factor_tests/` — long-horizon factor tests, 2,500-ticker universe
- `ops/` — live trading / account operations scripts
- `bot/` — the trading package (broker client, journal, risk manager)

## Data infrastructure notes

- **IBKR (paper account)**: source for the original 13-stock and 36-stock
  universes (`verify_universe.py`, `expand_universe.py`, `fetch_history.py`,
  `fetch_spy.py`).
- **Massive Market Data / Polygon API**: never obtained. No key was found in
  `.env`, environment variables, or any config file; the task was stopped
  and handed back rather than guessed at. Not pursued further after the
  project moved to free bulk data instead.
- **Stooq bulk downloads**: no longer freely accessible. `stooq.com/db/h/`
  (and even the per-ticker `/q/d/l/` CSV endpoint) now gate every request
  behind a client-side proof-of-work bot challenge, and the historical
  direct file URL (`static.stooq.com/db/h/d_us_txt.zip`) returns
  `401 Unauthorized` requiring credentials we don't have. Do not retry
  without new Stooq credentials — solving the challenge programmatically
  was deliberately not attempted (it exists specifically to block this).
- **yfinance**: adopted as the free, no-API-key data source for the
  large-universe factor tests. Rate limiting is cumulative over a session
  and gets progressively worse past roughly ~2,500 tickers in one run;
  a full 5,494-ticker attempt lost 837 tickers to `YFRateLimitError` in
  later chunks. Kept subsequent runs to ≤2,500 tickers with batching
  (50-500/batch), inter-batch sleeps, and one retry pass — this fetched
  cleanly with ~94% success and no throttling.

## Universe evolution

13 stocks (IBKR-verified, `verify_universe.py`) → 36 stocks (`expand_universe.py`,
2.8x expansion via mechanical filters, not the hoped-for 8x due to filter
attrition) → 600-ticker yfinance pilot (`fetch_yf_universe.py`) → **2,500-ticker
yfinance sample** (final universe used for all factor tests, `data/yf_universe.parquet`).

---

## Test 1 — SMA 20/50 crossover — **REJECTED**
- Script: `backtest_sma.py` (single stock F), `backtest_universe.py` (13 stocks)
- Monkey test (500-2000 simulated random traders, matched trade count/holding length): **44.2% average monkey-beat** across the 13-stock universe — worse than a coin flip.
- Verdict: no edge, indistinguishable from noise. Rejected.

## Test 2 — RSI(14) mean-reversion (oversold 30 / exit 55 / max hold 20d) — **REJECTED**
- Scripts: `backtest_rsi.py`, `validate_rsi.py`
- Universe: 13 stocks (IBKR)
- Initial monkey test looked promising: 63.4% avg monkey-beat, 7/13 stocks beat >60% of monkeys.
- Validation exposed it as noise: pooled t-stat on 71 trades = **0.344** (95% bootstrap CI
  **[-1.93%, +2.80%]**, includes zero); parameter-stability grid inconclusive (17/27 combos >55% but no clear signal); portfolio Sharpe **0.134**, max drawdown -7.95%.
- Verdict: statistically indistinguishable from zero once tested honestly. Rejected.

## Test 3 — IC diagnostic scan (8 signals × 4 horizons) — **DIAGNOSTIC** (led to Test 4)
- Script: `ic_analysis.py`
- Universe: 13 stocks
- Found a strong, consistent short-term reversal signal: RSI14, z-scores (MA20/MA50), momentum, and 5-day return all negative and significant (e.g. `Zscore_MA50` 1-day t=**-7.01**). 15/32 signal×horizon combos exceeded |t|>3.
- Verdict: real statistical pattern detected, but this was a diagnostic scan on raw daily observations, not a cost-aware, tradeable strategy test. Motivated Test 4.

## Test 4 — Quantile test: 20-day z-score reversal — **SPLIT VERDICT** (led to Test 5)
- Script: `quantile_test.py`
- Universe: 13 stocks
- Analysis A (pooled time-series quintile spread, Q1 minus Q5): survives 0.2% round-trip cost at 5/10/20-day horizons.
- Analysis B (cross-sectional, market-neutral long/short — the methodologically correct formulation given correlated stocks): **fails gross at every rebalance frequency** (Sharpe 0.04 to -0.46).
- Verdict: the divergence between A and B suggested the apparent edge in A was a market-timing artifact, not genuine stock-specific reversal. Motivated Test 5.

## Test 5 — Beta decomposition — **REJECTED** (confirmed market-timing artifact)
- Script: `beta_test.py`
- Universe: 13 stocks + SPY (IBKR)
- Concentration test: forward 10-day returns rise monotonically with the number of simultaneously-oversold stocks (-0.66% at 1-3 stocks oversold, up to +4.62% at 10+) — the signature of market-wide dip-buying, not stock selection.
- Long-only Q1 strategy vs SPY vs equal-weighted universe: **4.0% vs 47.6% vs 11.2%** total return — badly underperforms both benchmarks.
- Alpha regression: beta **1.035**, annualized alpha **-14.96%**, t=**-1.17**.
- Verdict: the entire "reversal edge" from Tests 3-4 was market beta exposure, not alpha. Rejected.

## Test 6 — Scale test: expanded universe (13→36 stocks) market-neutral reversal — **REJECTED** (confirmed at scale)
- Script: `scale_test.py` (+ `expand_universe.py` for the universe expansion)
- Universe: 36 stocks (2.8x expansion; 91/126 candidates failed mechanical price/ADV/history filters — an honest result, not a shortfall in effort)
- Decile long/short (bottom/top decile by 20-day z-score) at 1/5/10/20-day rebalance: **all |t-stat| < 0.4**, unprofitable gross at every frequency (total returns -23% to -83% over the practice window).
- Verdict: sample size was **not** the binding constraint — the null result held (if anything strengthened) at 2.8x scale. This closed out all short-horizon price-reversal testing on the IBKR-sourced 13/36-stock universe.

## Test 7 — Momentum 12-1 — **REJECTED** (beta, not alpha)
- Script: `factor_test.py`
- Universe: 600-ticker yfinance pilot (decile ~9.3 stocks — too small to trust), then 2,500-ticker yfinance sample (decile ~38 stocks), 2006-01 to 2018-10/12 practice window
- Long/short dollar-neutral: fails at both scales (t=-0.33 pilot, t=-0.44 at scale).
- Long-only decile: looks fine gross (+175.6% over the practice window) but underperforms both the equal-weighted universe and SPY on Sharpe.
- Alpha regression: beta **1.174**, annualized alpha **0.56%**, t=**0.13** — not remotely significant.
- Verdict: the long-only momentum decile's apparent outperformance is just elevated beta exposure. Rejected. **Not re-tested in the holdout** (already rejected pre-holdout, per pre-registration — do not spend holdout data on this).

## Test 8 — Low-volatility long-only — **PASSED practice window → DISAPPEARED in holdout (FINAL)**

**Practice window** (`factor_test.py`, 2008-01 to 2018-10, 2,500-ticker universe, ~38 stocks/decile):
- Long/short dollar-neutral: fails (t=-0.92) — volatility drag from a noisy (~9% monthly std) spread series masks a genuine long-only effect.
- Long-only decile: beta **0.662**, annualized alpha **+4.23%**, t=**2.47**, R²=0.78, net-of-0.2% Sharpe **0.88** vs SPY Sharpe 0.64. **Passed pre-registration.**

**Robustness checks** (`robustness_test.py`, practice window only, holdout still sealed):
- Sub-period stability: alpha positive in both 2008-2012 (t=1.26) and 2013-2018 (t=1.82) halves — not individually significant (reduced sample per half), but consistent sign/magnitude, not a crisis artifact.
- Crisis exclusion (2008-09 to 2009-06 dropped): alpha **strengthens** (t=**3.18**) — confirms not crisis-dependent.
- Sector concentration: not excessive — Financial Services leads at 24.1% average weight, diversified across 12 sectors (>40% single-sector concentration flag not triggered).
- Position-count sensitivity: N=38 passes (t=2.13); **N=20 and N=10 fail** (t=1.81, 1.77) — effect weakens below the full-decile size.
- Small-account commission drag ($4,700 account, $1/order minimum): 38 stocks ≈ 4.04%/yr drag, netting 6.20%/yr (vs SPY 8.97%/yr); 20 stocks ≈ 2.50%/yr drag, netting 7.48%/yr.

**Tradeability test** (`tradeable_test.py`, quarterly rebalance, 20 stocks, practice window):
- Cut commission drag to 1.49%/yr (from 4.04%), but fully-net alpha **collapsed** (t=0.94) — signal decay over the 3-month hold outweighed the cost savings.
- DIY bot (8.33% net annualized) underperformed both SPY (9.99%) and a hypothetical zero-trading-cost min-vol ETF proxy (10.00%, Sharpe 0.88).

**HOLDOUT TEST** (`holdout_test.py`, 2019-01 to 2026-04, one-shot, sealed since the project's first fetch):
- Alpha **flipped sign**: **-5.60%/yr** (t=**-1.62**, not significant), beta rose to **0.773**, net Sharpe fell to **0.46**.
- SPY returned **16.77%/yr** (Sharpe 1.00) over the identical window — the strategy badly underperformed simply holding the index.
- **VERDICT: the effect DISAPPEARED out of sample. Rejected as a tradeable strategy. The holdout is spent — do not re-run a holdout test on this universe/window.**

---

## Test 9 — SEC 8-K event study — **REJECTED originally on cost grounds → liquid/item-5.02 subset REVERSES under corrected cost basis (see v3 below); illiquid subset and the original small-cap thesis remain dead**
- Scripts: `event_study.py` (v1, confounded), `event_study_v2.py` (corrected), `event_study_v3.py` (re-examined under Alpaca's real cost basis); data via `fetch_edgar_cik_map.py`, `fetch_edgar_8k_bulk.py`, `fetch_edgar_8k_fill_gaps.py`
- Universe: 1,807 filers, 124,419 events with usable forward-return windows, 2019-01 onward
- **v1 methodology error, caught and corrected:** abnormal return was defined as stock return minus SPY return. Our universe underperformed SPY by ~5%/yr as a baseline, so the apparent "event effect" was largely the size premium running backwards. v2 replaced the benchmark with a matched non-event control (each stock's own mean forward return from days not within 20 trading days after any of its 8-K filings), differencing out idiosyncratic drift without a market benchmark.
- v2 pooled result: only the 10-day horizon significant (mean adjusted AR **-0.171%**, t=**-2.77**) — below the 0.2% round-trip cost bar.
- Best item code: **5.02** (executive/director departures), 10d **-0.406%** (t=-3.14), 20d **-0.412%** (t=-2.25) — clears the cost bar on paper.
- **Economic reality check at account size (2026-07, IBKR):** ~$470 position (50k SEK ÷ 10) → $2 commission = 0.43% + ~0.20% spread = **0.63% total cost vs 0.41% edge. Net negative before the signal even has to be real.** Would require ~200,000 SEK to become marginally economic.
- Size hypothesis **reversed**: the well-covered (high dollar-volume) half showed stronger and more persistent effects than the under-covered half — the opposite of the project's original small-cap edge thesis.
- Caveat (v2): t-statistics are inflated by event clustering (8-Ks bunch in earnings season, so overlapping 20-day windows are far from independent) and by a control-group selection issue (frequent filers have few "clean" days, so their baseline is drawn from unusually quiet periods).
- v2 verdict at the time: effects are real but too small to trade at this account size, and the clustering caveat was flagged but never corrected for. Rejected.

**v3 — re-examination under the corrected cost basis (`event_study_v3.py`, triggered SOLELY by the Alpaca cost-model correction found migrating the forward test — not by any dissatisfaction with the v2 verdict; see ROADMAP.md constraint C1):** applies the two corrections Test 14 found necessary and v2 had flagged but never applied — declustering (keep only the first 8-K per ticker in any 10-trading-day window, same window as Test 14's Check 1, not retuned here) and a liquidity split (median trailing-60-day $ volume, reusing v2's own size proxy). Same 2019-2026 evidence window as v2 — **not fresh data; no new holdout was spent, because none remained to spend.**

- **Declustering:** all items 124,419 → 79,461 events (63.9% survive); item 5.02 alone 21,606 → 14,259 (66.0% survive). Unlike Test 14's sentiment effect (which lost significance entirely once declustered, t=-4.02→-1.60), **this effect survives declustering intact.**
- **Liquidity split reverses the earlier finding's tradeability, in the OPPOSITE direction from Test 14:** the **illiquid half is not significant at any horizon**, for either item 5.02 or all items pooled (all \|t\| < 2). The **liquid half is significant at every horizon, for both scopes**:

| Scope | Horizon | n | Mean adj. AR | t-stat | vs. real 0.009% cost |
|---|---|---|---|---|---|
| All items, liquid half | 1d | 39,009 | -0.091% | -4.08 | exceeds real cost |
| All items, liquid half | 5d | 38,912 | -0.145% | -3.28 | exceeds real cost |
| All items, liquid half | 10d | 38,797 | -0.425% | -7.66 | exceeds real cost |
| All items, liquid half | 20d | 38,511 | -0.694% | -8.90 | exceeds real cost, and the old 0.63% assumption |
| Item 5.02, liquid half | 1d | 6,935 | -0.188% | -4.36 | exceeds real cost |
| Item 5.02, liquid half | 5d | 6,908 | -0.296% | -3.09 | exceeds real cost |
| Item 5.02, liquid half | 10d | 6,873 | -0.648% | -4.90 | exceeds real cost, and the old 0.63% assumption |
| Item 5.02, liquid half | 20d | 6,813 | -1.088% | -6.05 | exceeds real cost, and the old 0.63% assumption |

- **What changed and what didn't:** the original rejection had two independent legs — "too small to clear costs" and an unresolved clustering caveat. The cost leg is now moot (real cost ~0.009% vs. a ~0.4-1.1% effect — cleared by 10-100x, and the 10d/20d item-5.02 numbers even clear the *old* 0.63% assumption). The clustering leg is now resolved and the effect survives it. **But the project's original edge thesis — small/under-covered names — is now definitively dead, confirmed rather than newly discovered: the effect lives entirely in the liquid, well-covered half.** This is the opposite tradeable population from what this entire event-study branch was built to find.
- **Explicit caveats, not resolved by v3:** (1) **no fresh holdout exists for this test** — 2019-2026 was already fully spent as Test 9's one evidence window with no held-back slice, so this does not carry the same out-of-sample weight as Test 8's or Test 15's holdout results; it is a more-rigorous re-read of the same data, not a confirmation on unseen data. (2) The four horizons (1/5/10/20d) are heavily overlapping, not four independent confirmations of the same events. (3) No strategy was built and none should be inferred from this entry — per instruction, this was a correctness re-run under a corrected cost input, not a new search, and it stops here.
- **Verdict: the liquid/item-5.02 subset no longer meets the bar it was rejected on** (real cost, and now also declustering) — but it is **not validated as a live edge**, both because no holdout backs it and because a well-powered, cross-horizon-consistent effect in liquid large-cap names this strong is exactly the kind of result that deserves independent replication before being trusted, not immediate action. Recorded as a flagged, live question for this project rather than a closed one.

## Test 10 — Value (Book-to-Market) + Quality (Gross Profitability) — **REJECTED** (underpowered, not disproven)
- Scripts: `fetch_edgar_fundamentals.py`, `fundamental_test.py`
- Data: SEC EDGAR XBRL bulk `companyfacts.zip` (1.30 GB), 1,043,209 fact-rows, 1,981/2,339 companies matched, filed dates 2009-04 onward
- **Lookahead protection:** every fact carries both its fiscal `end` date and its `filed` date; a fact is only usable from its filed date onward. Annual June formation, held 12 months, monthly returns measured on the fixed portfolio.
- Practice window 2010-06 to 2018-06 — 9 annual rebalances, 102 monthly observations

| | Value (B/M) | Quality (Gross Profitability) |
|---|---|---|
| Avg stocks/decile | 20.4 ⚠️ | 13.8 ⚠️ |
| Gross annualized | 21.15% | 14.15% |
| Net 0.2% + $1/order | 20.55% | 13.73% |
| Sharpe (fully net) | 1.20 | 0.81 |
| Beta | 1.159 | 0.979 |
| Annualized alpha | **+5.55%** | +1.94% |
| t-stat on alpha | **1.52** | 0.39 |

- Quality: rejected outright — t=0.39, and the long decile (14.15%) underperformed the equal-weighted universe (16.55%).
- Value: alpha is economically meaningful but misses the pre-registered t>2 bar. **Power analysis: detecting a ~5.5% alpha at this noise level requires ~192 monthly observations (~16 years). We have 102**, because XBRL tagging only phased in ~2009–2011. This is a hard data ceiling, not a fixable effort problem.
- Both deciles fall below the 25-stock trust threshold set in advance for this run.
- Verdict: rejected per pre-registration. Value is **unresolvable with available data** rather than disproven — the threshold was not loosened after seeing the result.

**Data-integrity correction (found building the Phase 6 forward test, applied retroactively):**
`us-gaap:CommonStockSharesOutstanding` is unreliable for a meaningful slice of filers — Up-C/holding-company registrants, foreign private issuers on 20-F/6-K, and redomiciled entities sometimes tag a technical share class rather than total float (e.g. SPG showed "8,000 shares" against a real ~325M-share count; several current-day top-B/M picks showed ratios in the hundreds of thousands, an impossibility for a real company). Fixed with a data-integrity floor in `value_signal`: reject any observation where shares outstanding is smaller than one day's average trading volume (implied >100%/day turnover is not economically plausible). Re-running the historical backtest with this fix barely moved the numbers — annualized alpha **+5.28% → +5.55%**, t-stat **1.46 → 1.52**, decile size 20.7 → 20.4 — so the original verdict stands; the bug happened not to contaminate the historical top-decile picks materially. It DID materially corrupt live/current-day ranking (see Phase 6 section below), which is why it was caught before being traded rather than after.

---

## Phase 6 — Forward Test (Value / Book-to-Market) — IN PROGRESS

**Start date:** 2026-07-31 — specification locked and 20 buy orders submitted same day. Markets were closed at submission time; orders were placed GTC and are resting (`PreSubmitted`), expected to fill at the next market open (2026-08-03). Inception equity and SPY baseline are captured by `ops/value_rebalance.py` only once real capital is confirmed deployed (an actual fill observed, or a pre-existing position found) — not merely on order submission — so the forward-test clock starts from real exposure, not paperwork.

**Why forward, not more backtesting:** Value (B/M) is the one unresolved candidate from Test 10 — alpha **+5.55%/yr** (post data-integrity fix below), t=**1.52**, economically meaningful but statistically underpowered (102 monthly observations vs the ~192 needed). The backtest dataset is fully spent (see Evidence-Boundary section below). Forward testing from today onward is the only remaining source of uncontaminated evidence.

**Exact specification (fixed as of today):**
- Universe: same filters as `fundamental_test.py` (price $5–100, monthly avg daily volume > 250,000, 24+ months history), applied to `data/yf_universe.parquet`'s latest available month.
- Signal: Book-to-Market = StockholdersEquity ÷ (price × CommonStockSharesOutstanding), using only fundamental facts filed by the rebalance date, with the data-integrity floor (shares outstanding ≥ one day's average volume).
- Selection: **top 20 by B/M** — a deliberate, pre-registered deviation from the backtest's ~20-stock decile, sized for this account's commission drag (Test 8: 4.04%/yr at 38 stocks vs 2.50%/yr at 20).
- Weighting: equal-weighted, ~90% of account equity invested (~10% cash buffer).
- Rebalance: annual, each June, held fixed for 12 months — identical mechanics to the backtest.
- Constraint: individual US common stocks only. PRIIPs/KID blocks ETF purchases on this account (confirmed by SPY's IBKR error 201 rejection during Phase 6 infrastructure validation) — immaterial here since Value is a stock-selection strategy, not an index proxy.

**Benchmark:** SPY total return over the identical window, tracked as a reference number via IBKR historical data (`ops/value_report.py`) — never bought, never held, because it can't be on this account.

**Success criterion:** the portfolio beats SPY, net of all costs (0.2% + $1/order commissions), over a multi-year horizon — specifically once ~192 monthly observations accumulate (~16 years at 12 monthly readings/year), the same power threshold the backtest fell short of. Interim monthly readings before that point are informative but not conclusive, and `ops/value_report.py` reports them as such every time.

**Commitment:** this specification — universe filters, B/M definition, top-20 cut, equal-weighting, the 90% equity target, and the annual June rebalance — is fixed as of 2026-07-31 and will not be modified in response to interim results. Changing methodology after seeing forward-test performance would reintroduce exactly the data-mining risk this whole research program has spent ten backtests learning to avoid.

Scripts: `ops/value_portfolio.py` (generate target), `ops/value_rebalance.py` (execute), `ops/value_report.py` (monthly tracking, since-inception performance, running observation count).

**Operational bug found and fixed (checking fill status ahead of Test 15's holdout work): duplicate-order risk on re-run.** `value_rebalance.py` computed each order's size from `ib.positions()` only — a resting, unfilled GTC order has zero effect on positions until it fills, so re-running the script before that fill recomputed the identical diff and submitted a duplicate order on top of the one already resting. Caught via `verify_system.py`'s Check 5: **60 open orders at IBKR instead of 20** (three full duplicate batches, from three runs across markets-closed periods) — enough to commit roughly 3x the intended capital (~$10,500 against ~$4,700 equity) had they all filled. Cancelled the 40 duplicates back to one order per symbol (unfilled, fully reversible, no capital had moved). This was fixed per-script at the time; see the broker migration below for the fix applied at the root instead.

**Broker migration: IBKR → Alpaca (2026-08-02).** Three separate incidents of stale/duplicate broker orders in this project (a ghost -25 short position, 2 stale F bracket-order legs, the 60-vs-20 duplicate batch above) made clear the per-script fix pattern wasn't good enough. Two changes, made together:

1. **Moved the live forward test from IBKR to Alpaca.** Reason: a months-long forward test cannot depend on a Gateway process staying up on a local machine indefinitely; Alpaca's REST API needs no persistent connection. New client: `bot/broker/alpaca_client.py`, mirroring `IBKRClient`'s interface (`connect`, `get_net_liquidation`, `get_account_currency`, `get_position`) so `ops/value_rebalance.py` and `ops/value_report.py` ported with the same structure. IBKR settings in `bot/config.py` are now marked legacy; the resting IBKR orders from the pre-migration forward test are on a paper account and were left in place rather than urgently unwound (see Task 1 of the migration request).
2. **The reconciliation fix, applied once, at the root:** `bot/broker/reconcile.py` — a single function every order-placing script now calls. `reconcile(symbols, target, current_positions, pending_orders)` computes `target - (position + pending)` per symbol and returns only the nonzero net differences; `execute_plan()` prints the plan and either submits it or, with `dry_run=True`, stops after printing. `value_rebalance.py` no longer computes a buy/sell diff on its own anywhere. Verified with `--dry-run` before the real run, then a real run: 20 orders placed cleanly, confirmed via a direct query of Alpaca's open orders (exactly 20, one per symbol, no duplicates).

**Real cost structure (replaces the $1/order IBKR assumption used in every cost model in this project so far):** Alpaca is commission-free for US equities. Only regulatory pass-throughs apply — SEC fee (sells only, ~$20.60 per $1,000,000 principal), FINRA TAF (sells only, ~$0.000195/share), and a small CAT fee on both legs, each rounded up to the nearest cent. Confirmed both from Alpaca's published fee schedule and the account's own fee history (e.g. an observed $0.04 TAF charge on a 207-share sale, matching the published per-share rate). **Round-trip cost on a ~$450 position: ≈$0.04 (~0.009%) — about 50x smaller than the ~$2.00 (~0.44%) the IBKR-era model assumed.** Full implication for Test 9 is flagged (not reopened) in `ROADMAP.md` constraint C1.

**Account-scale note:** the Alpaca paper account's equity (~$98,550) is roughly 21x the original ~$4,700 IBKR account this project's commission-drag economics were built around. The forward test's target investment was NOT rescaled to match — `value_rebalance.py` executes `data/value_portfolio_current.csv`'s already-computed share counts unchanged (~$3,500 total, ~3.6% of the Alpaca account), preserving continuity with everything already measured against the original small-account numbers. This creates a real measurement issue that was caught and fixed before it corrupted anything: `value_report.py`'s "portfolio return" was originally computed against WHOLE-ACCOUNT equity, which would have diluted the strategy's actual performance by the ~96% of the account sitting in uninvested cash. Fixed by introducing `inception_portfolio_value_usd` (capital actually deployed — real fill price × quantity, from the journal) as the return baseline, separate from whole-account equity (now tracked only as context).

**Status at migration:** 20 orders placed on Alpaca, confirmed clean (exactly 20, no duplicates). Markets were closed at submission (next open 2026-08-03 09:30 ET); all 20 are resting GTC. Inception is deferred — not yet stamped, no fill observed yet.

**Inception stamped, then corrected (2026-08-03).** After market open, `value_rebalance.py` caught the first wave of fills and stamped inception at $3,017.04 deployed capital. Two more bugs surfaced catching the remaining fills:

- **4th reconciliation incident:** several GTC orders were still only partially filled (e.g. a 4-share order filled 2-of-4). `get_open_orders()` computed pending exposure from the order's original `qty` instead of `qty - filled_qty`, so a partially-filled position looked double-counted — position=2 AND pending=4 against a target of 4 — and the diff math tried to **SELL** 2 shares out of a position the target wanted held, for 5 symbols. Caught only by Alpaca's own wash-trade protection (error 40310000), not by anything in this project. Fixed at the root this time: `bot/broker/reconcile.py` now owns the pending-quantity computation itself (`pending_quantity()`, covered by `tests/test_reconcile.py`) instead of trusting each broker client to get it right, and gained a second, independent layer — `check_trade_safety()` — that hard-refuses any computed trade that would sell into a target-held position or exceed 2x the intended size, regardless of what produced the bad number. 17 unit tests added covering both layers (no position + no orders, partial fill, over-target, exact-target, plus the incident's exact shape and an oversized-order case).
- **Catch-up logic gap:** the fill-journaling catch-up loop only checked *closed* orders, but a partially-filled order stays *open* in Alpaca's API — so 5 of 6 initial fills went unjournaled the first time. Fixed by also checking still-open orders and journaling only the incremental new quantity.
- **Baseline fired mid-fill:** once all 20 positions were confirmed fully filled (all fills completed within a ~5-minute window after market open), the frozen $3,017.04 baseline was found to understate what had actually been deployed by the time the last order cleared ($3,549.17, the true full cost basis) — inflating the same-day return figure to a nonsensical +16.94% purely from capital arriving after the snapshot, not price movement. Corrected once, same day, before any monthly observation existed to be contaminated by it: **inception restamped at $3,549.17 deployed capital, SPY reference 756.08, 2026-08-03.** Day-zero return after correction: -0.64% vs SPY +0.00%, consistent with the individual holdings' P&L.
- **Status:** all 20 positions confirmed fully filled, matching `data/value_portfolio_current.csv`'s target share counts exactly. No orders resting, no safety-check warnings.

**5th reconciliation incident: duplicate exposure across two brokers (2026-08-03), and IBKR fully decommissioned in response.** The 20 GTC value-portfolio orders placed at IBKR *before* the Alpaca migration (2026-08-02) were deliberately left resting rather than cancelled — Gateway was down at the time, the account is a paper account, and leaving them seemed harmless (see the migration request above: "Skip Task 1 (IBKR cleanup) this round"). They filled on 2026-08-03, the same day the identical 20-stock portfolio filled on Alpaca — meaning this project briefly held **real duplicate exposure to the same strategy at two separate brokers simultaneously**, un-netted and unreconciled against each other, because `reconcile.py`'s pre-flight check (incidents #3 and #4 above) only ever looks at *one* broker's positions and orders. A broker-scoped reconciliation function cannot catch cross-broker duplication by construction — it was never designed to.

- **Root cause:** not a code bug this time — a deliberate, reasoned decision (skip an inconvenient cleanup step because the risk looked contained) that didn't hold up once the "harmless" resting orders actually filled. The common thread across all five incidents in this project is the same: something left in an uncertain or resting state, assumed inert, that later turned out not to be.
- **Fix, two parts:**
  1. **Full IBKR close-out** (`ops/legacy_ibkr/close_out.py`): cancelled all open orders (none were resting), then flattened all 13 IBKR positions that hadn't already been closed by prior partial cleanup. 12 of 13 filled within seconds; the 13th (TEN) sat "Submitted" for 30+ seconds because nothing had requested a market-data subscription for it yet on the paper matching engine — pulling one manually filled it within 5 seconds. Fixed in the script itself (request market data for every symbol before submitting its flatten order) so this doesn't require a manual nudge next time. **Final verification: 0 positions, 0 open orders.** IBKR is now fully flat and decommissioned for this project.
  2. **`bot/broker/guard.py`, a structural guard against this class of failure recurring:** every order-placing or broker-connecting script now calls `require_broker(name)` with the ONE broker it is written for, checked against `ACTIVE_BROKER` in `.env` (set to `alpaca`, permanently, going forward). A script written for a broker that doesn't match refuses to run with a loud, explicit message rather than silently executing against the wrong account. All 13 remaining IBKR-dependent scripts (`main.py`, `cleanup.py`, `flatten.py`, `daily_snapshot.py`, `weekly_report.py`, `reset_risk_baseline.py`, `verify_system.py`, `audit.py`, `benchmark_buy.py`, `fetch_history.py`, `fetch_spy.py`, `verify_universe.py`, `expand_universe.py`) moved to `ops/legacy_ibkr/` alongside `close_out.py`, each guarded the same way (see `ops/legacy_ibkr/README.md`). Confirmed by repo-wide grep: no script outside that folder imports `bot/broker/ibkr_client.py` or `ib_async`.
- **This is the fifth broker-state reconciliation incident in this project** (ghost -25 short; stale F bracket legs; 60-vs-20 duplicate IBKR orders; the Alpaca partial-fill/pending-quantity bug above; this cross-broker duplication). The first four were all fixed by making reconciliation *within* a broker more correct. This one is different in kind — no amount of single-broker reconciliation logic could have caught it — so the fix is structural rather than mathematical: there is now exactly one broker this project's code is permitted to talk to at a time, enforced at the point every script starts, not inferred from behavior. That is intended to close this entire class of failure permanently, not just this instance of it.

---

## Phase 6b — Forward Test 2: 8-K liquid-name event effect — PRE-REGISTERED, IN PROGRESS

**This entry is written before `data/event_forward_log.parquet` holds a single row.** Nothing below was adjusted after seeing any result, because no result exists yet.

**Start date:** 2026-08-03 — the date `ops/event_monitor.py` first ran and fixed this value into `data/event_monitor_state.json`. This date is written by the script itself on first run and never moves; only filings dated on or after it are ever logged, no matter what a company's SEC API response happens to include.

**Why forward, not more backtesting:** Test 9's v3 re-examination (see above) found a real, cost-clearing effect — negative abnormal returns following 8-K filings in liquid, well-covered large-cap names, surviving declustering, at every horizon (1/5/10/20d), for both item 5.02 and all-items-pooled. But 2019–2026 is fully spent as this test's only evidence window, with no held-back slice: there is no way to validate it on data the designer hasn't already seen. Forward testing on filings that haven't happened yet is the only path left — the same logic that put the value portfolio and volatility-targeting candidates into live forward tests.

**Universe (fixed, rebuilt monthly on a schedule, not on demand):** the 200 most liquid US stocks by trailing 60-day median dollar volume ($ = close × volume), computed from `data/yf_universe.parquet` and cached in `data/event_monitor_universe.csv`. This universe is deliberately the liquid population itself — v3's split (illiquid half not significant anywhere, liquid half significant everywhere) is why this monitor restricts to the top 200 by liquidity from the start, rather than tracking a broad universe and splitting after the fact.

**Data collected (log only — nothing is traded):** for every 8-K filed by a universe member, `ops/event_monitor.py` records the ticker, filing date, item code(s), the filer's trailing dollar-volume rank at filing time, and — as those dates arrive — the 1/5/10/20 trading-day forward return from the first open after filing (open[entry+h]/open[entry]-1, computed from live Alpaca daily bars, matching `event_study_v2.py`/`v3.py`'s entry convention exactly for comparability).

**Specific prediction (matching the in-sample v3 finding, not re-derived):** negative abnormal returns following 8-K filings in this universe, magnitude roughly **-0.09% to -1.09%** depending on horizon (1d smallest, 20d largest) and item scope (5.02 stronger than all-items pooled) — same direction and same rough order of magnitude v3 found on the sealed 2019-2026 window.

**Success criterion (binding, fixed in advance):** analysis will decluster the accumulated log first (keep only the first 8-K per ticker in any 10-trading-day window, same window as Test 14's Check 1 and v3 — not retuned here), then evaluate the all-items-pooled 10-day horizon (v3's most robust single horizon: t=-7.66 all-items, t=-4.90 item 5.02) once **at least 100 declustered events** have accumulated:
- **SURVIVED:** mean abnormal return is negative with **t < -2**, magnitude within the same order of magnitude as v3 (roughly -0.1% to -1.1%) → forward-confirmed, genuine finding.
- **FAILED TO REPLICATE:** at that same 100-event threshold, **\|t\| ≤ 2 or the sign is positive** → v3's finding did not survive out-of-sample replication, joining Test 14's 1-day sentiment effect and Test 15's volatility targeting as an in-sample/practice-window result that did not hold up. Logged and stopped, not re-tuned.
- **No conclusion before 100 declustered events accumulate** — interim readings are informational only, exactly like the value portfolio's monthly observation count before ~192.

**Commitment:** this specification — universe definition, the 10-trading-day decluster window, the 100-event threshold, the 10-day horizon as the primary read, and the t>2 bar — is fixed as of 2026-08-03 and will not be modified in response to incoming filings or interim readings. Changing any of it after seeing partial results would reintroduce exactly the data-mining risk this research program exists to avoid.

Script: `ops/event_monitor.py` (daily, log-only — universe rebuild, EDGAR fetch, forward-return backfill). Log: `data/event_forward_log.parquet`.

**Migration off Windows Task Scheduler + a real data-quality bug found in the process (2026-09).** `event_monitor.py` was running via a local Windows Scheduled Task ("Interactive only," stops on battery) — the exact same PC-dependency problem the CAPM2 scripts had before their own GitHub Actions migration. Fixing it here surfaced two real, disclosed changes:

1. **Universe source changed from a static local file to live Alpaca data.** The monthly universe rebuild previously read `data/yf_universe.parquet` — a ~197MB file deliberately not committed to git (`README.md`: "Price data is not committed"). That made the script depend on one specific machine having that exact file, which cannot work on GitHub's ephemeral runners. `bot/broker/alpaca_client.py` gained `get_active_us_equities()` (all active, tradable, non-OTC US equity assets) and `get_multi_daily_bars()` (batched multi-symbol bars, ~25-30 requests instead of thousands one at a time) to rebuild the same ranking — top 200 by trailing 60-day median dollar volume — from a live, market-wide source instead. **Same metric, same universe size; only the underlying price-data source changed.** Logged transparently here, same framing as the IBKR-to-Alpaca broker migration: an infrastructure fix, not a change to the pre-registered hypothesis. One known, minor, disclosed imperfection: Alpaca's `us_equity` asset class includes a small number of ETFs (SPY, QQQ, LQD, IWM, SMH observed in the first live rebuild) that structurally can never file an 8-K, costing a handful of the 200 ranking slots to tickers that will never contribute an event — not fixed yet, tracked here rather than silently ignored.

2. **`data/cik_map.csv` was a stale, unrelated 2,339-row file — rebuilt from SEC's own official mapping.** Running the new live universe (real mega-caps like AAPL, MSFT, NVDA, AMZN, TSLA, GOOGL now correctly ranked at the top) exposed that the CIK map in use **did not contain any of those tickers**, matching only 42/200 (21%) of the universe to a CIK. Inspecting the file directly: its sample rows are small SPAC shell companies ("Artius II Acquisition Inc.", "Abony Acquisition Corp.") — an orphaned artifact from some other, narrower purpose, never validated against this monitor's actual "200 most liquid stocks" use case. Same category of stale data-directory artifact `WINS.md` already documented once (the 46 unverified per-ticker CSVs). **Fixed with `research/data_fetch/build_cik_map.py`**, which rebuilds `data/cik_map.csv` from SEC's own canonical `company_tickers.json` (~10,400 entries, covering essentially every SEC-registered US company). Re-running with the corrected map: **160/200 matched (80%)** — the residual 40 unmatched are consistent with real structural non-matches (ETFs with no CIK-based 8-K filer status; foreign filers like TSM using 20-F/6-K instead of 8-K), not a data gap. This is a data-quality bug fix, found and corrected before it silently starved this forward test of ~4/5 of its intended universe for its entire run — not a change to any pre-registered rule.

**State files now persisted across runs via git, not local disk.** `data/event_monitor_state.json` (the fixed 2026-08-03 start date — verified unchanged through this migration), `data/event_monitor_universe.csv`, `data/event_forward_log.parquet`, and the corrected `data/cik_map.csv` are now committed to the repo (previously excluded by a blanket `data/*` gitignore rule) and the daily GitHub Actions workflow commits any updates back automatically — necessary because GitHub Actions containers are destroyed after every run and would otherwise lose all accumulated state daily.


---

## Phase 6c — Forward Test 3: the legacy CAPM accounts — PRE-REGISTERED, IN PROGRESS

**This entry is written before `data/capm_forward_log.parquet` holds a single row.** Nothing below was adjusted after seeing any result.

**Start date:** 2026-08-03 — the same day the value-portfolio inception baseline was corrected and the 8-K monitor's start date was fixed (see Phase 6 and Phase 6b above). `ops/capm_monitor.py` writes this exact baseline into `data/capm_forward_state.json` on its first run and never changes it.

**What's being tracked:** two portfolios that already exist as live Alpaca paper positions, from Test 11 and Test 12 (see below), held as-is with **no rebalancing, ever** — this measures whether the already-chosen positions persist or mean-revert relative to SPY, not an active strategy:
- **US CAPM** (Test 11 retest): NVDA, AVGO, LLY, WMT, XOM, GOOGL
- **Swedish CAPM** (Test 12 retest, CAPM-weighted variant): SPOT, ERIC, AZN, ALV, OTLY — entered 2026-02-12 at SPY≈677.67

**Baseline, as of 2026-08-03:**

| | Cost basis | Market value | Return since entry |
|---|---|---|---|
| US CAPM | $101,545.21 | $111,007.50 | +9.32% |
| Swedish CAPM | $100,076.79 | $106,139.14 | +6.06% |
| SPY (reference, not held) | — | $750.84 | — |

**Why forward, not more backtesting:** Test 11 and Test 12 both found a positive but statistically insignificant edge over SPY (t=1.56 and t=0.56/0.37) — the same "positive point estimate, not significant" pattern as Fugazzi and the pooled sentiment IC scan. These two portfolios are already live, already holding, and cost nothing extra to track — the live benchmark check logged above (Phase 6, Test 12 cross-reference) is the first real data point, and formalizing it as a pre-registered forward test is strictly better than leaving it as an unregistered one-off.

**Hypothesis under test:** concentrated CAPM/beta-weighted stock selection outperforms SPY.

**Success criterion (binding, fixed in advance):** at the 12-month mark (2026-08-03 → 2027-08-03), **both portfolios' total return since the 2026-08-03 baseline must exceed SPY's total return over the identical window.** Both, not either — a single portfolio beating SPY while the other doesn't is a failure of the hypothesis as stated, not a partial win. No conclusion is drawn before the 12-month mark; `ops/capm_monitor.py` reports interim readings as informational only, same convention as the value portfolio's ~192-observation threshold and the 8-K monitor's 100-event threshold.

**Explicit starting-position caveat:** both portfolios are **currently behind SPY** at this forward test's inception — US CAPM's own since-entry return (+9.32%) already trails what SPY did over the same original holding period (not shown here, since that period differs per portfolio), and the live check above showed the Swedish portfolio underperforming SPY by 4.74pp over its actual Feb–Aug holding window. Starting behind is not adjusted for or handicapped against — the 12-month forward window measures total return from here, on an even footing with SPY, with no credit given or taken for what happened before 2026-08-03.

**Commitment:** the two ticker lists, the no-rebalancing rule, the 12-month window, and the "both must beat SPY" criterion are fixed as of 2026-08-03 and will not be modified in response to interim readings.

Script: `ops/capm_monitor.py` (log only — no orders, no position changes). Log: `data/capm_forward_log.parquet`. Uses separate Alpaca paper-account credentials from the value portfolio (`CAPM_US_KEY_ID`/`CAPM_US_SECRET_KEY`, `CAPM_SE_KEY_ID`/`CAPM_SE_SECRET_KEY`) — the script fails loudly, naming exactly which are missing, if either pair isn't in `.env`.

---

## Test 11 — Fugazzi retest (prior CAPM/Jensen's-alpha stock-picking exercise) — **REJECTED** (positive but not significant; ~20% hindsight-driven)
- Script: `fugazzi_retest.py`
- Fixed a bug in 3 of 4 original scripts: they tested on the 2021–2023 TRAINING window by mistake (START_DATE bug), not the intended 2024–2025 walk-forward window. SPY, which the original project never benchmarked against, is added here.
- Original portfolio: NVDA, AVGO, LLY, XOM, WMT, GOOGL, fixed weights [0.19, 0.205, 0.276, 0.211, 0.019, 0.10] — chosen with hindsight through 2025, not just through the training window.
- **Test 1 (original, OOS 2024–2025):** total return **+146.09%**, annualized **+49.60%**, Sharpe 1.71, max DD -24.96%.
- **Test 2 (SPY, same window):** total **+48.95%**, annualized **+21.42%**, Sharpe 1.31. Alpha regression: beta **1.393**, annualized alpha **+19.76%**, R²=0.622, **t=1.56** — positive but not significant.
- **Test 3 (honest reselection):** Jensen's alpha computed per stock using ONLY 2021–2023 data (beta from 2-year weekly returns vs ^GSPC, risk_free=0.045, market_ret=0.10), top 6 picked as of end-2023: NVDA, LLY, XOM, AVGO, CVX, AMD (4/6 overlap with the original). Equal-weighted: total **+116.23%**, annualized **+43.32%**, Sharpe 1.45. **Hindsight advantage: +29.86pp total return, +0.26 Sharpe** — roughly a fifth of the original's apparent edge came from picking winners after already knowing they'd won.
- **Test 4 (equal-weight all 30, no-skill baseline):** total **+68.24%**, annualized **+27.61%**, Sharpe 1.66. Both the original portfolio and the honest reselection beat this baseline too, so concentration wasn't the whole story.
- Verdict: directionally positive vs SPY but alpha not statistically significant (t=1.56); a real, quantifiable slice of the apparent edge was lookahead-driven. Rejected as a demonstrated-skill claim.

## Test 12 — Swedish CAPM retest (SPOT, ERIC, AZN, ALV, OTLY) — **REJECTED**
- Script: `swedish_retest.py`
- Same conventions as Test 11 (daily returns, no rebalancing, 2024–2025 OOS window).
- **(a) Equal-weighted:** total **+55.07%**, annualized **+24.59%**, Sharpe 1.11. Alpha regression vs SPY: beta 0.817, alpha **+7.09%**, **t=0.56**.
- **(b) CAPM-weighted** (pre-test 2-year weekly beta vs ^GSPC, expected_return = 0.045 + beta×0.055, weight = expected_return / Σexpected_return, computed only from 2022–2023 data): total **+51.03%**, annualized **+23.85%**, Sharpe 0.96. Alpha: beta 0.864, alpha **+5.34%**, **t=0.37**. Weights: SPOT 22.9%, ERIC 18.1%, AZN 12.1%, ALV 17.5%, **OTLY 29.3%** — the highest weight went to OTLY purely because of its high pre-test beta (2.31), despite OTLY then losing **56%** of its value in the test window from a confirmed-real (not split-artifact) decline.
- **(c) SPY:** total +48.95%, annualized +21.42%, Sharpe 1.31.
- Verdict: neither variant clears significance (t=0.56, t=0.37) — the modest edge over SPY is noise-level. Rejected.

**Live paper-account benchmark check (2026-08-04):** the CAPM-weighted portfolio from (b) above (SPOT, ERIC, AZN, ALV, OTLY) has been running as a live paper position since 2026-02-12 and was benchmarked against SPY for the first time today, over that identical window:

| | CAPM portfolio | SPY |
|---|---|---|
| Start value | $100,076.79 | 677.67 |
| End value | $106,139.14 | 750.84 |
| Return | **+6.06%** | **+10.80%** |

**Underperformed SPY by 4.74 percentage points**, while holding five concentrated single-stock positions, three of which lost money. **OTLY (+34.22%) accounted for the entire positive contribution** — without it, the portfolio would have been flat-to-negative — and nearly all of that gain landed in a ~2-week spike in late July 2026, months after the bot last traded and with no connection to anything this project's signal ever measured.

This directly cross-references (b)'s own finding above: OTLY received the CAPM formula's *largest* allocation (29.3%) specifically **because** of its highest pre-test beta (2.31) — the formula rewards volatility, not quality — and had *lost* 55.93% over the 2024–2025 test window before this live check ever started. The same stock, the same formula-driven overweight, the same beta property now shows up on the other side: a high-beta name that cratered in-sample and then spiked hard enough out-of-sample to be the paper account's only source of return. **No evidence of strategy edge in either direction — this is amplification, not skill**, exactly consistent with (a)/(b)'s original t=0.56/t=0.37 null result. Recorded as confirmation, not a new finding: a high-beta, CAPM-weighted concentrated portfolio behaves like a leveraged bet on whichever single name the formula happened to overweight, for better or worse, in both the original backtest and now this live account.

## Test 13 — FinBERT sentiment IC scan (pooled, average-effect diagnostic) — **REJECTED** (clean null)
- Scripts: `check_alpaca_news_api.py` (coverage/rate-limit check), `sentiment_test.py`
- Universe: the 11 tickers from Tests 11–12 (6 US + 5 Swedish ADRs), 2021–2025, 40,209 unique Alpaca articles, every headline scored with FinBERT (`ProsusAI/finbert`, CPU).
- Article volume heavily skewed toward GOOGL (22,028) and NVDA (14,755) vs. the Swedish names (375–2,633) — a limitation that directly motivated Test 14's wider universe.
- IC analysis (Spearman, `ic_analysis.py`'s methodology): sentiment vs forward returns at 1/5/10/20 trading days, both a cross-stock t-test (11 independent per-stock ICs) and a pooled t-test.

| Horizon | Cross-stock mean IC | Cross-stock t | Pooled IC | Pooled t |
|---|---|---|---|---|
| 1d | +0.002 | 0.11 | -0.000 | -0.03 |
| 5d | -0.005 | -0.27 | -0.010 | -0.92 |
| 10d | -0.007 | -0.45 | -0.005 | -0.45 |
| 20d | -0.001 | -0.07 | -0.012 | -1.14 |

- Verdict: zero of 4 horizons clear |t|>2 on either measure — a flat null, not a close call. No detectable AVERAGE relationship between news sentiment and forward returns. Rejected.

## Test 14 — Conditional shock-day sentiment test — **REJECTED** (attention effect found but not sentiment-specific; the one sentiment-direction result failed independence/liquidity robustness checks)
- Scripts: `fetch_alpaca_news_wide.py`, `sentiment_shock_test.py`
- **Motivation:** Test 13 measured the AVERAGE effect across every day and came back null — but pooling dilutes toward zero any effect concentrated in rare high-impact events, by construction. This asks the conditional question Test 13's design cannot answer: does sentiment predict returns specifically when something significant happens?
- **Wider universe (Task 1):** 100 tickers randomly sampled (seed 42) from `data/yf_universe.parquet`, headlines+dates only, 2021 to present — 20,379 articles, 87/100 tickers with coverage, median 113 articles/ticker (far more balanced than Test 13's GOOGL/NVDA-dominated set; AMC was the max at 4,191).
- **Shock-day identification (Task 2):** a "shock day" = article count ≥ 3× that ticker's own median (over active-news days). **1,782 shock days** found across 83 tickers with a definable median (15.27% of active news-days, 0.72% of all ticker-trading-days). Only shock-day headlines were FinBERT-scored (8,848 unique; 571 reused from Test 13's cache, 8,277 freshly scored) — far cheaper than rescoring the full corpus.
- **Conditional event analysis (Task 3):** matched non-event control reused from `event_study_v2.py` — adjusted_AR = shock-day forward return − that ticker's own mean forward return on non-shock days. Terciles cut on the pooled shock-day sentiment distribution (594 events each).

| Bucket | n | 1d | 5d | 10d | 20d |
|---|---|---|---|---|---|
| Negative tercile | 594 | **-1.685%** (t=-3.94) | -1.369% (t=-1.29) | -1.024% (t=-0.56) | **-4.407%** (t=-2.52) |
| Positive tercile | 594 | +0.176% (t=0.28) | -0.196% (t=-0.19) | -0.939% (t=-0.66) | **-2.863%** (t=-3.14) |
| Neutral tercile | 594 | -0.605% (t=-1.47) | -0.518% (t=-0.60) | -0.856% (t=-0.75) | **-3.584%** (t=-2.33) |
| All pooled | 1,782 | **-0.710%** (t=-2.47) | -0.697% (t=-1.22) | -0.940% (t=-1.09) | **-3.623%** (t=-4.33) |

- **Key finding, and the important caveat:** at the 20-day horizon, ALL FOUR buckets show significant negative abnormal returns — including the POSITIVE-sentiment tercile (t=-3.14). This means the 20-day drift is not specific to bad news; it tracks unusual attention itself, regardless of whether FinBERT scored the coverage as positive, negative, or neutral. The 1-day horizon is the one place sentiment direction shows up cleanly: only the negative tercile is significant (t=-3.94), consistent with an immediate bad-news reaction that fades by day 5–10 before the (sentiment-independent) 20-day drift reappears.
- **Risk-filter test (Task 4):** for negative-sentiment shocks only, compared against each ticker's UNCONDITIONAL mean forward return (a different, simpler baseline than Task 3's non-shock-day control).

| Horizon | n | Mean diff | t-stat | vs 0.63% cost |
|---|---|---|---|---|
| 5d | 592 | -1.354% | -1.28 | not significant |
| 10d | 590 | -0.987% | -0.54 | not significant |
| 20d | 589 | **-4.296%** | **-2.46** | **exceeds 0.63% cost** |

- The 20-day negative-shock-vs-unconditional result is statistically significant and numerically large enough to clear the round-trip cost floor. **However, given Task 3's finding that the SAME 20-day negative drift also appears after positive-sentiment shocks, this result cannot be cleanly attributed to sentiment direction** — it may just be "this stock had an unusual news event," full stop, rather than "the news was bad." Treating this as a validated sentiment-based exit rule would overstate what was actually shown.
- **Sample-size honesty (Task 5):** every bucket cleared the 100-event floor (594 per tercile, 1,782 pooled) — none of the above is underpowered.
- Interim verdict: the 20-day pattern is an attention effect, not a sentiment-direction effect (see above). The 1-day horizon was the one place sentiment direction showed up cleanly (negative tercile t=-3.94, positive tercile t=0.28) — that result was carried forward to a dedicated robustness check rather than accepted at face value.

**Robustness check on the 1-day effect (five adversarial tests, script: `sentiment_shock_robustness.py`), reconstructed from cached data, no refetching/rescoring, tercile cutoffs and shock threshold held fixed throughout:**

| Check | n | Mean | t-stat | Result |
|---|---|---|---|---|
| Original (unrestricted) | 589 | -1.725% | -4.02 | baseline |
| 1. Declustered (≥10 trading days apart per ticker) | 335 | -0.769% | **-1.60** | **FAILS** |
| 2. Liquid half (60d $ volume, median split) | 266 | -0.184% | **-0.34** | **FAILS** |
| 2. Illiquid half | 298 | -2.136% | -3.49 | (survives, but untradeable) |
| 3. Ex-meme (AMC/SCHW/SE/VST/GH excluded) | 417 | -2.250% | -4.40 | survives |
| 4. Volatility-matched baseline (same ticker, same vol tercile) | 564 | -1.274% | -3.05 | survives (weaker) |

(Small ~1% drift in n/mean vs. the table above this line is a reproducibility artifact — a handful of shock days in the last few days of the fetched news window fall after the price panel's data cutoff and get excluded slightly differently by the two scripts. It doesn't change any conclusion.)

- **Check 1 (independence) is decisive on its own:** most of the original t=-3.94 significance was pseudo-replication — clustered, non-independent shock days (a company gets a burst of headlines, not one isolated article) were being counted as separate draws. Properly declustered, the effect nearly halves and loses significance (t=-1.60).
- **Check 2 (liquidity) independently confirms it isn't tradeable:** the liquid half shows essentially nothing (t=-0.34); whatever raw signal exists lives entirely in illiquid names.
- **Check 3 (meme contamination) is not the explanation** — excluding the 5 most-covered tickers *strengthens* the effect, meaning meme-stock noise was diluting it, not causing it.
- **Check 4 (volatility control)** shows a real, weaker residual effect after controlling for the fact that shock days are higher-volatility days generally (t=-4.02 → -3.05) — some of the raw effect, but not all of it, was just a volatility artifact.
- **Check 5 (implementation, using the declustered rate/size as the honest base case):** ~6.13 negative shocks/year on a 20-stock equal-weighted portfolio (the live value portfolio's size), net benefit per event **+0.14%** after the 0.63% round-trip cost, working out to **+0.04 percentage points/year at the whole-portfolio level** — negligible even setting aside that Check 1 already fails significance.
- **Final verdict: does NOT survive.** 2 of 4 adversarial checks fail outright, and one of the two failures (independence) is disqualifying by itself — a genuinely tradeable signal must be significant on correctly-counted independent observations, and this isn't. The other failure (liquidity) independently confirms it wouldn't be tradeable at real size even if it were. **Rejected — this does not reach a risk-filter layer on the live value portfolio.** No shock threshold, tercile cut, or additional horizon was altered to produce this conclusion.

## Test 15 — Volatility targeting (Moreira & Muir 2017) — **PASSED practice window → DIED in holdout (FINAL)**
- Scripts: `vol_target_test.py` (practice), `vol_target_holdout_test.py` (holdout, one-shot)
- Different in kind from Tests 1–14: times exposure to the market rather than predicting direction. Disputed in the literature — Cederburg et al. found it fails out-of-sample for most factors. Prior was low going in; the project's record was 0/14.
- Data: SPY daily history from inception (1993-01-29), fetched fresh via yfinance — the deepest history used anywhere in this project (8,433 raw rows), specifically to span multiple volatility regimes (dot-com crash, 2008 financial crisis).
- Spec (fixed, no variants): monthly rebalance at the open, exposure = 15% target vol ÷ trailing-21-day realized vol, capped [0, 1.5×], 5%/yr margin cost on the borrowed portion, 0.05% round-trip cost on the exposure change.
- Practice window 1993 through 2009-12 — **200 usable monthly observations, the largest sample of any test in this project.**

| | Vol-targeted | SPY buy&hold | Constant leverage (avg 103.6%) |
|---|---|---|---|
| Total return | 268.15% | 230.00% | 231.55% |
| Annualized | 8.13% | 7.43% | 7.46% |
| Sharpe | **0.66** | 0.54 | 0.53 |
| Max drawdown | **-39.03%** | -51.30% | -52.76% |

- Average exposure 103.6%, average monthly turnover 18.7pp — small, as expected for a monthly single-instrument strategy.
- **Sharpe(vol-targeted)/Sharpe(SPY) = 1.217; Sharpe(vol-targeted)/Sharpe(constant leverage at the same average exposure) = 1.244.** The improvement beats a same-average-leverage benchmark too, not just plain SPY — meaning it isn't just "this exposure level happened to do well," it's specifically attributable to varying exposure over time, which is the actual Moreira & Muir claim (Sharpe ratio is leverage-invariant in the textbook case; only time-varying exposure should move it).
- Max drawdown improved substantially (-39% vs -51%) — consistent with the mechanism: exposure gets cut during high-vol regimes like 2008, exactly when drawdowns are worst.
- **Alpha regression** (vol-targeted, net of costs, vs SPY, monthly): beta **0.771**, annualized alpha **+2.26%**, R²=0.820, **t=1.59** — positive, but does not clear this project's t>2 significance bar.
- Practice-window verdict at the time: the first result in fifteen tests where the Sharpe-ratio comparison held up against two separate honest baselines, but alpha t=1.59 fell short of significance — positive, not proven, same as Fugazzi and the Swedish retest.

**Pre-registered holdout decision rule (fixed before running, binding):** Sharpe ratio ≥1.15× SPY AND alpha t>2 → SURVIVED. Sharpe ratio ≥1.15× SPY but t between 1 and 2 → CONSISTENT, not proven. Sharpe ratio <1.10× SPY, or negative alpha → DEAD.

**HOLDOUT (`vol_target_holdout_test.py`, 2010-01 to 2026-07, one-shot, 196 monthly observations):**

| Metric | Practice (1993–2009) | Holdout (2010–present) |
|---|---|---|
| Total return | 268.15% | 661.72% |
| Annualized return | 8.13% | 13.24% |
| Sharpe | 0.66 | **0.95** |
| Max drawdown | -39.03% | -19.07% |
| Avg exposure | 103.6% | 114.5% |
| Alpha (annualized) | +2.26% | **+0.76%** |
| Alpha t-stat | 1.59 | **0.51** |
| Sharpe ratio vs SPY | 1.217 | **0.970** |

- SPY itself had a stronger holdout than the vol-targeted strategy on every raw metric (Sharpe 0.98 vs the strategy's 0.95) — the vol-targeted Sharpe RATIO versus SPY fell **below 1.0**, meaning the strategy no longer even matched SPY's risk-adjusted return, let alone beat it. Alpha collapsed from +2.26%/yr (t=1.59) to +0.76%/yr (t=0.51) — indistinguishable from zero.
- **Mechanical verdict per the pre-registered rule: DEAD** (Sharpe ratio 0.970 < 1.10 threshold).
- **COVID sub-period (2020-02 to 2020-06), the fastest crash in the holdout — and the clearest illustration of the failure mode:**

| Month | Exposure | Vol-targeted return | SPY return | Difference |
|---|---|---|---|---|
| 2020-02 | 123.3% | -9.69% | -7.77% | -1.92pp |
| 2020-03 | 61.7% | -10.12% | -16.35% | +6.24pp |
| 2020-04 | 16.6% | +2.48% | +15.05% | -12.57pp |
| 2020-05 | 37.1% | +2.37% | +6.42% | -4.05pp |
| 2020-06 | 67.5% | +1.61% | +2.41% | -0.80pp |

Cumulative Feb–Jun 2020: vol-targeted **-13.47%** vs SPY **-3.27%** (-10.20pp underperformance) — during exactly the period the strategy was supposed to protect against. The mechanism is visible directly in the table: exposure entered February 2020 at **123.3%** (near the 1.5× cap), because it was set from January 2020's calm, pre-crash realized vol — the 21-day monthly-rebalanced lookback structurally cannot react until the vol spike itself shows up in a month-end reading, one month late. It then overcorrected: by April, exposure was cut to **16.6%**, missing most of SPY's sharp rebound (+15.05% vs the strategy's +2.48%). Over-levered into the crash, under-levered into the recovery — the worst of both timing errors, back to back.
- **Plain-English conclusion: the effect died out of sample**, the same outcome as low-volatility (Test 8). The COVID window shows precisely why a monthly-rebalanced, 21-day-lookback implementation of this idea fails exactly when it matters most: V-shaped crashes are faster than the lookback can track, in both directions.
- **FINAL VERDICT: REJECTED.** Fifteen for fifteen. Final validation run — no iteration, no anomaly investigation, no follow-up variants were run after seeing this result, per the pre-registered instruction.

---

## Evidence-boundary status — IMPORTANT

**No untouched window remains in this dataset.** 2019+ was spent on the Test 8 low-volatility holdout, then used again as the Test 9 event-study analysis window. Pre-2019 served as the practice window for Tests 7, 8, and 10.

Beyond the data itself, the *designer* is contaminated: facts now known about 2019–2026 (SPY returned 16.77%/yr, low-volatility inverted, growth dominated value) inevitably leak into how any further test would be specified. **Any additional testing on this dataset is data-mining, regardless of how carefully the code is written.**

Resuming this research requires new data — see `ROADMAP.md` Section 8 for the two specific triggers.

---

## Bottom line

Fifteen hypothesis classes tested — SMA crossover, RSI mean-reversion, 20-day
z-score reversal (13 and 36-stock universes, both time-series and
cross-sectional formulations), momentum 12-1, low-volatility, SEC 8-K material
events, fundamental value/quality, two independent CAPM stock-picking retests
(Fugazzi, Swedish ADRs), a pooled news-sentiment IC scan, a conditional
shock-day sentiment test, and volatility targeting. **All fifteen were
rejected as a tradeable edge** — either in-sample, in a one-shot holdout
after passing every practice-window check (low-volatility, and now
volatility targeting too), on economic grounds after clearing statistical
ones (8-K events), on sample-size grounds that the available data cannot fix
(value), on significance grounds despite a positive point estimate (Fugazzi,
Swedish), as a clean null (pooled sentiment IC), as real-but-not-actually-
about-sentiment once decomposed (Test 14's 20-day pattern tracked news
attention generally, not sentiment direction), or as a significant-looking
result that failed adversarial robustness checks (Test 14's 1-day
sentiment-direction effect) or a sealed holdout (Test 15's volatility
targeting — passed every practice-window comparison, then a Sharpe ratio
that fell below 1.0 and an alpha t-stat that collapsed from 1.59 to 0.51 in
2010–present, with the COVID sub-period showing exactly why: a 21-day,
monthly-rebalanced lookback enters a V-shaped crash over-levered and exits
it under-levered, one month late in both directions).

Two of fifteen tests (low-volatility, volatility targeting) reached the same
pattern: real, statistically meaningful practice-window results that did not
survive being tested on data the designer had never seen. That recurrence is
itself the strongest finding of this entire program — it is exactly why the
holdout discipline exists, and exactly why "it worked in backtest" was never
treated as sufficient here.

No signal from this research program is validated for live trading. The
original backtest dataset (Tests 1–10) can no longer support an honest new
test on it; Tests 11–15 used independent, freshly-sourced data (fresh
per-ticker yfinance pulls, Alpaca news, SPY history from 1993) specifically
to keep generating uncontaminated evidence after that boundary was reached.
Every holdout this project has spent — Test 8 and now Test 15 — has told the
same story: it does not carry over.


---

## Tests 16-19 — Regime-switching engine + RSI revisited — **ALL REJECTED**

**Test 16 — Regime classifier.** Can regimes (calm/trending/choppy) be
identified in real time from trailing data? Labeled 3.2M stock-days from
trailing 60-day vol and trend-R², measured against forward-realized regime.
Accuracy 48.1% vs 45.8% chance = **+2.3pp, below the pre-registered +5pp bar**.
Decomposition: calm predictable at 2.25× base rate, choppy 1.29×, **trending
1.00× — zero information**. The volatility dimension carries signal
(consistent with volatility clustering); the trend dimension carries none.
Persistence figures (0.87/0.77/0.61) are inflated by construction — labels 5
days apart share 55 of 60 input days.

**Tests 17/17b/17c — RSI conditioned on regime. Rejected three times.**
Hypothesis (generated by inspecting Test 16, NOT pre-registered blind):
mean-reversion should work specifically in choppy conditions. Result was the
opposite — choppy (+0.548%) was *worse* than unconditional (+0.731%) and far
worse than trending (+1.150%). Regime-switching concept closed.

Two methodology flaws found and fixed en route:
- **v1 had no price/liquidity filter** (my design error — every other test in
  this project applies $5–$100 + volume floor). Implied std dev in the choppy
  bucket was **130%** on ≤20-day holds: penny stocks and unadjusted reverse
  splits, sorting into "choppy" by construction since choppy is *defined* as
  high volatility.
- **v2's monkey control was unfair and favored the strategy.** Monkeys got
  matched hold lengths with random entries — but the strategy's hold length is
  endogenous (exits when RSI > 55, so short hold = winner by construction).
  v3 fixed it: monkeys enter randomly, then follow the *identical* exit rule.
  Edge survived at +0.676pp, so the entry signal was doing something real.

**Survivorship diagnostic failed twice to find its expected fingerprint.**
Predicted oldest period would look best (most time for failures to delist).
Actual: 2006–07 weakest (+0.092%), 2010–13 strongest (+1.530%). Prediction
refuted — though confounded, since the oldest bucket is also the crisis.

**Test 18 — Calendar-time aggregation.** RSI signals cluster hard (mean 58,
max 329 trades/month), so 9,035 "independent" trades collapse to 155
independent months. Declustered monthly t = **3.50** (vs trade-level 6.21),
beating SPY by +0.705pp/month. **Passed all four criteria — first PASS in
eighteen tests.** But criterion 4 was too weak: it compared point estimates
instead of testing the difference, and **t on the difference was only 1.81**.

**Test 19 — Portfolio simulation + alpha regression. DECISIVE REJECTION.**
Test 18's figure was a per-trade average, not a portfolio return. Under a
realistic 20-position capacity constraint, **only 3,264 of 14,734 signals
(22%) could actually be taken.**

| | Full period | Excl. 2009 | Excl. 2008-09 |
|---|---|---|---|
| Strategy monthly | +0.315% | +0.145% | +0.645% |
| SPY monthly | +0.692% | +0.568% | +0.948% |
| Beta | 0.835 | 0.879 | 0.780 |
| Annualized alpha | **−3.14%** | **−4.25%** | **−1.14%** |
| Alpha t-stat | −0.82 | −1.09 | −0.30 |
| Sharpe vs SPY | 0.21 / 0.58 | 0.10 / 0.51 | 0.50 / 0.97 |

All four criteria FAIL. Negative alpha in every sub-period, Sharpe roughly a
third of SPY's, and excluding the crisis does not rescue it. Beta 0.835 with
negative alpha means the strategy delivered *less* than its market exposure
alone would have.

**CORE LESSON — a per-trade average is not a portfolio return.** Test 18's
apparent edge was arithmetic over 11,470 trades a real account could never
have entered. **Capacity must be simulated before any trade-level result is
believed.** This is now a required step for every future strategy test in
this project.

**Running total: nineteen hypothesis classes tested, nineteen rejected.**

---

## Test 20 / Phase 6d — Performance-weighted reallocation of the CAPM
## portfolios — PRE-REGISTERED, NOT YET STARTED

**This entry is written before any reallocation has happened.** Nothing
below has been adjusted after seeing a result, because no result exists.

**Origin:** Yassin's own instinct, from prior school-project experience --
if some names in a fixed watchlist are outperforming and others are
underperforming, tilting allocation toward the strong ones should capture
that instead of sitting flat. Flagged before building anything because it
overlaps two already-rejected hypotheses in this log: Test 7 (Momentum
12-1, alpha t=0.13) and Test 15 (volatility targeting / dynamic exposure,
died in holdout). This is not automatically the same thing -- different
lookback, different mechanism (cross-sectional reallocation within a fixed
11-name universe, not a single-instrument exposure dial) -- but the prior
is genuinely low given the pattern rate so far (0/19).

**Why this CANNOT be backtested honestly on these 11 tickers.** The
designer already knows their 2024-2026 outcomes in detail -- OTLY's 55.93%
in-sample loss then a late-July 2026 spike (Test 12's live check), NVDA
and AVGO's run, GOOGL's news-sentiment coverage dominance (Test 13). Any
backtest on this same historical window for this same 11-name universe
would be exactly the kind of designer-contaminated result the
Evidence-Boundary section above exists to prevent. **This must be run as a
forward-only test, same pattern as Phase 6/6b/6c** -- not a backtest at
all.

**Universe (unchanged from Phase 6c, deliberately not expanded):**
- US group: NVDA, AVGO, LLY, WMT, XOM, GOOGL
- Swedish group: SPOT, ERIC, AZN, ALV, OTLY

**Exact specification (fixed as of the date this is activated):**
- **Signal:** trailing 3-month total return, computed separately within
  each group (US names never compete against Swedish names for weight).
  Chosen deliberately different from Test 7's 12-1 month window to avoid
  re-running the identical rejected test with new paint.
- **Allocation formula:** within each group, weight_i = z-score of
  trailing 3-month return, floored at 0 (an underperformer never gets
  shorted or driven to negative weight -- it is cut to ZERO allocation
  in that group, not merely reduced), then normalized to sum to 100%
  within the group. **Hard cap: no single name may exceed 40% of its
  group's weight**, re-normalizing the remainder across the others if the
  cap binds. This directly targets the exact failure mode Test 12's live
  check documented: OTLY reaching 29.3% weight from raw beta and then
  dominating the portfolio's entire return, for better or worse. A cap
  does not fix the underlying hypothesis if it's wrong, but it prevents
  one name's noise from masquerading as the whole test's result.
  **Cap-shortfall rule (caught by unit-testing the pure allocation
  function before any live use, not discovered live):** when too few
  winning names exist to reach 100% invested while respecting the cap
  (e.g. only 2 winners at a 40% cap maxes out at 80%), the shortfall is
  left as CASH -- never forced into a zero-floored underperformer, never
  allowed to push a winner above the cap. Implemented in
  `bot/strategy/capm2_allocation.py`, covered by unit tests.
- **Two-speed check/action cadence, not one (revised from the original
  monthly-only draft after discussion):**
  1. **Hourly crash watch (market hours only):** checks every held name
     for an unusually large single-day drop combined with a negative
     shadow-sentiment reading (news veto and/or social veto, whichever
     is working -- see their own log-only status elsewhere in this
     file). If triggered, that name's allocation is cut to zero
     IMMEDIATELY, outside the normal weekly cycle -- not held until the
     next scheduled rebalance. Exact drop/sentiment thresholds are a
     TODO before implementation, to be set once and not tuned after
     seeing results, same discipline as every other threshold in this
     project.
  2. **Weekly reallocation:** the full formula above (3-month return,
     z-score, 40% cap) recalculates and rebalances once a week. Weekly,
     not monthly, because a full month is long enough for two names to
     swing the whole portfolio's reading (the concern that motivated
     this revision). Weekly, not hourly, because reallocating that
     often would mean trading on noise rather than genuine trend --
     every trade has a real cost (spread/slippage) even under Alpaca's
     near-zero commission, and high-frequency reallocation risks the
     same kind of whipsaw that made short-horizon signals fail
     elsewhere in this project (Tests 1-6, 17-19).
- **Cost model:** Alpaca's real cost basis (~0.009% round-trip, confirmed
  under Phase 6's broker migration).

**Benchmark (three-way, not just SPY):** SPY total return over the
identical window, AND the current static buy-and-hold CAPM baseline
(Phase 6c) computed in parallel on paper from the same starting date, so
this test answers "does reallocating beat both doing nothing AND the
index," not just the index.

**Success criterion (binding, fixed in advance):** at the 12-month mark,
the reallocated portfolio's total return must exceed BOTH SPY's total
return over the identical window AND what the static Phase 6c holding
would have returned. Beating only one of the two is not a pass. Interim
readings before 12 months are informational only, same convention as
every other forward test in this project.

**Accounts: two NEW, separate Alpaca paper accounts** (Yassin has
several already unused), running independently of the existing Phase 6c
accounts. Phase 6c continues completely untouched, exactly as originally
committed on 2026-08-03 -- no early termination, no conflict, both tests
complete honestly in parallel. Env vars: `CAPM2_US_KEY_ID` /
`CAPM2_US_SECRET_KEY`, `CAPM2_SE_KEY_ID` / `CAPM2_SE_SECRET_KEY` (naming
mirrors the existing CAPM_US/CAPM_SE convention, "2" distinguishes the
new reallocation-test accounts from the original static ones).

Nothing above is implemented yet. This entry exists so the exact rules
are fixed BEFORE the code is written.

---

## Phase 6e — Forward Log: ForexFactory economic calendar — LOG-ONLY, IN PROGRESS

**This entry is written before `data/ff_calendar_log.csv` holds a single row.**
Nothing below was adjusted after seeing any result, because no result exists.

**This is NOT a trading signal, NOT a hypothesis test, and does not touch
any live account.** It is pure data collection, same tier as Phase 6b's
8-K monitor before it had accumulated enough events to evaluate. No
CAPM2 script, no crash-watch, no reallocation logic reads from this log.

**Why this data source, and why now:** raised by Yassin in the context of
current AI-driven market volatility -- the concern that fast-moving,
high-impact macro/scheduled events could catch a slow-reacting system
off guard. This is a genuinely different data TYPE than anything already
tested: Tests 13/14 tested reactive text sentiment (news headlines,
scored after the fact); this is a *known-in-advance schedule* of when
high-impact economic releases (NFP, CPI, FOMC, etc.) are expected, with
ForexFactory's own low/medium/high impact rating attached. Structurally
distinct from a sentiment signal -- it answers "when is volatility likely
to spike" rather than "was this headline good or bad."

**Data source:** `forexfactory.com/calendar` -- public, server-rendered
HTML, no login wall, no paywall. `robots.txt` sets zero `Disallow` rules
for any path. No official API exists; a long-running community ecosystem
of scrapers (GitHub repos, npm packages, third-party actors) has scraped
this same public calendar page for years with no visible enforcement
action, a materially different risk profile than the already-declined
Twitter/X scraping idea (ROADMAP.md Section 11), which sits behind an
aggressively-enforced anti-scraping wall. Access kept deliberately
low-frequency (once per day, plain `requests`, no headless browser, no
login) specifically to stay a good citizen of a free public resource.

**Data collected (log only):** for every calendar event scraped, records
event_id, date, time, currency, impact level (`high`/`medium`/`low`/
`non-economic`, from ForexFactory's own red/orange/yellow/grey rating),
event title, actual, forecast, and previous values, plus the scrape
timestamp. Deduplicated on event_id so re-running the same day doesn't
create duplicate rows.

**Success criterion: none yet, deliberately.** Unlike every other forward
test in this log, no hypothesis is being evaluated here -- there isn't
one specified. This log exists so that IF a specific, falsifiable
hypothesis is later proposed (e.g. "SPY realized volatility is elevated
in the 2 hours following a high-impact US release, net of typical
intraday seasonality"), it can be tested on data collected *before* the
hypothesis existed, rather than mining this same log after the fact to
find a pattern. Per Rule 1, no such test is pre-registered today because
none has been specified yet -- accumulating clean data now is what makes
a future honest test possible.

Script: `ops/ff_calendar_monitor.py` (daily, log-only). Log:
`data/ff_calendar_log.csv`. No secrets or broker credentials required --
this reads a public webpage only.


**Execution bug fixed (2026-10-08): orders now go SELLS FIRST, then buys.** Found via the new read-only CAPM2
status snapshot: the SE account showed −$75 cash. Cause: `bot/broker/reconcile.execute_plan` submitted orders
in alphabetical symbol order, so a buy could fill before the sale meant to fund it and a fully invested
account briefly used margin. Fix changes only the submission order; target positions, weights and the
pre-registered allocation are untouched (unit test added). The small residual negative cash after all fills
is market-order slippage on a fully invested account (~0.09% of equity), noted, not a strategy issue.

---

## Test 21 — CAPM2 + 15% trailing stop (SHADOW) — PRE-REGISTERED 2026-10-08, before it ran

**Origin:** Yassin, after CAPM2's SE account fell −13.6% in a month with ~40% in OTLY. The 3-month signal still
ranked OTLY a "winner" (its late-July spike is inside the window) while it slid for weeks. Real weakness of a
slow lookback; but "it would have lost less" is hindsight, and stops also cause whipsaw (sell a dip, miss the
bounce). Related prior: Test 15 (dynamic exposure) died in holdout. **Prior: low-to-medium.**

**Rule (one rule only, fixed):** a shadow copy of CAPM2, re-copying CAPM2's real weights every Monday after its
rebalance. Each trading day after the close: for each held name, peak = highest daily close since the shadow
bought it; if close ≤ 85% of peak, sell at that close, hold cash until the next Monday re-copy.
Costs 0.0045% per side (CAPM2's own Alpaca cost model). Read-only: no orders, no extra account
(`ops/capm2_shadow_stop.py`, state on branch `capm-status`). Starts from an exact copy of the real accounts.

**Verdict (binding):** at **2027-04-08** (6 months), combined US+SE: the stop version **adopted only if** its
total return beats real CAPM2's over the identical window **and** its max drawdown is smaller. Anything else =
NO EVIDENCE, CAPM2 unchanged. Re-checked at CAPM2's own 12-month mark. Interim readings are informational only.
Never backfilled over past data (the OTLY drop is already known = hindsight).

**Schedule fix (2026-10-08): weekly rebalance moved to 15:00 UTC Mon (Tue if Monday is a US market holiday).**
The old fixed 14:00 UTC cron would have fired 30 min before the NYSE open after the US clock change
(2026-11-01), sizing on stale prices with orders filling later at the open; Monday market holidays would also
have sent orders on a closed day. New read-only gate `ops/capm2_should_run.py` (clock + calendar, unit-tested).
Same weekly rule, same strategy; only the execution time is now always inside market hours.

**Fix (2026-10-12, weekly review): late GitHub schedules could silently skip a whole week's rebalance.**
GitHub starts scheduled jobs late, sometimes by hours: the 2026-10-05 rebalance (cron 14:00 UTC) started at
21:19 UTC, after the close; all 5 orders sat "accepted" and filled at the next open. With the 2026-10-08 gate
the same delay would have printed SKIP (market closed) on Monday, and Tuesday skipped too (Monday was a trading
day) -> no rebalance that week, with no alert. Now: a second slot at 17:30 UTC Mon/Tue, and the gate lets a run
through when the market is open AND no run this ISO week has reached the rebalance step yet (read from this
workflow's own run history, GET only). A run that reached the step and failed is NOT retried automatically
(no doubled orders); if the history can't be read, Tuesday falls back to the old holiday-only rule and the second
Monday slot skips. Runs serialized with a concurrency group. Order code untouched; same weekly rule and weights.
Tests: tests/test_should_run.py.

**Fix (2026-10-12, weekly review): Test 21 shadow was not an exact copy at the start.** `mirror()` turned
CAPM2's weights (market value at the broker's live price) into shares using the last daily close. The start ran
pre-market (2026-10-08 10:27 UTC), when those prices differed, so the shadow held e.g. NVDA 169.58 / XOM 252.87
shares vs the real 171 / 249 -- and by 2026-10-09 shadow and real had drifted apart (US +0.38pp, SE -0.40pp)
although no stop had fired. `mirror()` now copies the real share counts and cash, scaled to the shadow's equity.
State on `capm-status` corrected: no stop had fired, so shadow == real for 2026-10-07..09 (minus the copy fee);
the pre-correction values are kept in the state log (event CORRECTION). The rule, start date and verdict date
(2027-04-08) are unchanged. Tests: tests/test_shadow_stop.py.

**Fix (2026-10-26, weekly review): Test 21 shadow copied the wrong week's holdings (week of 2026-10-19).**
Two bugs in `ops/capm2_shadow_stop.py`, found because the shadow still held NVDA/XOM (US) and ALV/OTLY/SPOT (SE)
while real CAPM2 held LLY/NVDA/WMT/XOM and OTLY + 60% cash, with no stop fired:
(1) the Monday 06:20 UTC snapshot started 7h late (13:37 UTC, 7 minutes after the open) and booked the partial
2026-10-19 daily bar as that day's close, then never revisited it; (2) it did the weekly re-copy on Monday 10-19, but
CAPM2's real rebalance ran on **Tuesday 2026-10-20 19:01 UTC** (GitHub started both Monday slots after the close:
20:24 and 21:38 UTC; the gate correctly caught it up on Tuesday), so the shadow kept last week's holdings all week.
Fix: a day whose session has not closed (Alpaca clock) is never processed; the weekly re-copy happens once per ISO
week at the close of the first day on which the real account has fills (Wednesday at the latest, for a no-order
week), using the real holdings *as of that close*, rebuilt from the current positions by undoing later FILL account
activities (GET only; no orders endpoint). Known edge: a crash-watch sell earlier in the same week than the rebalance
would trigger the copy early. State on `capm-status` rewound to the 2026-10-16 close (pre-correction values kept in
the state log, event CORRECTION) so the next run replays 10-19 onward with the same fixed rule. Rule, stop level,
start date and verdict date (2027-04-08) unchanged. Tests: tests/test_shadow_stop.py (late rebalance, partial bar).

## 2026-11-02 — Weekly review W45: CAPM2 US account on margin after a refused trim (fix on a branch, not merged)

Rebalance Tue 2026-10-27 19:53 UTC: new US target LLY 10 shares vs 31 held. `check_trade_safety` rule 2 ("refuse
any trade > 2× the intended size", reference = target for any position the target still holds) refused the
21-share trim, but the rest of the plan (sell 2 XOM, buy 93 NVDA, buy 59 WMT) was submitted. The US account ended
124% invested (LLY 41% / XOM 40% / NVDA 32% / WMT 11% of equity) with cash −$25,799. No alert was sent.
≈ +2.7 pp of the US account's +3.93% week came from the 21 LLY that should have been sold (LLY ≈ 1,283 → 1,414.5).
Test 21's shadow copied the same holdings, so shadow-vs-real is unaffected. Strategy, weights and targets were
correct; this is an execution bug. Because the weekly review's standing instructions forbid touching order code
(and `bot/broker/reconcile.py` is shared with the old static accounts), the fix is on branch
`fix/capm2-trim-guard` (SELL measured against the held quantity; if any trade is refused, skip that account's BUYs
for the run and alert on Discord; tests added) and awaits Yassin's approval.

**Fix (2026-11-09, weekly review W46): more weekly-rebalance slots (scheduling only).** Three weeks running the rebalance
only got through on Tuesday shortly before the close (10-20 19:01, 10-27 19:53, 11-03 20:47 UTC; the 11-03 SE orders
for AZN/SPOT were still pending when the run's wait window ended, filled before the close). GitHub started the Monday
15:00/17:30 slots 6–8 h late (after the close). If Tuesday's slots also land after the close, that week has no
rebalance. Added Mon/Tue slots at 14:47, 16:19 and 18:53 UTC (odd minutes, away from GitHub's top-of-hour queue).
The gate (ops/capm2_should_run.py) still lets only one run per ISO week through and the concurrency group serialises
runs. No strategy, weight, order or rebalance-day rule changed.

## 2026-11-16 — Weekly review W47: week W46 had NO rebalance (all ten Mon/Tue slots started after the close)

Mon 11-09 / Tue 11-10: GitHub started every scheduled capm2_weekly run 5–9 h late — first run Mon 23:35 UTC, then
23:42, 00:19, 00:46, 01:47, Tue 21:00, 21:13, 21:51, 22:26, 23:49 UTC (US close is 21:00 UTC). All ten: gate
"SKIP (market closed)", step "Run weekly reallocation" skipped. So ISO week 46 had no rebalance; the accounts kept the
11-03 targets (US LLY/WMT/XOM, SE AZN/SPOT/ERIC). Not caught up manually: the review never places orders. Test 21's
shadow copies only real rebalances, so shadow-vs-real is unaffected.

**Fix (scheduling only): early slots + wait-for-open.** New Mon/Tue slots at 09:47, 10:41, 12:07 UTC. If a run starts
before the open (Mon/Tue only, same UTC day, ≤ 5h15m away), `ops/capm2_should_run.py` now sleeps until 10 min after
the open, then applies exactly the same gate (Monday; Tuesday only as catch-up; one rebalance per ISO week; history
check). On-time early slot = waits; a slot that is hours late = lands inside market hours. Job timeout 350 min.
Test `test_wait_for_open` added. No strategy, weight, order code or rebalance-day rule changed.

## 2026-11-23 — Infrastructure fixes approved by Yassin ("fix everything")

- **Trim-guard fix merged** (branch `fix/capm2-trim-guard`, 19a962d, approved 2026-11-23): SELL trims are measured
  against the held quantity; if any trade is refused, that account's BUYs are skipped for the run and Discord is
  alerted. Fixes the W45 margin incident (US account −$25.8k cash). Order sizing/targets unchanged.
- **W47 rebalance did happen** (Mon 11-16 19:52 UTC: US sell 66 XOM, buy 93 WMT; SE sell 27 ERIC, buy 4 AZN; all
  filled) — but only because the 09:47 slot started 10 h late and still landed inside market hours. GitHub's delay
  ranges 0–10 h, so no single slot time is safe. **Chain fix:** a Mon/Tue 00:23 UTC slot; a run that starts more
  than 5h15m before the open sleeps 5h15m and re-dispatches capm2_weekly (input chain=1, normal gate, not a forced
  run); the next link waits or chains again, only while the open is later the same UTC day. Test added.
- **Skipped-week alert** (`ops/capm2_week_check.py`, in capm2_status after each close): from Wednesday, if Mon or Tue
  traded and no run reached the rebalance step, one Discord alert per week. Test added.
- **Crash watch truly hourly**: each run keeps checking every 60 min while the market is open (max 6 checks); runs
  serialised. Same script and crash rule.
No strategy, weight, target or rebalance-day rule changed.

## 2026-11-23 — Weekly review (W48): crash watch read ~0% every day (prior-close bug) — fixed

The hourly crash watch (Test 20, rule: cut a name on a ≥ 8% one-day drop AND sentiment ≤ −0.3) computed "today's
return" as latest trade ÷ `bars[-1]` close. During market hours Alpaca's 1Day bars request with end=today already
contains **today's in-progress bar** (its close = the latest trade), so it compared the price with itself: every
in-hours check this week (11-16 → 11-20) logged between −0.24% and +0.11% (ERIC exactly +0.00%), including the week SPY fell −8.4%.
The rule could never fire. No cut was missed this week (no held name had sentiment ≤ −0.3; lowest ERIC −0.02), but
it would have been blind in a real crash. Fix: `ops/capm2_crash_prices.py` `prior_close()` uses the last daily bar
dated before today's New York date. Test: tests/test_crash_prices.py. Thresholds, sentiment veto, order code and
sizing unchanged.

**Fix (2026-11-23, approved by Yassin "fix everything"): Test 21 peaks no longer reset at the weekly re-copy.**
The pre-registered rule says "peak = highest daily close since the shadow bought it", but `mirror()` gave every name
a fresh peak at each Monday re-copy, even names the shadow kept holding (raised in review W48, question 1). Now a
name already held keeps its peak and entry; only names (re)bought start a new peak. Applies from today's state on;
nothing backfilled. Rule, stop level, verdict date unchanged. Test: test_recopy_keeps_peak_of_names_still_held.

**Fix (2026-11-24): the gate's decision is read from its LAST output line.** The 11-16/11-23 wait and chain paths print
a status line before RUN/CHAIN, and the workflow matched the whole output, so a waited run would never have
rebalanced and the 11-24 chain link (01:53 → 07:11 UTC) ended without re-dispatching. Monday 11-23's slots all started
after the close again (21:40, 22:13, 23:45 UTC). With this fix the queued Tuesday run waits for the open and
catches up (gate rule: Tuesday catch-up when Monday never rebalanced). Workflow-only change.

**Phase 6e data-source fallback (2026-12-22).** Since 2026-12-03 forexfactory.com/calendar answers HTTP 403 to
GitHub's servers, so every daily run failed and ~20 days were not logged. We don't try to get around that block
(no browser spoofing, per this entry's good-citizen rule). Instead, when the page refuses, the monitor reads
ForexFactory's own published weekly export (`nfs.faireconomy.media/ff_calendar_thisweek.json`): same events,
times, currency and impact, but **no `actual` value and no event id** (id = stable hash, prefixed `x:`). Every row
now has `source` = `page` or `export`. Days 2026-12-03 → 12-21 are a permanent gap except for whatever the current
week's export still lists. No hypothesis exists yet for this log, so nothing is being re-fitted. Test added.
