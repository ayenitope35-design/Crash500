import asyncio
import json
import websockets
from collections import deque

APP_ID = "1089"
SYMBOL = "frxXAUUSD"   # <-- change this to your old symbol if different
EXPIRY_SECONDS = 300   # 5 minutes
CONFIRM_TICKS = 5

prices = deque(maxlen=1000)
wins = 0
losses = 0
pending = None
call_count = 0
put_count = 0
tick_count = 0

def ema(data, period):
    k = 2 / (period + 1)
    value = data[0]
    for p in data[1:]:
        value = p * k + value * (1 - k)
    return value

def rsi(data, period=14):
    gains = []
    losses_list = []
    for i in range(1, period + 1):
        diff = data[-i] - data[-i - 1]
        gains.append(max(diff, 0))
        losses_list.append(max(-diff, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses_list) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

async def run():
    global wins, losses, pending, call_count, put_count, tick_count

    url = f"wss://ws.derivws.com/websockets/v3?app_id={APP_ID}"

    while True:
        try:
            async with websockets.connect(url) as ws:
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected. Warming up...", flush=True)

                async for message in ws:
                    data = json.loads(message)

                    if "tick" not in data:
                        continue

                    price = float(data["tick"]["quote"])
                    epoch = int(data["tick"]["epoch"])
                    prices.append(price)
                    tick_count += 1

                    if len(prices) < 301:
                        if tick_count % 20 == 0:
                            print(f"Warming up {len(prices)}/301 Price {price}", flush=True)
                        continue

                    if len(prices) == 301:
                        print("Warmup done", flush=True)

                    data_list = list(prices)
                    e50 = ema(data_list, 50)
                    e200 = ema(data_list, 200)
                    r = rsi(data_list)

                    window = data_list[-315:-15]
                    high = max(window)
                    low = min(window)
                    buf = price * 0.00015

                    # Check pending result
                    if pending and epoch >= pending["expiry"]:
                        direction = pending["direction"]
                        entry = pending["entry"]
                        if direction == "CALL":
                            won = price > entry
                        else:
                            won = price < entry

                        if won:
                            wins += 1
                            result = "WIN"
                        else:
                            losses += 1
                            result = "LOSS"

                        total = wins + losses
                        rate = (wins / total * 100) if total else 0
                        print(f"RESULT {direction} {result} entry {entry} exit {price} "
                              f"Wins {wins} Losses {losses} WinRate {rate:.0f}%", flush=True)
                        pending = None

                    if tick_count % 10 == 0:
                        print(f"Price {price} High {high} Low {low} RSI {r:.1f} "
                              f"EMA50 {e50:.2f} EMA200 {e200:.2f}", flush=True)

                    if pending:
                        continue

                    range_ok = (high - low) > price * 0.001
                    up = price > e200 and e50 > e200 + 0.5
                    down = e200 > price and e200 > e50 + 0.5

                    call_ok = price > high + buf and range_ok and up
                    call_ok = call_ok and r >= 55 and r <= 65

                    put_ok = price < low - buf and range_ok and down
                    put_ok = put_ok and r >= 35 and r <= 45

                    call_count = call_count + 1 if call_ok else 0
                    put_count = put_count + 1 if put_ok else 0

                    if call_count >= CONFIRM_TICKS:
                        print(f"*** CALL BREAKOUT *** Price {price} RSI {r:.1f}", flush=True)
                        pending = {"direction": "CALL", "entry": price,
                                   "expiry": epoch + EXPIRY_SECONDS}
                        call_count = 0
                        put_count = 0

                    elif put_count >= CONFIRM_TICKS:
                        print(f"*** PUT BREAKOUT *** Price {price} RSI {r:.1f}", flush=True)
                        pending = {"direction": "PUT", "entry": price,
                                   "expiry": epoch + EXPIRY_SECONDS}
                        call_count = 0
                        put_count = 0

        except Exception as e:
            print(f"Disconnected: {e}. Reconnecting in 5 seconds...", flush=True)
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(run())
