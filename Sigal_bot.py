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

def get_signal(closes, min_gap):
    price = closes[-1]
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    r = rsi(closes)
    gap = abs(e9 - e21) / price * 100
    if gap < min_gap:
        return "NO TRADE"
    if e9 > e21 and r < 70:
        return "BUY"
    if e9 < e21 and r > 30:
        return "SELL"
    return "NO SIGNAL"

def test_gap(closes, min_gap):
    wins = 0
    losses = 0
    skip = 0
    for step in range(50, 0, -1):
        end = len(closes) - 4 - (step - 1) * 4
        past = closes[:end]
        s = get_signal(past, min_gap)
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
    print("Gap", min_gap, "WIN:", wins, "LOSE:", losses, "SKIP:", skip)
    return wins - losses

def main():
    closes = get_candles()
    print(SYMBOL, "Price:", round(closes[-1], 2))
    best_gap = 0
    best_score = -999
    for gap in [0, 0.03, 0.05, 0.08, 0.10, 0.15]:
        score = test_gap(closes, gap)
        if score > best_score:
            best_score = score
            best_gap = gap
    print("Best Gap:", best_gap)
    print("Signal Now:", get_signal(closes, best_gap))

if __name__ == "__main__":
    main()
