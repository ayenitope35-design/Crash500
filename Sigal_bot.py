import json, urllib.request

SYMBOL = "BTCUSDT"
HOLD = 16

def get_candles():
    url = "https://data-api.binance.vision/api/v3/klines?symbol=" + SYMBOL + "&interval=15m&limit=500"
    r = urllib.request.urlopen(url, timeout=20)
    data = json.loads(r.read().decode())
    return [float(x[4]) for x in data]

def ema(values, period):
    k = 2 / (period + 1)
    e = values[0]
    for v in values[1:]:
        e = v * k + e * (1 - k)
    return e

def rsi(values, period=14):
    gains = 0
    losses = 0
    for i in range(-period, 0):
        diff = values[i] - values[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses -= diff
    if losses == 0:
        return 100
    rs = (gains / period) / (losses / period)
    return 100 - (100 / (1 + rs))

def get_signal(closes):
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    r = rsi(closes)
    if e9 > e21 and r < 70:
        return "BUY"
    if e9 < e21 and r > 30:
        return "SELL"
    return "NO SIGNAL"

def main():
    closes = get_candles()
    print(SYMBOL, "Price:", round(closes[-1], 2))
    print("Signal Now:", get_signal(closes))
    print("--- 4hr test, last 50 ---")
    wins = 0
    losses = 0
    for step in range(50, 0, -1):
        end = len(closes) - HOLD - (step - 1) * 4
        past = closes[:end]
        s = get_signal(past)
        entry = past[-1]
        exit_price = closes[end + HOLD - 1]
        if s == "BUY":
            result = "WIN" if exit_price > entry else "LOSE"
        elif s == "SELL":
            result = "WIN" if exit_price < entry else "LOSE"
        else:
            result = "NO TRADE"
        if result == "WIN":
            wins += 1
        elif result == "LOSE":
            losses += 1
        if step <= 10:
            print(s, round(entry, 2), "->", round(exit_price, 2), result)
    print("Total WIN:", wins)
    print("Total LOSE:", losses)

if __name__ == "__main__":
    main()
