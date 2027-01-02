import json, urllib.request, statistics

def get_candles(symbol, interval):
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval={interval}&limit=1000"
    data = json.loads(urllib.request.urlopen(url, timeout=20).read().decode())
    return [float(x[4]) for x in data]

def signal(c, k):
    price = c[-1]
    last = c[-20:]; mid = statistics.mean(last); sd = statistics.pstdev(last)
    return "BUY" if price < mid - k*sd else "SELL" if price > mid + k*sd else None

for coin in ["BTCUSDT","ETHUSDT","SOLUSDT"]:
    for tf in ["5m","15m"]:
        closes = get_candles(coin, tf)
        print(coin, tf, "price", closes[-1], "now", signal(closes,2.5))
        for k in [2, 2.5]:
            for hold in [1,2,4,6,8]:
                wins = losses = 0
                end = 100
                while end < len(closes) - hold:
                    s = signal(closes[:end], k)
                    if not s:
                        end += 1; continue
                    entry, exit_price = closes[end-1], closes[end+hold-1]
                    if s == "BUY":
                        wins += exit_price > entry; losses += exit_price <= entry
                    else:
                        wins += exit_price < entry; losses += exit_price >= entry
                    end += hold
                total = wins + losses
                rate = round(wins/total*100,1) if total else 0
                print(f"  Bollinger {k} hold {hold}: WIN {wins} LOSE {losses} total {total} = {rate}%")
