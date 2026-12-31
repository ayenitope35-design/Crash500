import asyncio
import json
import math
import os
from collections import deque

import websockets

# ================= SETTINGS =================
SYMBOL = "1HZ100V"
APP_ID = os.getenv("DERIV_APP_ID", "1089")
WS_URL = f"wss://api.derivws.com/websockets/v3?app_id={APP_ID}"

LOOKBACK = 150          # was 301
EXCLUDE_RECENT = 10     # do not include newest ticks in high/low
CONFIRM_TICKS = 8       # was 25
EXPIRY_TICKS = 60
COOLDOWN_TICKS = 120

EMA_FAST = 20
EMA_SLOW = 50
RSI_PERIOD = 14

CALL_RSI_MIN = 52
CALL_RSI_MAX = 78
PUT_RSI_MIN = 22
PUT_RSI_MAX = 48

BUFFER_MULTIPLIER = 0.35  # breakout buffer based on recent volatility
# ============================================

prices = deque(maxlen=500)
tick_count = 0

candidate = None        # "CALL" or "PUT"
candidate_count = 0
candidate_level = None

pending = None          # paper trade waiting for expiry
cooldown_until = 0

wins = 0
losses = 0

def ema(values, period):
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = value * k + result * (1 - k)
    return result

def rsi(values, period=14):
    if len(values) <= period:
        return None
    gains = []
    losses_list = []
    for i in range(1, len(values)):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0))
        losses_list.append(max(-change, 0))

    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses_list[-period:]) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def volatility_buffer(values):
    if len(values) < 30:
        return 0.5
    changes = [abs(values[i] - values[i - 1]) for i in range(1, len(values))]
    avg_change = sum(changes[-50:]) / min(50, len(changes))
    return max(0.30, avg_change * BUFFER_MULTIPLIER * 10)

def reset_candidate():
    global candidate, candidate_count, candidate_level
    candidate = None
    candidate_count = 0
    candidate_level = None

async def handle_price(price):
    global tick_count, candidate, candidate_count, candidate_level
    global pending, cooldown_until, wins, losses

    prices.append(price)
    tick_count += 1
    values = list(prices)

    # Check paper trade result
    if pending and tick_count >= pending["expiry_tick"]:
        direction = pending["direction"]
        entry = pending["entry"]

        won = price > entry if direction == "CALL" else price < entry
        if won:
            wins += 1
            result = "WIN"
        else:
            losses += 1
            result = "LOSS"

        print(
            f"RESULT {result} | {direction} | Entry: {entry:.2f} | "
            f"Exit: {price:.2f} | Wins: {wins} Losses: {losses}",
            flush=True,
        )
        pending = None
        cooldown_until = tick_count + COOLDOWN_TICKS
        reset_candidate()

    if len(values) < LOOKBACK + EXCLUDE_RECENT:
        if tick_count % 20 == 0:
            print(
                f"Warming up {len(values)}/{LOOKBACK + EXCLUDE_RECENT} "
                f"Price: {price:.2f}",
                flush=True,
            )
        return

    # Previous range, excluding newest ticks
    range_values = values[-(LOOKBACK + EXCLUDE_RECENT):-EXCLUDE_RECENT]
    high = max(range_values)
    low = min(range_values)

    fast = ema(values, EMA_FAST)
    slow = ema(values, EMA_SLOW)
    current_rsi = rsi(values, RSI_PERIOD)
    buffer_value = volatility_buffer(values)

    if tick_count % 20 == 0:
        print(
            f"Price: {price:.2f} | High: {high:.2f} | Low: {low:.2f} | "
            f"EMA20: {fast:.2f} | EMA50: {slow:.2f} | "
            f"RSI: {current_rsi:.1f} | Buffer: {buffer_value:.2f} | "
            f"Candidate: {candidate} {candidate_count}/{CONFIRM_TICKS}",
            flush=True,
        )

    if pending or tick_count < cooldown_until:
        return

    call_setup = (
        price > high + buffer_value
        and fast > slow
        and CALL_RSI_MIN <= current_rsi <= CALL_RSI_MAX
    )

    put_setup = (
        price < low - buffer_value
        and fast < slow
        and PUT_RSI_MIN <= current_rsi <= PUT_RSI_MAX
    )

    if call_setup:
        if candidate == "CALL":
            candidate_count += 1
        else:
            candidate = "CALL"
            candidate_count = 1
            candidate_level = high
    elif put_setup:
        if candidate == "PUT":
            candidate_count += 1
        else:
            candidate = "PUT"
            candidate_count = 1
            candidate_level = low
    else:
        # Small pullback should not immediately kill a real breakout.
        # Only reset if price returns well inside the range.
        if candidate == "CALL" and price < candidate_level:
            reset_candidate()
        elif candidate == "PUT" and price > candidate_level:
            reset_candidate()
        return

    if candidate_count >= CONFIRM_TICKS:
        direction = candidate
        pending = {
            "direction": direction,
            "entry": price,
            "expiry_tick": tick_count + EXPIRY_TICKS,
        }
        print(
            f"{direction} BREAKOUT | Entry: {price:.2f} | "
            f"Level: {candidate_level:.2f} | RSI: {current_rsi:.1f} | "
            f"Expiry: {EXPIRY_TICKS} ticks",
            flush=True,
        )
        reset_candidate()

async def run():
    print("V3 looser filters active", flush=True)
    print(
        f"Symbol: {SYMBOL} | Lookback: {LOOKBACK} | "
        f"Confirm: {CONFIRM_TICKS} ticks",
        flush=True,
    )

    while True:
        try:
            print(f"Connecting to {WS_URL}", flush=True)
            async with websockets.connect(
                WS_URL,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=5,
            ) as ws:
                print("Connected", flush=True)
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print(f"Subscribed to {SYMBOL}", flush=True)

                async for message in ws:
                    data = json.loads(message)

                    if "error" in data:
                        print(f"Deriv error: {data['error']}", flush=True)
                        continue

                    tick = data.get("tick")
                    if tick and "quote" in tick:
                        await handle_price(float(tick["quote"]))

        except Exception as e:
            print(f"Reconnecting... {e}", flush=True)
            await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(run())
