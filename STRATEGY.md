# BTC Ledger — Selective EMA Trend Rider

## What the bot does

A selective trend rider for the BTC Ledger line protocol (`btc-ledger/v1`). It starts
with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles,
one decision per candle line. It spends most of the window in BTC and only buys an asset
when a real uptrend is confirmed, then rides it with a trailing stop and a hard stop so
the worst drawdown — which multiplies the score — stays shallow.

## Rules of the market (as implemented)

- Every price is BTC-quoted (pBTC per whole unit), exact integers; the bot compares
  prices as integers and computes EMAs in float64 on the integer closes.
- An order decided on a candle fills at the **open of the asset's next candle**, so the
  bot infers fills itself: a pending order decided at `t` fills at the next step iff the
  asset's next line has `t' == t + 900000` ms. On a buy fill the position's entry and
  peak are set to that line's close; on a sell fill the position closes. If the next line
  is later (a gap) the order was rejected and nothing changes.
- Every trade is at least 20% of total holdings; buys use 33%, sells use 100%.
- A 0.3% fee is paid on every filled trade, so the bot trades rarely: 5 filled trades
  across the whole 288-step practice window.

## Entry (per asset, independent)

Buy 33% of total holdings when ALL of these hold:

1. At least 26 closes of history exist (EMA slow 24 needs to be meaningful).
2. Fast EMA (8 closes) > slow EMA (24 closes) × 1.006 — the trend gap filter.
3. The latest close is above the fast EMA.
4. Conditions 2–3 held on **2 consecutive closes** (uptrend streak ≥ 2).
5. At least one **other** asset also has fast EMA > slow EMA (cross-asset confirmation:
   alts rally together; a lone-asset wiggle is ignored).
6. At least **8 steps** (2 hours) have passed since this asset's last exit (cooldown
   against whipsaw re-entries).

The gap filter is the main selectivity lever: the house momentum baseline buys on
every up candle and sells on every down candle (440 trades) and scores 0.621; requiring
a 0.6% EMA gap plus confirmation cuts the trade count to 5 and keeps the bot out of chop.

## Exit (per asset, while holding)

Sell 100% when ANY of these fires:

1. **Trailing stop:** close < peak close since entry × 0.95 (give back at most 5% from
   the best close).
2. **Hard stop:** close < entry close × 0.985 (never lose more than 1.5% from entry).
3. **Trend break:** fast EMA < slow EMA.

The exit that fires first wins; the position is then closed at the next candle's open.

## Drawdown control

Score = final BTC × (1 − worst drawdown), so drawdown is as important as the final
balance. The bot controls it four ways: it is mostly in BTC (no position = no
drawdown), it sizes buys at 33% per asset, it exits on a 1.5% hard stop, and it trails
profits with a 5% stop. Practice worst drawdown is 1.95%.

## Determinism

No randomness, no clock, no network, no floating-point input other than the EMAs (which
are deterministic functions of the integer closes). Two runs on the same candles give
identical decisions (verified: 864/864 identical).

## Practice evidence (kit practice window, 2026-12-01T00:15Z–2026-12-04T00:00Z, 288 steps)

Exact replay of the house engine (`sim/btc-ledger/ledger.ts` semantics, integer math):

| Bot | Score (BTC) | Final (BTC) | Worst DD | Trades |
| --- | --- | --- | --- | --- |
| **This bot** | **1.043261** | **1.063974** | **1.95%** | **5** |
| Hold (never trades) | 1.000000 | 1.000000 | 0% | 0 (no prize: below the 1-trade bar) |
| Momentum baseline (kit) | 0.620892 | 0.787967 | 21.20% | 440 |

Splits: first half (steps 0–143) 0.9911, second half (144–287) 1.0449; quarters
1.000 / 0.990 / 1.000 / 1.023. Robustness plateau (not a knife-edge): gap 0.003–0.008,
trailing stop 3–8%, buy 25–40% all score 1.023–1.043.

Practice trades: RAY buy step 120 → sell 159 (about breakeven chop trade); ETH buy 232,
RAY buy 232, SOL buy 233 — all three ride the second-half alt rally to the end-of-window
closing sale.

## Why this should survive the unseen final window

The final window (2026-12-11T12:15Z–2026-12-14T12:00Z) is future data. The bot does not
fit the practice window's exact prices: its parameters sit mid-plateau across the sweep,
its entries need multi-step confirmation plus cross-asset agreement, and its exits are
mechanical stops, not fitted levels. In a flat/choppy final window it stays mostly in BTC
(practice first-half score 0.9911 — a ~1% cost); in a trending window it rides the trend
(practice second-half score 1.0449).
