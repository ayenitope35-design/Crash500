
import asyncio
import json
from collections import deque
import websockets

SYMBOL = "1HZ100V"
WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"
LOOKBACK = 150
EXCLUDE_RECENT = 10
CONFIRM_TICKS = 8
EXPIRY_TICKS = 60
COOLDOWN_TICKS = 120

prices = deque(maxlen=500)
tick_count = 0
candidate = None
candidate_count = 0
candidate_level = 0.0
pending = None
cooldown_until = 0
wins = 0
losses = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = value * k + result * (1 - k)
    return result

def rsi(values, period=14):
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
    return 100 - (100 / (1 + avg_gain / avg_loss))

def reset_candidate():
    global candidate, candidate_count
    candidate = None
    candidate_count = 0

def handle_price(price):
    global tick_count, candidate, candidate_count, candidate_level
    global pending, cooldown_until, wins, losses
    prices.append(price)
    tick_count += 1
    values = list(prices)
    if pending is not None and tick_count >= pending[2]:
        direction = pending[0]
        entry = pending[1]
        won = price > entry if direction == "CALL" else price < entry
        wins += 1 if won else 0
        losses += 0 if won else 1
        print(f"RESULT {'WIN' if won else 'LOSS'} | {direction} | Entry: {entry:.2f} | Exit: {price:.2f} | Wins: {wins} Losses: {losses}", flush=True)
        pending = None
        cooldown_until = tick_count + COOLDOWN_TICKS
        reset_candidate()
    if len(values) < LOOKBACK + EXCLUDE_RECENT:
        if tick_count % 20 == 0:
            print(f"Warming up {len(values)}/{LOOKBACK + EXCLUDE_RECENT} Price: {price:.2f}", flush=True)
        return
    range_values = values[-(LOOKBACK + EXCLUDE_RECENT):-EXCLUDE_RECENT]
    high = max(range_values)
    low = min(range_values)
    fast = ema(values, 20)
    slow = ema(values, 50)
    current_rsi = rsi(values)
    changes = [abs(values[i] - values[i - 1]) for i in range(1, len(values))]
    buffer_value = max(0.30, sum(changes[-50:]) / 50 * 3.5)
    if tick_count % 20 == 0:
        print(f"Price: {price:.2f} | High: {high:.2f} | Low: {low:.2f} | EMA20: {fast:.2f} | EMA50: {slow:.2f} | RSI: {current_rsi:.1f} | Buffer: {buffer_value:.2f} | Candidate: {candidate} {candidate_count}/{CONFIRM_TICKS}", flush=True)
    if pending is not None or tick_count < cooldown_until:
        return
    call_setup = price > high + buffer_value and fast > slow and 52 <= current_rsi <= 78
    put_setup = price < low - buffer_value and fast < slow and 22 <= current_rsi <= 48
    direction = "CALL" if call_setup else "PUT" if put_setup else None
    if direction is None:
        if candidate == "CALL" and price < candidate_level:
            reset_candidate()
        if candidate == "PUT" and price > candidate_level:
            reset_candidate()
        return
    if candidate == direction:
        candidate_count += 1
    else:
        candidate = direction
        candidate_count = 1
        candidate_level = high if direction == "CALL" else low
    if candidate_count >= CONFIRM_TICKS:
        pending = (direction, price, tick_count + EXPIRY_TICKS)
        print(f"{direction} BREAKOUT | Entry: {price:.2f} | Level: {candidate_level:.2f} | RSI: {current_rsi:.1f} | Expiry: {EXPIRY_TICKS} ticks", flush=True)
        reset_candidate()

async def run():
    print("V3 looser filters active", flush=True)
    while True:
        try:
            print(f"Connecting to {WS_URL}", flush=True)
            async with websockets.connect(WS_URL, ping_interval=20, ping_timeout=20, close_timeout=5) as ws:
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
                        handle_price(float(tick["quote"]))
        except Exception as e:
            print(f"Reconnecting... {e}", flush=True)
            await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(run())
