import os, json, time
import websocket
import requests

SYMBOL = "1HZ25V"
WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"

TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TG_TOKEN")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get("TG_CHAT_ID")

prices = []
ema_fast = None
ema_slow = None
last_signal = None

def send_telegram(text):
    print(text, flush=True)
    if TG_TOKEN and TG_CHAT:
        try:
            requests.post(
                f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                data={"chat_id": TG_CHAT, "text": text},
                timeout=10,
            )
        except Exception as e:
            print("Telegram error:", e, flush=True)

def ema(prev, price, period):
    k = 2 / (period + 1)
    return price if prev is None else price * k + prev * (1 - k)

def rsi(data, period=14):
    if len(data) < period + 1:
        return None
    gains, losses = [], []
    for i in range(-period, 0):
        diff = data[i] - data[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = (sum(gains) / period) / avg_loss
    return 100 - (100 / (1 + rs))

def on_open(ws):
    print("Connected", flush=True)
    print(f"Watching {SYMBOL}", flush=True)
    ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))

def on_message(ws, message):
    global ema_fast, ema_slow, last_signal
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

    if signal and signal != last_signal:
        last_signal = signal
        send_telegram(f"{signal} signal\n{SYMBOL}\nPrice: {price}\nRSI: {r:.1f}")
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
