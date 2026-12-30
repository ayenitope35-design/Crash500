import json, time
import websocket

SYMBOL = "1HZ25V"
WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"
EXPIRY = 300
RANGE_TICKS = 300
prices, pending = [], None
ema_fast = ema_slow = None
wins = losses = tick_count = 0

def ema(prev, price, period):
    k = 2 / (period + 1)
    return price if prev is None else price * k + prev * (1 - k)

def rsi(data, period=14):
    if len(data) < period + 1:
        return None
    gains = [max(data[i] - data[i-1], 0) for i in range(-period, 0)]
    losses_list = [max(data[i-1] - data[i], 0) for i in range(-period, 0)]
    avg_loss = sum(losses_list) / period
    if avg_loss == 0:
        return 100.0
    return 100 - (100 / (1 + (sum(gains) / period) / avg_loss))

def check_result(price):
    global pending, wins, losses
    if not pending or time.time() < pending["expiry"]:
        return
    entry, direction = pending["entry"], pending["signal"]
    won = (direction == "CALL" and price > entry) or (direction == "PUT" and price < entry)
    if won:
        wins += 1
    elif price != entry:
        losses += 1
    total = wins + losses
    rate = wins / total * 100 if total else 0
    print(f"RESULT: {direction} {'WIN' if won else 'LOSS'} entry {entry} exit {price} | Wins {wins} Losses {losses} | Win rate {rate:.1f}%", flush=True)
    pending = None

def on_open(ws):
    print("Connected", flush=True)
    print(f"Watching {SYMBOL} - BREAKOUT mode", flush=True)
    ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))

def on_message(ws, message):
    global ema_fast, ema_slow, pending, tick_count
    data = json.loads(message)
    if "tick" not in data:
        return
    price = float(data["tick"]["quote"])
    prices.append(price)
    if len(prices) > 1000:
        prices.pop(0)
    tick_count += 1
    check_result(price)
    ema_fast = ema(ema_fast, price, 50)
    ema_slow = ema(ema_slow, price, 200)
    r = rsi(prices)
    if len(prices) <= RANGE_TICKS or r is None:
        if tick_count % 20 == 0:
            print(f"{SYMBOL} {price} warming up {len(prices)}/{RANGE_TICKS+1}", flush=True)
        return
    recent = prices[-(RANGE_TICKS+1):-1]
    high, low = max(recent), min(recent)
    buffer = (high - low) * 0.05
    signal = None
    if price > high + buffer and ema_fast > ema_slow and r > 55:
        signal = "CALL"
    elif price < low - buffer and ema_fast < ema_slow and r < 45:
        signal = "PUT"
    if tick_count % 20 == 0:
        print(f"{SYMBOL} {price} High={high:.2f} Low={low:.2f} EMA50={ema_fast:.2f} EMA200={ema_slow:.2f} RSI={r:.1f}", flush=True)
    if signal and not pending:
        pending = {"signal": signal, "entry": price, "expiry": time.time() + EXPIRY}
        print(f"{signal} BREAKOUT signal | Price: {price} | High: {high:.2f} Low: {low:.2f} | RSI: {r:.1f} | Result in 5 minutes", flush=True)

while True:
    try:
        ws = websocket.WebSocketApp(WS_URL, on_open=on_open, on_message=on_message)
        ws.run_forever(ping_interval=30, ping_timeout=10)
    except Exception as e:
        print("Reconnecting:", e, flush=True)
    time.sleep(5)
