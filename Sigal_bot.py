import asyncio
import json
import time
from collections import deque

import websockets

SYMBOL = "1HZ100V"  # keep your symbol if different
APP_ID = 1089
EXPIRY_SECONDS = 300

prices = deque(maxlen=1000)
tick_count = 0
wins = 0
losses = 0
pending = None  # {"direction": "CALL"/"PUT", "entry": float, "expiry": float}
call_confirm = 0
put_confirm = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

def rsi(values, period=14):
    gains, losses_ = [], []
    for i in range(1, len(values)):
        diff = values[i] - values[i - 1]
        gains.append(max(diff, 0))
        losses_.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses_[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

async def run():
    global tick_count, wins, losses, pending, call_confirm, put_confirm

    while True:
        try:
            async with websockets.connect(
                f"wss://ws.binaryws.com/websockets/v3?app_id={APP_ID}"
            ) as ws:
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected, subscribed to", SYMBOL, flush=True)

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
                    ema50 = ema(history[-300:], 50)
                    ema200 = ema(history[-300:], 200)

                    if tick_count % 20 == 0:
                        print(
                            f"Price: {price} High: {high} Low: {low} "
                            f"RSI: {current_rsi:.1f} EMA50: {ema50:.2f} EMA200: {ema200:.2f}",
                            flush=True,
                        )

                    # Check pending result
                    if pending and time.time() >= pending["expiry"]:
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
                        call_confirm = 0
                        put_confirm = 0
                        continue

                    if pending:
                        continue

                    # Filters
                    buffer = price * 0.00015          # 0.015% beyond the level
                    range_size = high - low
                    range_ok = range_size > price * 0.001  # skip tight ranges
                    uptrend = price > ema200 and ema50 > ema200
                    downtrend = price < ema200 and ema50 < ema200

                    call_setup = (
                        range_ok and uptrend
                        and price > high + buffer
                        and 55 <= current_rsi <= 75
                    )
                    put_setup = (
                        range_ok and downtrend
                        and price < low - buffer
                        and 25 <= current_rsi <= 45
                    )

                    call_confirm = call_confirm + 1 if call_setup else 0
                    put_confirm = put_confirm + 1 if put_setup else 0

                    if call_confirm >= 15:
                        pending = {
                            "direction": "CALL",
                            "entry": price,
                            "expiry": time.time() + EXPIRY_SECONDS,
                        }
                        print(
                            f"CALL BREAKOUT signal | Price: {price} | High: {high} | "
                            f"Low: {low} | RSI: {current_rsi:.1f} | EMA50: {ema50:.2f} | EMA200: {ema200:.2f}",
                            flush=True,
                        )
                        call_confirm = 0

                    elif put_confirm >= 15:
                        pending = {
                            "direction": "PUT",
                            "entry": price,
                            "expiry": time.time() + EXPIRY_SECONDS,
                        }
                        print(
                            f"PUT BREAKOUT signal | Price: {price} | High: {high} | "
                            f"Low: {low} | RSI: {current_rsi:.1f} | EMA50: {ema50:.2f} | EMA200: {ema200:.2f}",
                            flush=True,
                        )
                        put_confirm = 0

        except Exception as e:
            print("Reconnecting...", e, flush=True)
            await asyncio.sleep(3)

asyncio.run(run())
