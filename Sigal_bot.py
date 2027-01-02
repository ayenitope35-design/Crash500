import json, urllib.request, statistics

def get_candles(symbol, interval):
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval={interval}&limit=1000"
    data = json.loads(urllib.request.urlopen(url, timeout=20).read().decode())
    return [float(x[4]) for x in data]

def rsi(values, period=14):
    gains = losses = 0
    for i in range(-period, 0):
        diff = values[i] - values[i-1]
        if diff > 0: gains += diff
        else: losses -= diff
    if losses == 0: return 100
    return 100 - (100 / (1 + gains / losses))

def signal(name, c):
    price, r = c[-1], rsi(c)
    last = c[-20:]; mid = statistics.mean(last); sd = statistics.pstdev(last)
    rsi_buy, rsi_sell = r < 30, r > 70
    bol_buy, bol_sell = price < mid - 2*sd, price > mid + 2*sd
    if name == "RSI30":
        return "BUY" if rsi_buy else "SELL" if rsi_sell else None
    if name == "Bollinger":
        return "BUY" if bol_buy else "SELL" if bol_sell else None
    if name == "RSI+Bollinger":
        return "BUY" if rsi_buy and bol_buy else "SELL" if rsi_sell and bol_sell else None
    if name == "RSI or Bollinger":
        return "BUY" if rsi_buy or bol_buy else "SELL" if rsi_sell or bol_sell else None

def test(closes, name, hold):
    wins = losses = skip = 0
    steps = min(200, (len(closes) - 100) // hold)
    for step in range(steps, 0, -1):
        end = len(closes) - hold - (step - 1) * hold
        past = closes[:end]
        s, entry, exit_price = signal(name, past), past[-1], closes[end + hold - 1]
        if s == "BUY":
            wins += exit_price > entry; losses += exit_price <= entry
        elif s == "SELL":
            wins += exit_price < entry; losses += exit_price >= entry
        else:
            skip += 1
    total = wins + losses
    rate = round(wins / total * 100) if total else 0
    print(f"  {name} hold {hold}: WIN {wins} LOSE {losses} SKIP {skip} = {rate}%")

for coin in ["XRPUSDT", "SOLUSDT", "BTCUSDT", "ETHUSDT"]:
    for tf in ["5m", "15m", "1h"]:
        closes = get_candles(coin, tf)
        print(coin, tf, "RSI", round(rsi(closes),1), "signal", signal("RSI+Bollinger", closes))
        for name in ["RSI30", "Bollinger", "RSI+Bollinger", "RSI or Bollinger"]:
            test(closes, name, 4)
