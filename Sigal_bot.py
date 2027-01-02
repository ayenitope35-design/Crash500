
import json, urllib.request, statistics

COINS = ["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","BNBUSDT","DOGEUSDT","ADAUSDT","LINKUSDT"]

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
    if name == "RSI30+Boll2":
        if r < 30 and price < mid - 2*sd: return "BUY"
        if r > 70 and price > mid + 2*sd: return "SELL"
        return None
    if name.startswith("Bollinger"):
        k = float(name.split()[1])
        return "BUY" if price < mid - k*sd else "SELL" if price > mid + k*sd else None
    if name.startswith("RSI"):
        low = int(name.split()[1]); high = 100 - low
        return "BUY" if r < low else "SELL" if r > high else None
    return None


NAMES = ["Bollinger 1.5","Bollinger 2","Bollinger 2.5","RSI 25","RSI 30","RSI 35","RSI30+Boll2"]

for tf in ["5m","15m","1h"]:
    all_closes = [get_candles(coin, tf) for coin in COINS]
    print("TIMEFRAME", tf, "coins", len(COINS))
    for name in NAMES:
        for hold in [1,4]:
            wins = losses = 0
            for closes in all_closes:
                for end in range(100, len(closes)-hold):
                    s = signal(name, closes[:end])
                    if not s: continue
                    entry, exit_price = closes[end-1], closes[end+hold-1]
                    if s == "BUY":
                        wins += exit_price > entry; losses += exit_price <= entry
                    else:
                        wins += exit_price < entry; losses += exit_price >= entry
            total = wins + losses
            rate = round(wins/total*100,1) if total else 0
            print(f"  {name} hold {hold}: WIN {wins} LOSE {losses} total {total} = {rate}%")
