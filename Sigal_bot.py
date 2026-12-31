import asyncio
import json
import time
from collections import deque

import websockets

SYMBOL = "1HZ100V"
APP_ID = 16929
EXPIRIES = [60, 180, 300]  # test 1, 3 and 5 minutes together

ENDPOINTS = [
    f"wss://ws.derivws.com/websockets/v3?app_id={APP_ID}",
    f"wss://ws.binaryws.com/websockets/v3?app_id={APP_ID}",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36",
    "Origin": "https://app.deriv.com",
}

candles = deque(maxlen=300)       # closed 1-minute candles
current = None                    # candle still forming
pending = []                      # shadow trades being checked
stats = {e: {"wins": 0, "losses": 0} for e in EXPIRIES}
last_signal_candle = None
attempt = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

def rsi(closes, period=14):
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    return 100 - (100 / (1 + avg_gain / avg_loss))

def check_pending(price):
    now = time.time()
    for trade in list(pending):
        if now < trade["expiry_time"]:
            continue
        expiry = trade["expiry"]
        won = price > trade["entry"] if trade["direction"] == "CALL" else price < trade["entry"]
        stats[expiry]["wins" if won else "losses"] += 1
        w, l = stats[expiry]["wins"], stats[expiry]["losses"]
        print(
            f"RESULT {expiry // 60}m: {trade['direction']} {'WIN' if won else 'LOSS'} "
            f"entry {trade['entry']} exit {price} | Wins {w} Losses {l} | "
            f"Win rate {w / (w + l) * 100:.1f}%",
            flush=True,
        )
        pending.remove(trade)

def check_signal(entry_price):
    global last_signal_candle
    if len(candles) < 60:
        return
    candle_time = candles[-1]["epoch"]
    if candle_time == last_signal_candle:
        return

    closes = [c["close"] for c in candles]
    ema20 = ema(closes[-60:], 20)
    ema50 = ema(closes[-60:], 50)
    r_now = rsi(closes)
    r_prev = rsi(closes[:-1])
    last = candles[-1]
    prev = candles[-2]

    print(
        f"Candle close {last['close']} EMA20 {ema20:.2f} EMA50 {ema50:.2f} RSI {r_now:.1f}",
        flush=True,
    )

    # CALL: uptrend, pullback touched EMA20 area, bullish rejection back above it
    call_setup = (
        ema20 > ema50
        and last["close"] > ema50
        and prev["low"] <= ema20 * 1.0005
        and last["close"] > ema20
        and last["close"] > last["open"]
        and 45 <= r_now <= 65
        and r_now > r_prev
    )

    # PUT: downtrend, pullback touched EMA20 area, bearish rejection back below it
    put_setup = (
        ema20 < ema50
        and last["close"] < ema50
        and prev["high"] >= ema20 * 0.9995
        and last["close"] < ema20
        and last["close"] < last["open"]
        and 35 <= r_now <= 55
        and r_now < r_prev
    )

    direction = "CALL" if call_setup else "PUT" if put_setup else None
    if not direction:
        return

    last_signal_candle = candle_time
    for expiry in EXPIRIES:
        pending.append({
            "direction": direction,
            "entry": entry_price,
            "expiry": expiry,
            "expiry_time": time.time() + expiry,
        })
    print(f"{direction} PULLBACK signal | Price {entry_price} | RSI {r_now:.1f} | Checking 1m, 3m, 5m", flush=True)

async def run():
    global current, attempt
    while True:
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        attempt += 1
        try:
            async with websockets.connect(url, additional_headers=HEADERS) as ws:
                # Load past 1-minute candles first so we no wait 60 minutes
                await ws.send(json.dumps({
                    "ticks_history": SYMBOL,
                    "style": "candles",
                    "granularity": 60,
                    "count": 200,
                    "end": "latest",
                }))
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected to", url, flush=True)

                async for message in ws:
                    data = json.loads(message)

                    if "candles" in data:
                        candles.clear()
                        for c in data["candles"]:
                            candles.append({
                                "epoch": int(c["epoch"]),
                                "open": float(c["open"]),
                                "high": float(c["high"]),
                                "low": float(c["low"]),
                                "close": float(c["close"]),
                            })
                        print(f"Loaded {len(candles)} past candles", flush=True)
                        continue

                    if "tick" not in data:
                        continue

                    tick = data["tick"]
                    price = float(tick["quote"])
                    epoch = int(tick["epoch"])
                    minute = epoch - (epoch % 60)

                    check_pending(price)

                    if current is None:
                        current = {"epoch": minute, "open": price, "high": price, "low": price, "close": price}
                    elif minute > current["epoch"]:
                        candles.append(current)
                        current = {"epoch": minute, "open": price, "high": price, "low": price, "close": price}
                        check_signal(price)
                    else:
                        current["high"] = max(current["high"], price)
                        current["low"] = min(current["low"], price)
                        current["close"] = price

        except Exception as e:
            print("Reconnecting...", e, flush=True)
            await asyncio.sleep(10)

asyncio.run(run())
