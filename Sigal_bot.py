import json, urllib.request, statistics

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]

def get_candles(symbol):
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval=15m&limit=1000"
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

def strategy(name, c):
    price, r = c[-1], rsi(c)
    if name == "RSI30 reverse":
        return "BUY" if r < 30 else "SELL" if r > 70 else None
    if name == "RSI20 reverse":
        return "BUY" if r < 20 else "SELL" if r > 80 else None
    if name == "Bollinger reverse":
        last = c[-20:]; mid = statistics.mean(last); sd = statistics.pstdev(last)
        return "BUY" if price < mid - 2*sd else "SELL" if price > mid + 2*sd else None
    if name == "EMA follow":
        return "BUY" if ema(c,9) > ema(c,21) else "SELL"
    if name == "Big candle reverse":
        change = (price - c[-2]) / c[-2] * 100
        return "SELL" if change > 0.3 else "BUY" if change < -0.3 else None
    if name == "Big candle follow":
        change = (price - c[-2]) / c[-2] * 100
        return "BUY" if change > 0.3 else "SELL" if change < -0.3 else None

NAMES = ["RSI30 reverse","RSI20 reverse","Bollinger reverse","EMA follow","Big candle reverse","Big candle follow"]

for coin in COINS:
    closes = get_candles(coin)
    print(coin, "RSI", round(rsi(closes),1))
    for name in NAMES:
        wins = losses = skip = 0
        hold = 4
        for step in range(200, 0, -1):
            end = len(closes) - hold - (step - 1) * hold
            past = closes[:end]
            s, entry, exit_price = strategy(name, past), past[-1], closes[end + hold - 1]
            if s == "BUY":
                wins += exit_price > entry; losses += exit_price <= entry
            elif s == "SELL":
                wins += exit_price < entry; losses += exit_price >= entry
            else:
                skip += 1
        total = wins + losses
        rate = round(wins / total * 100) if total else 0
        print(f"  {name}: WIN {wins} LOSE {losses} SKIP {skip} = {rate}%")
