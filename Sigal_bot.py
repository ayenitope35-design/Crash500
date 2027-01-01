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

def crossover_signal(closes):
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    prev = closes[:-1]
    pe9 = ema(prev, 9)
    pe21 = ema(prev, 21)
    r = rsi(closes)
    if pe9 <= pe21 and e9 > e21 and r < 70:
        return "BUY"
    if pe9 >= pe21 and e9 < e21 and r > 30:
        return "SELL"
    return "NO SIGNAL"

def main():
    closes = get_candles()
    print(SYMBOL, "Price:", round(closes[-1], 2))
    print("Crossover Signal:", crossover_signal(closes))
    print("--- Every candle, 1hr hold ---")
    wins = 0
    losses = 0
    trades = 0
    for end in range(len(closes) - 300, len(closes) - 4):
        past = closes[:end]
        s = crossover_signal(past)
        if s == "NO SIGNAL":
            continue
        trades += 1
        entry = past[-1]
        exit_price = closes[end + 3]
        if s == "BUY":
            result = "WIN" if exit_price > entry else "LOSE"
        else:
            result = "WIN" if exit_price < entry else "LOSE"
        if result == "WIN":
            wins += 1
        else:
            losses += 1
        print(s, round(entry, 2), "->", round(exit_price, 2), result)
    print("Trades:", trades)
    print("WIN:", wins)
    print("LOSE:", losses)

if __name__ == "__main__":
    main()
