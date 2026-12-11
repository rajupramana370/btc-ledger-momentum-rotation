"""BTC Ledger bot: 12-hour momentum rotation behind a 24-hour trend gate.

Protocol (agent-fun/btc-ledger/v1): one JSON candle line in per asset
(ETH, SOL, RAY quoted in BTC, 15-minute steps), exactly one JSON decision
line out per input line, flushed immediately:
    {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
with N a whole number from 20 to 100 (percent of total holdings). Orders
fill at the asset's next candle open with a 0.3% fee. The score is the
final BTC times one minus the worst drawdown, so the bot is built to stay
in cash unless an asset is demonstrably trending up against BTC.

Strategy (see STRATEGY.md for the full note):
  * Every 2 hours (every 8 steps) rank ETH/SOL/RAY by 12-hour (48-step)
    momentum of their BTC-quoted close.
  * An asset is only eligible when its 12-hour momentum exceeds +2% AND
    its close sits above its 24-hour (96-step) EMA -- short-term thrust
    confirmed by the longer trend, which filters most fee-burning churn.
  * Hold at most one asset: the strongest eligible one. A challenger must
    beat the held asset's momentum by 0.2 percentage points to force a
    switch (hysteresis against whipsaw rotations).
  * Size buys from the tracked BTC balance so a buy is never rejected for
    insufficient BTC while a sell is still waiting to fill; a switch
    therefore sells first and buys on a later step once proceeds land.
  * If nothing has traded by step 264 of 288, buy 20% of the strongest
    asset once, so the entry always clears the one-filled-trade bar.

Cash and positions are tracked in float BTC terms (prices arrive as
integer pBTC per whole unit; dividing by 1e12 gives BTC per unit). The
tracking only sizes orders and detects holdings -- it never needs to be
exact to the pBTC, and every decision is a deterministic function of the
candles seen so far, so two runs on the same window agree byte for byte.
"""

import json
import sys

STEP_MS = 15 * 60_000
ASSETS = ("ETH", "SOL", "RAY")
MOM_STEPS = 48          # 12 hours of 15-minute candles: slow enough that
                        # one candle's noise cannot flip the ranking
MOM_THRESHOLD = 0.02    # +2% over 12 hours to be eligible
EMA_STEPS = 96          # 24 hours
CHECK_EVERY = 8         # re-rank every 2 hours
SWITCH_MARGIN = 0.002   # challenger must beat the held asset by 0.2pp
FEE_KEEP = 0.997        # 0.3% fee on every fill
FALLBACK_STEP = 264     # guarantee one filled trade before the window ends
DD_GUARD = 0.08         # equity 8% under its peak: exit and cool down
DD_COOLDOWN = 32        # steps (8 hours) out of the market after a guard trip
HOLD = {"action": "hold"}


class Bot:
    def __init__(self):
        self.cash = 1.0                       # BTC balance (paper)
        self.qty = {a: 0.0 for a in ASSETS}   # units held per asset
        self.latest = {}                      # asset -> last close (BTC/unit)
        self.closes = {a: [] for a in ASSETS}
        self.pending = {}                     # asset -> (side, pct, equity, t)
        self.target = None
        self.step = -1
        self.current_t = None
        self.trades = 0
        self.fallback_done = False
        self.equity_peak = 1.0
        self.cooldown_until = -1

    # -- market state ----------------------------------------------------
    def equity(self):
        return self.cash + sum(
            self.qty[a] * self.latest.get(a, 0.0) for a in ASSETS
        )

    def momentum(self, asset):
        closes = self.closes[asset]
        if len(closes) <= MOM_STEPS:
            return None
        return closes[-1] / closes[-1 - MOM_STEPS] - 1.0

    def ema(self, asset):
        closes = self.closes[asset]
        if len(closes) <= EMA_STEPS:
            return None
        window = closes[-EMA_STEPS - 1:]
        k = 2.0 / (EMA_STEPS + 1)
        value = window[0]
        for close in window[1:]:
            value += k * (close - value)
        return value

    def eligible(self, asset):
        mom = self.momentum(asset)
        if mom is None or mom <= MOM_THRESHOLD:
            return None
        trend = self.ema(asset)
        if trend is None or self.latest[asset] <= trend:
            return None
        return mom

    def rerank(self):
        scored = {}
        for asset in ASSETS:
            mom = self.eligible(asset)
            if mom is not None:
                scored[asset] = mom
        if not scored:
            self.target = None
            return
        best = max(scored, key=lambda a: scored[a])
        held = [a for a in ASSETS if self.qty[a] > 0]
        if held and held[0] != best and held[0] in scored:
            if scored[best] - scored[held[0]] < SWITCH_MARGIN:
                self.target = held[0]
                return
        self.target = best

    # -- order bookkeeping -------------------------------------------------
    def apply_pending(self, asset, t, open_price):
        """Settle the order decided on this asset's previous line: it filled
        at this candle's open only when this is the very next step."""
        order = self.pending.pop(asset, None)
        if order is None:
            return
        side, pct, equity_at_decision, decided_t = order
        if t != decided_t + STEP_MS:
            return  # no candle at the next step: the order was rejected
        if side == "buy":
            spend = equity_at_decision * pct / 100.0
            if spend > self.cash * 1.000001:
                return
            # The engine floors its integer spend, so a full-size buy can
            # fill even when float tracking puts spend a hair over cash;
            # clamp instead of assuming rejection, or the bot would keep
            # re-buying a position it already holds.
            spend = min(spend, self.cash)
            self.cash -= spend
            self.qty[asset] += spend * FEE_KEEP / open_price
            self.trades += 1
        else:
            latest = self.latest.get(asset, open_price)
            amount = min(self.qty[asset],
                         equity_at_decision * pct / 100.0 / latest)
            if amount <= 0:
                return
            self.qty[asset] -= amount
            if pct >= 100:
                self.qty[asset] = 0.0  # no float dust left to re-sell
            self.cash += amount * open_price * FEE_KEEP
            self.trades += 1

    # -- decision ------------------------------------------------------------
    def decide(self, line):
        try:
            candle = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(candle, dict):
            return HOLD
        asset, t = candle.get("asset"), candle.get("t")
        open_s, close_s = candle.get("open"), candle.get("close")
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii()
                and open_s.isdigit() and len(open_s) <= 20):
            return HOLD
        if not (isinstance(close_s, str) and close_s.isascii()
                and close_s.isdigit() and len(close_s) <= 20):
            return HOLD
        open_price = int(open_s) / 1e12
        close_price = int(close_s) / 1e12
        if open_price <= 0 or close_price <= 0:
            return HOLD

        new_step = t != self.current_t
        if new_step:
            self.current_t = t
            self.step += 1
        self.apply_pending(asset, t, open_price)
        self.latest[asset] = close_price
        self.closes[asset].append(close_price)

        # Re-rank once per check step, on its first line. The other two
        # assets are then ranked on closes one candle old -- a negligible
        # staleness for 3-hour momentum -- while the target stays fixed
        # for the whole step. Re-ranking on every line instead lets the
        # target flip mid-step as each close lands, and acting on those
        # flips churns positions (and fees) for nothing.
        if new_step and self.step % CHECK_EVERY == 0:
            self.rerank()

        equity = self.equity()
        held = self.qty[asset] * close_price > 1e-9

        # Drawdown guard: the score multiplies by (1 - worst drawdown),
        # so a deep slide is doubly expensive. If equity falls 8% under
        # its peak, abandon the position and stay out for 8 hours rather
        # than riding a regime the gate misread all the way down.
        self.equity_peak = max(self.equity_peak, equity)
        if equity < self.equity_peak * (1.0 - DD_GUARD):
            self.target = None
            self.cooldown_until = max(self.cooldown_until,
                                      self.step + DD_COOLDOWN)

        if held and asset != self.target:
            self.pending[asset] = ("sell", 100, equity, t)
            return {"action": "sell", "pct": 100}

        if (not held and asset == self.target and equity > 0
                and self.step > self.cooldown_until):
            # Never ask for more BTC than the balance holds, reserving the
            # spend of any buy still waiting to fill: while a switch sell
            # is pending this keeps the buy fillable (or defers it a step
            # until the proceeds land), and when fully in cash it allows a
            # full-size position.
            reserved = sum(
                eq * p / 100.0
                for side, p, eq, _ in self.pending.values() if side == "buy"
            )
            pct = min(100, int((self.cash - reserved) / equity * 100))
            if pct >= 20:
                self.pending[asset] = ("buy", pct, equity, t)
                return {"action": "buy", "pct": pct}
            return HOLD

        if (not held and not self.fallback_done and self.trades == 0
                and not self.pending and self.step >= FALLBACK_STEP):
            # One filled trade is the eligibility bar; take the strongest
            # asset (or this one, if momentum is unavailable) at 20%.
            moms = {a: self.momentum(a) for a in ASSETS}
            known = {a: m for a, m in moms.items() if m is not None}
            pick = max(known, key=lambda a: known[a]) if known else asset
            if pick == asset:
                self.fallback_done = True
                self.pending[asset] = ("buy", 20, equity, t)
                return {"action": "buy", "pct": 20}

        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
