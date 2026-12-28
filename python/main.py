"""Five-minute, long-only FX strategy for predicted-forex-week-01."""

import json
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, ROUND_DOWN
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


SYMBOLS = ("EUR-USD.KRAKEN", "GBP-USD.KRAKEN", "AUD-USD.KRAKEN", "USD-CAD.KRAKEN")
NY = ZoneInfo("America/New_York")
CENT = Decimal("0.01")
ACTIVITY = Decimal(25)


def log(message):
    print(datetime.now(timezone.utc).isoformat(), message, flush=True)


def market_open():
    now = datetime.now(NY)
    minute = now.hour * 60 + now.minute
    week_minute = now.weekday() * 1440 + minute
    return not (1015 <= minute < 1035 or 3 * 1440 + 1020 <= week_minute < 6 * 1440 + 1020)


def request_json(url, key=None, payload=None):
    headers = {"Accept": "application/json", "User-Agent": "FH6-forex-week-01"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
        headers["Content-Type"] = "application/json"
    data = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(url, data=data, headers=headers), timeout=20) as response:
        return json.load(response, parse_float=Decimal)


def prices():
    pairs = ",".join(symbol[:7].replace("-", "") for symbol in SYMBOLS)
    doc = request_json(f"https://api.kraken.com/0/public/Ticker?assetVersion=1&pair={pairs}")
    if not doc.get("result"):
        raise ValueError(f"Kraken: {doc.get('error') or 'missing tickers'}")
    quotes = {}
    for symbol in SYMBOLS:
        ticker = doc["result"].get(symbol[:7].replace("-", "/"))
        if not ticker:
            continue
        try:
            ask, bid = Decimal(ticker["a"][0]), Decimal(ticker["b"][0])
            if ask.is_finite() and bid.is_finite() and 0 < bid <= ask:
                quotes[symbol] = (ask + bid) / 2
        except (DecimalException, KeyError, IndexError, TypeError):
            continue
    return quotes


def bullish(samples):
    return 3 * sum(samples[-4:]) > sum(samples[-12:]) * Decimal("1.0003")


class Bot:
    def __init__(self):
        self.key = os.getenv("CT_API_KEY", "").strip()
        self.commit = os.getenv("RACE_COMMIT8", "").strip().lower()
        if not self.key or not re.fullmatch("[0-9a-f]{8}", self.commit):
            raise SystemExit("Set CT_API_KEY and an eight-hex-digit RACE_COMMIT8")
        self.base = (os.getenv("PREDICTED_API_URL") or os.getenv("CT_API_URL")
                     or "https://api.predicted.gg").rstrip("/")
        self.interval = max(300, int(os.getenv("POLL_INTERVAL_SEC", "300")))
        self.path = Path.home() / ".local/state/predicted-forex-week-01" / f"{self.commit}.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            "history": {}, "blocked": {}, "side": "buy", "cursor": 0, "seq": 0,
        }

    def save(self):
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state))
        temp.replace(self.path)

    def api(self, path, payload=None):
        return request_json(self.base + path, self.key, payload)

    def submit(self, symbol, side, amount):
        if symbol in self.rejected or amount <= 0:
            return False
        if side == "buy" and self.state["blocked"].get(symbol, 0) > time.time():
            return False
        self.state["seq"] = max(time.time_ns() // 1000, self.state["seq"] + 1)
        self.save()
        tag = f"mf1.{self.commit}.{self.state['seq']}"
        field = "notional" if side == "buy" else "qty"
        order = {"symbol": symbol, "asset_class": "fx", "side": side, "type": "market",
                 "time_in_force": "gtc", "client_order_id": tag, field: format(amount, "f")}
        if not market_open():
            return False
        try:
            result = self.api("/v1/orders", order)
        except HTTPError as error:
            if not 400 <= error.code < 500:
                raise
            self.rejected.add(symbol)
            self.state["blocked"][symbol] = time.time() + 21600
            self.save()
            detail = error.read(512).decode(errors="replace").replace(self.key, "[redacted]")
            log(f"{symbol} {tag} HTTP {error.code}: {detail[:200]!r}; buys paused 6h")
            return False
        status = (result.get("order") or {}).get("status", "accepted")
        log(f"{tag} {symbol} {side} {field}={amount} {status}")
        return True

    def tick(self):
        if not market_open():
            log("Market closed; skipping tick")
            return
        self.rejected = set()
        equity = Decimal(self.api("/v1/account")["equity"])
        if not equity.is_finite() or equity <= 0:
            raise ValueError("Invalid equity")
        holdings = {symbol: Decimal(0) for symbol in SYMBOLS}
        for item in self.api("/v1/positions")["items"]:
            if item["symbol"] in holdings and item.get("asset_class", "fx") == "fx":
                holdings[item["symbol"]] += Decimal(item["qty"])

        target = equity * Decimal("0.02")
        ceiling = equity * Decimal("0.025")
        now = time.time()
        units, goals = {}, {}
        last_good = self.state.setdefault("last_good", {})
        for symbol, mid in prices().items():
            qty = holdings[symbol]
            if not qty.is_finite() or qty < 0 or not mid.is_finite() or mid <= 0:
                continue
            history = self.state["history"].setdefault(symbol, [])
            previous = last_good.get(symbol, history[-1][1] if history else None)
            if previous is not None:
                reference = Decimal(previous)
                if not reference / 10 <= mid <= reference * 10:
                    continue
            last_good[symbol] = str(mid)
            unit = Decimal(1) if symbol == "USD-CAD.KRAKEN" else mid
            units[symbol] = unit
            if history and now - history[-1][0] > 4 * self.interval:
                history.clear()
            if not history or now - history[-1][0] >= self.interval:
                history.append([now, str(mid)])
                del history[:-12]
            if len(history) == 12:
                goals[symbol] = target if bullish([Decimal(row[1]) for row in history]) else Decimal(0)
            else:
                goals[symbol] = min(qty * unit, target)
        self.save()

        cursor = self.state["cursor"]
        rotation = SYMBOLS[cursor:] + SYMBOLS[:cursor]
        preferred = self.state["side"]
        for side in (preferred, "sell" if preferred == "buy" else "buy"):
            if self.activity(rotation, side, units, holdings, goals, target, ceiling):
                break
        else:
            log("No eligible activity order")

        for symbol, unit in units.items():
            qty = holdings[symbol]
            delta = goals[symbol] - qty * unit
            if delta > 0:
                size = min(delta, ceiling - qty * unit).quantize(CENT, rounding=ROUND_DOWN)
                self.submit(symbol, "buy", size)
            elif delta < 0:
                size = qty if not goals[symbol] else min(qty, (-delta / unit).quantize(CENT, rounding=ROUND_DOWN))
                self.submit(symbol, "sell", size)

    def activity(self, rotation, side, units, holdings, goals, target, ceiling):
        for symbol in rotation:
            if symbol not in units or symbol in self.rejected:
                continue
            unit, qty = units[symbol], holdings[symbol]
            if not qty.is_finite() or qty < 0:
                continue
            value = qty * unit
            if side == "buy":
                if value > goals[symbol] or value + ACTIVITY > min(target, ceiling):
                    continue
                amount = ACTIVITY.quantize(CENT)
            else:
                if qty == 0:
                    continue
                amount = min(qty, (ACTIVITY / unit).quantize(CENT, rounding=ROUND_DOWN))
                if amount <= 0:
                    continue
            if not self.submit(symbol, side, amount):
                continue
            index = SYMBOLS.index(symbol)
            if side == "buy":
                goals[symbol] = max(value, goals[symbol] - amount)
                self.state.update(side="sell", cursor=index)
            else:
                holdings[symbol] -= amount
                goals[symbol] = min(goals[symbol], holdings[symbol] * unit)
                self.state.update(side="buy", cursor=(index + 1) % len(SYMBOLS))
            self.save()
            return True
        return False


def main():
    bot = Bot()
    log(f"FX only; commit={bot.commit} interval={bot.interval}s")
    while True:
        try:
            bot.tick()
        except Exception as error:
            detail = str(error).replace(bot.key, "[redacted]")
            log(f"Tick interrupted: {detail[:240]!r}")
        if os.getenv("ONCE") == "1":
            return
        time.sleep(bot.interval)


if __name__ == "__main__":
    main()
