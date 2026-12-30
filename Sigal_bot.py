
import asyncio
import json
import time
from collections import deque

import websockets

SYMBOL = "1HZ100V"
EXPIRY_SECONDS = 300
COOLDOWN_SECONDS = 60

ENDPOINTS = [
    "wss://api.derivws.com/trading/v1/options/ws/public",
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
call_confirm = 0
put_confirm = 0
attempt = 0
cooldown_until = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values:
        result = v * k + result * (1 - k)
    return result

def rsi(values, period=14):
    gains = []
    losses_ = []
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
    global tick_count, wins, losses, pending
    global call_confirm, put_confirm, attempt, cooldown_until

    while True:
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        attempt += 1
        try:
            async with websockets.connect(
                url,
                additional_headers=HEADERS,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5,
            ) as ws:
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected to", url, flush=True)
                print("Subscribed to", SYMBOL, flush=True)
                print("V2 tighter filters active", flush=True)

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
                    momentum = price - history[-60]

                    if tick_count % 20 == 0:
                        print(
                            f"Price: {price} High: {high} Low: {low} "
                            f"RSI: {current_rsi:.1f} EMA50: {ema50:.2f} "
                            f"EMA200: {ema200:.2f} Mom60: {momentum:.2f}",
                            flush=True,
                        )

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
                        cooldown_until = time.time() + COOLDOWN_SECONDS
                        continue

                    if pending or time.time() < cooldown_until:
                        continue

                    buffer = price * 0.00030
                    range_ok = (high - low) > price * 0.0012
                    uptrend = price > ema200 and ema50 > ema200
                    downtrend = price < ema200 and ema50 < ema200
                    not_overextended = abs(price - ema50) < price * 0.004

                    call_setup = (
                        range_ok and uptrend and not_overextended
                        and price > high + buffer
                        and 58 <= current_rsi <= 68
                        and momentum > 0
                    )
                    put_setup = (
                        range_ok and downtrend and not_overextended
                        and price < low - buffer
                        and 32 <= current_rsi <= 42
                        and momentum < 0
                    )

                    call_confirm = call_confirm + 1 if call_setup else 0
                    put_confirm = put_confirm + 1 if put_setup else 0

                    if call_confirm >= 25:
                        pending = {
                            "direction": "CALL",
                            "entry": price,
                            "expiry": time.time() + EXPIRY_SECONDS,
                        }
                        print(
                            f"CALL BREAKOUT signal | Price: {price} | High: {high} | "
                            f"Low: {low} | RSI: {current_rsi:.1f} | "
                            f"EMA50: {ema50:.2f} | EMA200: {ema200:.2f}",
                            flush=True,
                        )
                        call_confirm = 0
                    elif put_confirm >= 25:
                        pending = {
                            "direction": "PUT",
                            "entry": price,
                            "expiry": time.time() + EXPIRY_SECONDS,
                        }
                        print(
                            f"PUT BREAKOUT signal | Price: {price} | High: {high} | "
                            f"Low: {low} | RSI: {current_rsi:.1f} | "
                            f"EMA50: {ema50:.2f} | EMA200: {ema200:.2f}",
                            flush=True,
                        )
                        put_confirm = 0

        except Exception as e:
            print("Reconnecting...", e, flush=True)
            await asyncio.sleep(5)

asyncio.run(run())
