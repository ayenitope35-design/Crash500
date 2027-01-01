def check_signal(entry_price):
    global last_signal_candle
    if len(candles) < 60:
        return
    candle_time = candles[-1]["epoch"]
    if last_signal_candle is not None and candle_time - last_signal_candle < SIGNAL_COOLDOWN:
        return
    closes = [c["close"] for c in candles]
    ema20 = ema(closes[-60:], 20)
    ema50 = ema(closes[-60:], 50)
    r_now = rsi(closes)
    r_prev = rsi(closes[:-1])
    last = candles[-1]
    prev = candles[-2]
    print(f"Candle close {last['close']} EMA20 {ema20:.2f} EMA50 {ema50:.2f} RSI {r_now:.1f}", flush=True)
    call_setup = ema20 > ema50 and last["close"] > ema50 and prev["low"] <= ema20 * 1.0005 and last["close"] > ema20 and last["close"] > last["open"] and 45 <= r_now <= 65 and r_now > r_prev
    put_setup = ema20 < ema50 and last["close"] < ema50 and prev["high"] >= ema20 * 0.9995 and last["close"] < ema20 and last["close"] < last["open"] and 35 <= r_now <= 55 and r_now < r_prev
    call_trend = ema20 > ema50 and last["close"] > ema20 and last["close"] <= ema20 * 1.0015 and last["close"] > last["open"] and last["close"] > prev["close"] and 55 <= r_now <= 68 and r_now > r_prev
    put_trend = ema20 < ema50 and last["close"] < ema20 and last["close"] >= ema20 * 0.9985 and last["close"] < last["open"] and last["close"] < prev["close"] and 32 <= r_now <= 45 and r_now < r_prev
    if call_setup or put_setup:
        signal_type = "PULLBACK"
        direction = "CALL" if call_setup else "PUT"
    elif call_trend or put_trend:
        signal_type = "TREND"
        direction = "CALL" if call_trend else "PUT"
    else:
        return
    last_signal_candle = candle_time
    for expiry in EXPIRIES:
        pending.append({"direction": direction, "signal_type": signal_type, "entry": entry_price, "expiry": expiry, "expiry_time": time.time() + expiry})
    print(f"{direction} {signal_type} signal | Price {entry_price} | RSI {r_now:.1f} | Checking 1m, 3m", flush=True)

async def run():
    global current
    while True:
        try:
            async with websockets.connect(URL, ping_interval=20, ping_timeout=20, close_timeout=10) as ws:
                await ws.send(json.dumps({"ticks_history": SYMBOL, "style": "candles", "granularity": 60, "count": 200, "end": "latest"}))
                await ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
                print("Connected", flush=True)
                async for message in ws:
                    data = json.loads(message)
                    if not isinstance(data, dict):
                        continue
                    if "error" in data:
                        print("Deriv error:", data["error"], flush=True)
                        continue
                    if isinstance(data.get("candles"), list):
                        candles.clear()
                        for c in data["candles"]:
                            candles.append({"epoch": int(c["epoch"]), "open": float(c["open"]), "high": float(c["high"]), "low": float(c["low"]), "close": float(c["close"])})
                        print(f"Loaded {len(candles)} past candles", flush=True)
                        continue
                    tick = data.get("tick")
                    if not isinstance(tick, dict):
                        continue
                    price = float(tick["quote"])
                    epoch = int(tick["epoch"])
                    minute = epoch - (epoch % 60)
                    check_pending(price)
                    if current is None:
                        current = {"epoch": minute, "open": price, "high": price, "low": price, "close": price}
                    elif minute > current["epoch"]:
                        candles.append(current)
                        current = {"epoch": minute, "open": price, "high": price, "low": price, "close": price}
                        check_signal(price)
                    else:
                        current["high"] = max(current["high"], price)
                        current["low"] = min(current["low"], price)
                        current["close"] = price
        except Exception as e:
            traceback.print_exc()
            print("Reconnecting...", e, flush=True)
            await asyncio.sleep(10)

asyncio.run(run())
