import os, json, time
import websocket

SYMBOL = "1HZ25V"
WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"
EXPIRY_SECONDS = 300

prices = []
ema_fast = None
ema_slow = None
last_signal = None
pending = None
wins = 0
losses = 0
draws = 0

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
    if not pending:
        return
    if time.time() < pending["expiry"]:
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
    print(
        f"RESULT: {direction} {result} entry {entry} exit {price} | "
        f"Wins {wins} Losses {losses} Draws {draws} | Win rate {rate:.1f}%",
        flush=True,
    )
    pending = None

def on_open(ws):
    print("Connected", flush=True)
    print(f"Watching {SYMBOL}", flush=True)
    ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))

def on_message(ws, message):
    global ema_fast, ema_slow, last_signal, pending
    data = json.loads(message)

    if "error" in data:
        print("Deriv error:", data["error"], flush=True)
        return
    if "tick" not in data:
        return

    price = float(data["tick"]["quote"])
    prices.append(price)
    if len(prices) > 200:
        prices.pop(0)

    check_result(price)

    ema_fast = ema(ema_fast, price, 9)
    ema_slow = ema(ema_slow, price, 21)
    r = rsi(prices)

    if len(prices) < 30 or r is None:
        print(f"{SYMBOL} {price} warming up {len(prices)}/30", flush=True)
        return

    signal = None
    if ema_fast > ema_slow and 55 < r < 70:
        signal = "CALL"
    elif ema_fast < ema_slow and 30 < r < 45:
        signal = "PUT"

    print(f"{SYMBOL} {price} EMA9={ema_fast:.2f} EMA21={ema_slow:.2f} RSI={r:.1f}", flush=True)

    if signal and signal != last_signal and not pending:
        last_signal = signal
        pending = {
            "signal": signal,
            "entry": price,
            "expiry": time.time() + EXPIRY_SECONDS,
        }
        print(f"{signal} signal\n{SYMBOL}\nPrice: {price}\nRSI: {r:.1f}\nChecking result in 5 minutes", flush=True)
    elif not signal:
        last_signal = None

def on_error(ws, error):
    print("Error:", error, flush=True)

def on_close(ws, code, msg):
    print("Closed:", code, msg, flush=True)

while True:
    try:
        ws = websocket.WebSocketApp(
            WS_URL,
            on_open=on_open,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
        )
        ws.run_forever(ping_interval=30, ping_timeout=10)
    except Exception as e:
        print("Reconnecting after error:", e, flush=True)
    time.sleep(5)
