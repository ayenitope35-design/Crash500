import os, json, time
import websocket

SYMBOL = "1HZ25V"
WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"
EXPIRY_SECONDS = 300
RANGE_TICKS = 300

prices = []
ema_fast = None
ema_slow = None
pending = None
wins = 0
losses = 0
draws = 0
tick_count = 0

def ema(prev, price, period):
    k = 2 / (period + 1)
    return price if prev is None else price * k + prev * (1 - k)

def rsi(data, period=14):
    if len(data) < period + 1:
        return None
    gains, losses_list = [], []
    for i in range(-period, 0):
        diff = data[i] - data[i - 1]
        gains.append(max(diff, 0))
        losses_list.append(max(-diff, 0))
    avg_loss = sum(losses_list) / period
    if avg_loss == 0:
        return 100.0
    rs = (sum(gains) / period) / avg_loss
    return 100 - (100 / (1 + rs))

def check_result(price):
    global pending, wins, losses, draws
    if not pending or time.time() < pending["expiry"]:
        return
    entry = pending["entry"]
    direction = pending["signal"]
    if price == entry:
        result = "DRAW"
        draws += 1
    elif (direction == "CALL" and price > entry) or (direction == "PUT" and price < entry):
        result = "WIN"
        wins += 1
    else:
        result = "LOSS"
        losses += 1
    total = wins + losses
    rate = (wins / total * 100) if total else 0
    print(f"RESULT: {direction} {result} entry {entry} exit {price} | Wins {wins} Losses {losses} Draws {draws} | Win rate {rate:.1f}%", flush=True)
    pending = None

def on_open(ws):
    print("Connected", flush=True)
    print(f"Watching {SYMBOL} - BREAKOUT mode", flush=True)
    ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))

def on_message(ws, message):
    global ema_fast, ema_slow, pending, tick_count
    data = json.loads(message)
    if "error" in data:
        print("Deriv error:", data["error"], flush=True)
        return
    if "tick" not in data:
        return
    price = float(data["tick"]["quote"])
    prices.append(price)
    if len(prices) > 1000:
        prices.pop(0)
    tick_count += 1
    check_result(price)
    ema
