import json, urllib.request

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]

def get_candles(symbol, interval):
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval={interval}&limit=500"
    data = json.loads(urllib.request.urlopen(url, timeout=20).read().decode())
    return [float(x[4]) for x in data]

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

def rsi(values, period=14):
    gains = losses = 0
    for i in range(-period, 0):
        diff = values[i] - values[i-1]
        if diff > 0: gains += diff
        else: losses -= diff
    if losses == 0: return 100
    return 100 - (100 / (1 + gains / losses))

def score(closes):
    price = closes[-1]
    e9, e21, e50, r = ema(closes,9), ema(closes,21), ema(closes,50), rsi(closes)
    momentum = (price - closes[-10]) / closes[-10] * 100
    separation = abs(e9 - e21) / price * 100
    s = 0
    if e9 > e21: s += 25
    else: s -= 25
    if e21 > e50: s += 20
    else: s -= 20
    if price > e50: s += 15
    else: s -= 15
    s += max(-20, min(20, (r - 50) * 0.8))
    s += max(-20, min(20, momentum * 10))
    if separation < 0.05: s *= 0.5  # ranging market, reduce confidence
    return round(s)

def signal(closes15, closes1h, min_score):
    s15, s1h = score(closes15), score(closes1h)
    total = round(s15 * 0.6 + s1h * 0.4)
    if total >= min_score: return "BUY", total
    if total <= -min_score: return "SELL", total
    return "NO SIGNAL", total

for coin in COINS:
    c15 = get_candles(coin, "15m")
    c1h = get_candles(coin, "1h")
    sig, total = signal(c15, c1h, 50)
    print(coin, "price", round(c15[-1],4), "score", total, sig)
    print("  15m score", score(c15), "| 1h score", score(c1h), "| RSI", round(rsi(c15),1))
    
