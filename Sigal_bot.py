import json, urllib.request

SYMBOL = "BTCUSDT"

def get_candles():
    url = "https://data-api.binance.vision/api/v3/klines?symbol=" + SYMBOL + "&interval=15m&limit=200"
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
        s = "BUY"
    elif e9 < e21 and r > 30:
        s = "SELL"
    else:
        s = "NO SIGNAL"
    return s, e9, e21, r

def main():
    closes = get_candles()
    price = closes[-1]
    signal, e9, e21, r = get_signal(closes)
    print(SYMBOL)
    print("Price:", round(price, 2))
    print("EMA9:", round(e9, 2))
    print("EMA21:", round(e21, 2))
    print("RSI:", round(r, 2))
    print("Signal:", signal)
    print("--- Last 10 signals ---")
    wins = 0
    losses = 0
    for step in range(10, 0, -1):
        end = len(closes) - step * 4
        past = closes[:end]
        past_signal, pe9, pe21, pr = get_signal(past)
        entry = past[-1]
        exit_price = closes[end + 3]
        if past_signal == "BUY":
            result = "WIN" if exit_price > entry else "LOSE"
        elif past_signal == "SELL":
            result = "WIN" if exit_price < entry else "LOSE"
        else:
            result = "NO TRADE"
        if result == "WIN":
            wins += 1
        elif result == "LOSE":
            losses += 1
        print(past_signal, round(entry, 2), "->", round(exit_price, 2), result)
    print("Total WIN:", wins)
    print("Total LOSE:", losses)

if __name__ == "__main__":
    main()
