
import json, urllib.request

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]

def get_candles(symbol, interval):
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval={interval}&limit=1000"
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
    s += 25 if e9 > e21 else -25
    s += 20 if e21 > e50 else -20
    s += 15 if price > e50 else -15
    s += max(-20, min(20, (r - 50) * 0.8))
    s += max(-20, min(20, momentum * 10))
    if separation < 0.05: s *= 0.5
    return round(s)

def backtest_reverse(closes, min_score, hold=4):
    wins = losses = skip = 0
    for step in range(150, 0, -1):
        end = len(closes) - hold - (step - 1) * hold
        past = closes[:end]
        s = score(past)
        entry, exit_price = past[-1], closes[end + hold - 1]
        if s >= min_score:  # bot say BUY, we SELL opposite
            wins += exit_price < entry
            losses += exit_price >= entry
        elif s <= -min_score:  # bot say SELL, we BUY opposite
            wins += exit_price > entry
            losses += exit_price <= entry
        else:
            skip += 1
    total = wins + losses
    rate = round(wins / total * 100) if total else 0
    print(f"  reverse {min_score}: WIN {wins} LOSE {losses} SKIP {skip} = {rate}%")

for coin in COINS:
    closes = get_candles(coin, "15m")
    print(coin, "now score", score(closes))
    for min_score in [50, 60, 70, 80]:
        backtest_reverse(closes, min_score)
