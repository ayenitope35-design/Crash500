import json, urllib.request

SYMBOL = "BTCUSDT"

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
    price = closes[-1]
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    r = rsi(closes)
    gap = abs(e9 - e21) / price * 100
    if gap < 0.15:
        return "NO TRADE", e9, e21, r, gap
    if e9 > e21 and r < 70:
        return "BUY", e9, e21, r, gap
    if e9 < e21 and r > 30:
        return "SELL", e9, e21, r, gap
    return "NO SIGNAL", e9, e21, r, gap

def main():
    closes = get_candles()
    price = closes[-1]
    signal, e9, e21, r, gap = get_signal(closes)
    print(SYMBOL)
    print("Price:", round(price, 2))
    print("EMA9:", round(e9, 2))
    print("EMA21:", round(e21, 2))
    print("RSI:", round(r, 2))
    print("Trend Gap %:", round(gap, 3))
    print("Signal:", signal)
    print("--- Last 50, 1hr hold ---")
    wins = 0
    losses = 0
    skip = 0
    for step in range(50, 0, -1):
        end = len(closes) - 4 - (step - 1) * 4
        past = closes[:end]
        s, pe9, pe21, pr, pgap = get_signal(past)
        entry = past[-1]
        exit_price = closes[end + 3]
        if s == "BUY":
            if exit_price > entry:
                wins += 1
            else:
                losses += 1
        elif s == "SELL":
            if exit_price < entry:
                wins += 1
            else:
                losses += 1
        else:
            skip += 1
    print("WIN:", wins)
    print("LOSE:", losses)
    print("SKIP:", skip)

if __name__ == "__main__":
    main()
