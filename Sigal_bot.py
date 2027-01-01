import json, urllib.request

SYMBOL = "BTCUSDT"

def get_candles():
    url = "https://data-api.binance.vision/api/v3/klines?symbol=" + SYMBOL + "&interval=15m&limit=500"
    r = urllib.request.urlopen(url, timeout=20)
    data = json.loads(r.read().decode())
    return [float(x[4]) for x in data]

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

def reversal_signal(closes, low, high):
    r = rsi(closes)
    if r < low:
        return "BUY"
    if r > high:
        return "SELL"
    return "NO SIGNAL"

def test_level(closes, low, high):
    wins = 0
    losses = 0
    skip = 0
    for step in range(100, 0, -1):
        end = len(closes) - 4 - (step - 1) * 4
        past = closes[:end]
        s = reversal_signal(past, low, high)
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
    print("RSI", low, "/", high, "WIN:", wins, "LOSE:", losses, "SKIP:", skip)

def main():
    closes = get_candles()
    print(SYMBOL, "Price:", round(closes[-1], 2))
    print("RSI Now:", round(rsi(closes), 2))
    print("--- Last 100, 1hr hold ---")
    test_level(closes, 30, 70)
    test_level(closes, 25, 75)
    test_level(closes, 35, 65)
    test_level(closes, 40, 60)

if __name__ == "__main__":
    main()
