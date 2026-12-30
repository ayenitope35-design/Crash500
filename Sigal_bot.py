import asyncio
import json
import time
from collections import deque
import websockets

SYMBOL = "1HZ100V"
APP_ID = 16929
EXPIRY = 300

URLS = [
    URLS = [
    "wss://api.derivws.com/trading/v1/options/ws/public",
    "wss://api.derivws.com/trading/v1/options/ws/public",
]
]
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Origin": "https://app.deriv.com",
}

prices = deque(maxlen=1000)
state = {"ticks": 0, "wins": 0, "losses": 0}
state["pending"] = None
state["call_c"] = 0
state["put_c"] = 0
state["attempt"] = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

def rsi(values):
    gains = 0
    losses = 0
    recent = values[-15:]
    for i in range(1, len(recent)):
        diff = recent[i] - recent[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses += -diff
    if losses == 0:
        return 100.0
    rs = (gains / 14) / (losses / 14)
    return 100 - (100 / (1 + rs))

def check_signal(price, high, low, r, e50, e200):
    buffer = price * 0.00015
    range_ok = (high - low) > price * 0.001
    up = price > e200 and e50 > e200
    down = e200 > price and e200 > e50

    call_ok = range_ok and up
    call_ok = call_ok and price > high + buffer
    call_ok = call_ok and r >= 55 and r <= 75

    put_ok = range_ok and down
    put_ok = put_ok and low - buffer > price
    put_ok = put_ok and r >= 25 and r <= 45

    if call_ok:
        state["call_c"] += 1
    else:
        state["call_c"] = 0

    if put_ok:
        state["put_c"] += 1
    else:
        state["put_c"] = 0

    if state["call_c"] >= 15:
        state["pending"] = ("CALL", price, time.time() + EXPIRY)
        state["call_c"] = 0
        print("CALL BREAKOUT signal | Price:", price, flush=True)
        print("High:", high, "Low:", low, "RSI:", round(r, 1), flush=True)

    if state["put_c"] >= 15:
        state["pending"] = ("PUT", price, time.time() + EXPIRY)
        state["put_c"] = 0
        print("PUT BREAKOUT signal | Price:", price, flush=True)
        print("High:", high, "Low:", low, "RSI:", round(r, 1), flush=True)

def on_tick(price):
    prices.append(price)
    state["ticks"] += 1

    if len(prices) < 301:
        if state["ticks"] % 20 == 0:
            print("Warming up", len(prices), "/301 Price:", price, flush=True)
        return

    history = list(prices)
    previous = history[:-1]
    high = max(previous[-300:])
    low = min(previous[-300:])
    r = rsi(history)
    e50 = ema(history[-300:], 50)
    e200 = ema(history[-300:], 200)

    if state["ticks"] % 20 == 0:
        print("Price:", price, "High:", high, "Low:", low, flush=True)
        print("RSI:", round(r, 1), "EMA50:", round(e50, 2), "EMA200:", round(e200, 2), flush=True)

    pending = state["pending"]
    if pending is not None:
        direction, entry, expiry = pending
        if time.time() >= expiry:
            won = price > entry
            if direction == "PUT":
                won = entry > price
            if won:
                state["wins"] += 1
                result = "WIN"
            else:
                state["losses"] += 1
                result = "LOSS"
            total = state["wins"] + state["losses"]
            rate = state["wins"] / total * 100
            print("RESULT:", direction, result, "entry", entry, "exit", price, flush=True)
            print("Wins", state["wins"], "Losses", state["losses"], "Win rate", round(rate, 1), flush=True)
            state["pending"] = None
        return

    check_signal(price, high, low, r, e50, e200)

async def run():
    while True:
        url = URLS[state["attempt"] % 2]
        state["attempt"] += 1
        try:
            async with websockets.connect(url, additional_headers=HEADERS) as ws:
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected. Subscribed to", SYMBOL, flush=True)
                async for message in ws:
                    data = json.loads(message)
                    if "tick" in data:
                        on_tick(float(data["tick"]["quote"]))
        except Exception as e:
            print("Reconnecting...", e, flush=True)
            await asyncio.sleep(10)

asyncio.run(run())
