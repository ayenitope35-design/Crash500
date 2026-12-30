import asyncio
import json
import time
from collections import deque

import websockets

SYMBOL = "1HZ100V"
APP_ID = 16929
EXPIRY_SECONDS = 300

ENDPOINTS = [
    f"wss://ws.derivws.com/websockets/v3?app_id={APP_ID}",
    f"wss://ws.binaryws.com/websockets/v3?app_id={APP_ID}",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36",
    "Origin": "https://app.deriv.com",
}

prices = deque(maxlen=1000)
tick_count = 0
wins = 0
losses = 0
pending = None
attempt = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

def rsi(values, period=14):
    gains = []
    losses_list = []
    for i in range(1, len(values)):
        diff = values[i] - values[i - 1]
        gains.append(max(diff, 0))
        losses_list.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses_list[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

async def run():
    global tick_count, wins, losses, pending, attempt

    while True:
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        attempt += 1

        try:
            async with websockets.connect(url, additional_headers=HEADERS) as ws:
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected to", url, flush=True)
                print("Subscribed to", SYMBOL, flush=True)

                async for message in ws:
                    data = json.loads(message)
                    if "tick" not in data:
                        continue

                    price = float(data["tick"]["quote"])
                    prices.append(price)
                    tick_count += 1

                    if len(prices) < 301:
                        if tick_count % 20 == 0:
                            print(f"Warming up {len(prices)}/301 Price: {price}", flush=True)
                        continue

                    history = list(prices)
                    previous = history[:-1]
                    high = max(previous[-300:])
                    low = min(previous[-300:])
                    current_rsi = rsi(history)
                    e50 = ema(history[-300:], 50)
                    e200 = ema(history[-300:], 200)

                    if tick_count % 20 == 0:
                        print(
                            f"Price: {price} High: {high} Low: {low} "
                            f"RSI: {current_rsi:.1f} EMA50: {e50:.2f} EMA200: {e200:.2f}",
                            flush=True,
                        )

                    if pending:
                        if time.time() >= pending["expiry"]:
                            entry = pending["entry"]
                            direction = pending["direction"]
                            won = price > entry if direction == "CALL" else price < entry
                            if won:
                                wins += 1
                            else:
                                losses += 1
                            total = wins + losses
                            print(
                                f"RESULT: {direction} {'WIN' if won else 'LOSS'} "
                                f"entry {entry} exit {price} | Wins {wins} Losses {losses} | "
                                f"Win rate {wins / total * 100:.1f}%",
                                flush=True,
                            )
                            pending = None
                        continue

                    buf = price * 0.00015
                    range_ok = (high - low) > price * 0.0002
                    body = abs(price - history[-2])
                    up = price > e200 and e50 > e200 + 0.2
                    down = e200 > price and e200 > e50 + 0.2

                    if up and price > high + buf and current_rsi > 55 and range_ok:
                        pending = {
                            "direction": "CALL",
                            "entry": price,
                            "expiry": time.time() + EXPIRY_SECONDS,
                        }
                        print(
                            f"CALL BREAKOUT signal | Price: {price} | High: {high} | "
                            f"Low: {low} | RSI: {current_rsi:.1f} | "
                            f"EMA50: {e50:.2f} | EMA200: {e200:.2f}",
                            flush=True,
                        )

                    elif down and price < low - buf and current_rsi < 45 and range_ok:
                        pending = {
                            "direction": "PUT",
                            "entry": price,
                            "expiry": time.time() + EXPIRY_SECONDS,
                        }
                        print(
                            f"PUT BREAKOUT signal | Price: {price} | High: {high} | "
                            f"Low: {low} | RSI: {current_rsi:.1f} | "
                            f"EMA50: {e50:.2f} | EMA200: {e200:.2f}",
                            flush=True,
                        )

        except Exception as e:
            print("Reconnecting...", e, flush=True)
            await asyncio.sleep(10)
