import asyncio
import json
import time
from collections import deque

import websockets

SYMBOL = "CRASH500"
APP_ID = 16929
EXPIRIES = [60, 180]  # test 1 and 3 minutes together
SIGNAL_COOLDOWN = 180  # wait 3 minutes before another signal

ENDPOINTS = [
    f"wss://ws.derivws.com/websockets/v3?app_id={APP_ID}",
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
