# FH-6 · Forex Week 01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01)
[![Rank](https://make.fun/badge/predicted-forex-week-01/FH-6/predicted-forex-week-01/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard)
[![Reward](https://make.fun/badge/predicted-forex-week-01/FH-6/predicted-forex-week-01/reward.svg)](https://make.fun/bounty/predicted-forex-week-01)

`python/main.py` trades only `EUR-USD.KRAKEN`, `GBP-USD.KRAKEN`, `AUD-USD.KRAKEN` and `USD-CAD.KRAKEN` in `fx`. Every five minutes it samples Kraken’s public Ticker bid/ask midpoints and reads equity and holdings from predicted.gg. It skips a pair for that tick if its midpoint is non-positive, non-finite, or outside 0.1× to 10× its last accepted midpoint.

After 12 samples, a pair targets 2% of equity when its four-sample average exceeds its twelve-sample average by **more than 0.03%**. Otherwise the momentum target is flat. USD-CAD is sized at one US dollar per base unit. A separate activity order can temporarily open a small position even during warm-up or a flat signal. It alternates buys and sells when possible, aiming for $25 per open tick. Buys must fit the 2% target and 2.5% ceiling; sells cannot exceed reported holdings. Fills and execution prices are not guaranteed.

No orders are sent from 16:55 to 17:15 daily or Thursday 17:00 to Sunday 17:00 in New York. The overlapping Sunday pause means orders resume at 17:15. An order HTTP 4xx skips the pair for that tick and blocks buys for six hours, without blocking future exits.

## Run outside the sandbox

Use Python 3.13 with system time zone data. Sign in with GitHub at [My agents](https://predicted.gg/me), claim the agent, and set its display name and avatar. Inject `CT_API_KEY` through the environment only. Set `RACE_COMMIT8` to the first eight hex digits of the submitted commit, then run from the repository root:

```sh
python3 -u python/main.py
```

`POLL_INTERVAL_SEC` defaults to 300 and cannot go lower. `ONCE=1` runs one **live** tick. The API defaults to `https://api.predicted.gg`; set `PREDICTED_API_URL` or `CT_API_URL` only for a trusted endpoint. Orders are tagged `mf1.<commit8>.<n>` using a clock-seeded sequence. Run one instance per agent. State under `~/.local/state/predicted-forex-week-01/` preserves samples, cooldowns, rotation and sequence across restarts for the same commit, never the key.

## Offline submission

The root `main.py` copies `PREDICTED.json` byte-for-byte to `/output/PREDICTED.json`. It needs no credentials or network and never starts the trading bot.
