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

def get_signal(closes, mode):
    price = closes[-1]
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    e50 = ema(closes, 50)
    r = rsi(closes)
    if mode == 1:
        buy = e9 > e21 and r < 70
        sell = e9 < e21 and r > 30
    elif mode == 2:
        buy = e9 > e21 and price > e50 and r < 70
        sell = e9 < e21 and price < e50 and r > 30
    elif mode == 3:
        buy = e9 > e21 and price > e50 and 50 < r < 70
        sell = e9 < e21 and price < e50 and 30 < r < 50
    elif mode == 4:
        buy = e9 > e21 and 45 < r < 65
        sell = e9 < e21 and 35 < r < 55
    else:
        buy = price > e21 and price > e50 and 50 < r < 70
        sell = price < e21 and price < e50 and 30 < r < 50
    if buy:
        return "BUY"
    if sell:
        return "SELL"
    return "NO SIGNAL"

def test_mode(closes, mode):
    wins = 0
    losses = 0
    for step in range(50, 0, -1):
        end = len(closes) - step * 4
        past = closes[:end]
        s = get_signal(past, mode)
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
    return wins, losses

def main():
    closes = get_candles()
    print(SYMBOL, "Price:", round(closes[-1], 2))
    print("Testing last 50 signals...")
    best_mode = 1
    best_score = -999
    for mode in range(1, 6):
        wins, losses = test_mode(closes, mode)
        print("Mode", mode, "WIN:", wins, "LOSE:", losses)
        if wins - losses > best_score:
            best_score = wins - losses
            best_mode = mode
    print("Best Mode:", best_mode)
    print("Signal Now:", get_signal(closes, best_mode))

if __name__ == "__main__":
    main()
