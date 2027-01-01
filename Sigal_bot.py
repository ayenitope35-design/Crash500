import urllib.request
import urllib.parse
import json

BOT_TOKEN = "PUT_YOUR_BOT_TOKEN_HERE"
CHAT_ID = "PUT_YOUR_CHAT_ID_HERE"
SYMBOL = "BTCUSDT"

def send_telegram(text):
    url = "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage"
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text}).encode()
    urllib.request.urlopen(url, data=data, timeout=20)

def get_candles():
    url = "https://api.binance.com/api/v3/klines?symbol=" + SYMBOL + "&interval=15m&limit=100"
        url = "https://data-api.binance.vision/api/v3/klines?symbol=" + SYMBOL + "&interval=15m&limit=100"
        data = json.loads(r.read().decode())
    return [float(x[4]) for x in data]

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

def rsi(values, period=14):
    gains = 0
    losses = 0
    for i in range(-period, 0):
        change = values[i] - values[i - 1]
        if change > 0:
            gains += change
        else:
            losses -= change
    if losses == 0:
        return 100
    rs = gains / losses
    return 100 - (100 / (1 + rs))

def main():
    closes = get_candles()
    price = closes[-1]
    ema9 = ema(closes, 9)
    ema21 = ema(closes, 21)
    r = rsi(closes)
    if ema9 > ema21 and r < 70:
        signal = "BUY"
    elif ema9 < ema21 and r > 30:
        signal = "SELL"
    else:
        signal = "NO SIGNAL"
    text = SYMBOL + "\nPrice: " + str(round(price, 2)) + "\nEMA9: " + str(round(ema9, 2)) + "\nEMA21: " + str(round(ema21, 2)) + "\nRSI: " + str(round(r, 2)) + "\nSignal: " + signal
    print(text)
    
#send_telegram(text)






main()
