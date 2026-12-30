    ema_fast = ema(ema_fast, price, 50)
    ema_slow = ema(ema_slow, price, 200)
    r = rsi(prices)
    if len(prices) <= RANGE_TICKS or r is None:
        if tick_count % 20 == 0:
            print(f"{SYMBOL} {price} warming up {len(prices)}/{RANGE_TICKS + 1}", flush=True)
        return
    recent = prices[-(RANGE_TICKS + 1):-1]
    high = max(recent)
    low = min(recent)
    buffer = (high - low) * 0.05
    signal = None
    if price > high + buffer and ema_fast > ema_slow and r > 55:
        signal = "CALL"
    elif price < low - buffer and ema_fast < ema_slow and r < 45:
        signal = "PUT"
    if tick_count % 20 == 0:
        print(f"{SYMBOL} {price} High={high:.2f} Low={low:.2f} EMA50={ema_fast:.2f} EMA200={ema_slow:.2f} RSI={r:.1f}", flush=True)
    if signal and not pending:
        pending = {"signal": signal, "entry": price, "expiry": time.time() + EXPIRY_SECONDS}
        print(f"{signal} BREAKOUT signal | {SYMBOL} | Price: {price} | High: {high:.2f} Low: {low:.2f} | RSI: {r:.1f} | Checking result in 5 minutes", flush=True)

def on_error(ws, error):
    print("Error:", error, flush=True)

def on_close(ws, code, msg):
    print("Closed:", code, msg, flush=True)

while True:
    try:
        ws = websocket.WebSocketApp(WS_URL, on_open=on_open, on_message=on_message, on_error=on_error, on_close=on_close)
        ws.run_forever(ping_interval=30, ping_timeout=10)
    except Exception as e:
        print("Reconnecting after error:", e, flush=True)
    time.sleep(5)
