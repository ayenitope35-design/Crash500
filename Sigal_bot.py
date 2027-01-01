import asyncio
import json
import time
from collections import deque

import websockets

SYMBOL = "CRASH500"
APP_ID = 1089
EXPIRIES = [60, 180]  # test 1 and 3 minutes together
SIGNAL_COOLDOWN = 180  # wait 3 minutes before another signal

ENDPOINTS = [
    "wss://api.derivws.com/trading/v1/options/ws/public",
]

candles = deque(maxlen=300)       # closed 1-minute candles
current = None                    # candle still forming
pending = []                      # shadow trades being checked
stats = {
    signal_type: {e: {"wins": 0, "losses": 0} for e in EXPIRIES}
    for signal_type in ("PULLBACK", "TREND")
}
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
        signal_type = trade["signal_type"]
        won = price > trade["entry"] if trade["direction"] == "CALL" else price < trade["entry"]
        stats[signal_type][expiry]["wins" if won else "losses"] += 1
        w = stats[signal_type][expiry]["wins"]
        l = stats[signal_type][expiry]["losses"]
        print(
            f"RESULT {expiry // 60}m: {trade['direction']} {signal_type} "
            f"{'WIN' if won else 'LOSS'} "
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
    if last_signal_candle is not None and candle_time - last_signal_candle < SIGNAL_COOLDOWN:
        return

    closes = [c["close"] for c in candles]
    ema20 = ema(closes[-60:], 20)
    ema50 = ema(closes[-60:], 50)
    r_now = rsi(closes)
    r_prev = rsi(closes[:-1])
    last = candles 
    prev = candles[-2]

    print(
        f"Candle close {last['close']} EMA20 {ema20:.2f} EMA50 {ema50:.2f} RSI {r_now:.1f}",
        flush=True,
    )

    call_setup = (
        ema20 > ema50
        and last["close"] > ema50
        and prev["low"] <= ema20 * 1.0005
        and last["close"] > ema20
        and last["close"] > last["open"]
        and 45 <= r_now <= 65
        and r_now > r_prev
    )

    put_setup = (
        ema20 < ema50
        and last["close"] < ema50
        and prev["high"] >= ema20 * 0.9995
        and last["close"] < ema20
        and last["close"] < last["open"]
        and 35 <= r_now <= 55
        and r_now < r_prev
    )

    call_trend = (
        ema20 > ema50
        and last["close"] > ema20
        and last["close"] <= ema20 * 1.0015
        and last["close"] > last["open"]
        and last["close"] > prev["close"]
        and 55 <= r_now <= 68
        and r_now > r_prev
    )

    put_trend = (
        ema20 < ema50
        and last["close"] < ema20
        and last["close"] >= ema20 * 0.9985
        and last["close"] < last["open"]
        and last["close"] < prev["close"]
        and 32 <= r_now <= 45
        and r_now < r_prev
    )

    if call_setup or put_setup:
        signal_type = "PULLBACK"
        direction = "CALL" if call_setup else "PUT"
    elif call_trend or put_trend:
        signal_type = "TREND"
        direction = "CALL" if call_trend else "PUT"
    else:
        return

    last_signal_candle = candle_time
    for expiry in EXPIRIES:
        pending.append({
            "direction": direction,
            "signal_type": signal_type,
            "entry": entry_price,
            "expiry": expiry,
            "expiry_time": time.time() + expiry,
        })
    print(
        f"{direction} {signal_type} signal | Price {entry_price} | "
        f"RSI {r_now:.1f} | Checking 1m, 3m",
        flush=True,
    )

async def run():
    global current, attempt
    while True:
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        attempt += 1
        try:
            async with websockets.connect(
                url,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=10,
            ) as ws:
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

                    if "error" in data:
                        print("Deriv error:", data["error"].get("message", data["error"]), flush=True)
                        continue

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
                        import traceback; traceback.print_exc()
            await asyncio.sleep(10)

asyncio.run(run())
