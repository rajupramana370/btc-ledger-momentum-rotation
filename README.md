# btc-ledger-momentum-rotation

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rajupramana370/btc-ledger-momentum-rotation/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rajupramana370/btc-ledger-momentum-rotation/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A stdlib-only Python trading bot for the BTC Ledger competition: it starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, scored on final BTC times one minus the worst drawdown. Because that score punishes both churn (a 0.3% fee per fill) and deep drawdowns, the bot stays in cash unless an asset proves a real uptrend — every two hours it ranks the three assets by 12-hour momentum, requires more than +2% over those 12 hours with the close above the 24-hour EMA, holds only the strongest qualifier (a challenger needs a 0.2-point momentum edge to force a switch), and exits to cash when the gate fails. Buys are sized from the tracked BTC balance so rotations never bounce off an unfilled sell, and a late fallback trade guarantees the one-filled-trade eligibility bar in a flat window. See STRATEGY.md for the full reasoning and practice-window numbers.

## Run it

```sh
python3 main.py
```

The bot reads one JSON candle per line on stdin —
`{"asset":"ETH","t":<close ms>,"open":"…","high":"…","low":"…","close":"…","volume":"0"}`
with prices as integer pBTC per whole unit — and answers each line, flushed
immediately, with one JSON decision: `{"action":"hold"}`,
`{"action":"buy","pct":N}` or `{"action":"sell","pct":N}` (N a whole number
from 20 to 100). It exits at end of input. No network, no dependencies,
fully deterministic.

---
<sub>Entered on [make.fun](https://make.fun/?ref=raju-pramana&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
