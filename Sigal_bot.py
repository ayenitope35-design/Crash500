
import json
import time
import websocket

# ==================================
# DERIV VOLATILITY 50 SIGNAL BOT
# DEMO DEVELOPMENT - NO LIVE ORDERS
# ==================================

APP_ID = "YOUR_APP_ID"
SYMBOL = "R_50"
TIMEFRAME = 300
CANDLE_COUNT = 250

WS_URL = (
    f"wss://api.derivws.com/"
    f"trading/v1/options/ws/public"
)


def request(ws, payload, expected_type):
    ws.send(json.dumps(payload))

    while True:
        response = json.loads(ws.recv())

        if response.get("error"):
            raise RuntimeError(
                response["error"].get("message", "API error")
            )

        if response.get("msg_type") == expected_type:
            return response


def ema(values, period):
    multiplier = 2 / (period + 1)
    result = values[0]

    for value in values[1:]:
        result = (
            value * multiplier
            + result * (1 - multiplier)
        )

    return result


def calculate_rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(changes)):
        avg_gain = (
            avg_gain * (period - 1) + gains[i]
        ) / period

        avg_loss = (
            avg_loss * (period - 1) + losses[i]
        ) / period

    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def main():
    print("Connecting to Deriv V50 market...")

    ws = websocket.create_connection(
        WS_URL,
        timeout=20
    )

    print("Connected successfully.")

    symbols = request(
        ws,
        {"active_symbols": "brief"},
        "active_symbols"
    )

    available = [
        item["symbol"]
        for item in symbols["active_symbols"]
    ]

    if SYMBOL not in available:
        raise RuntimeError(
            "R_50 is not currently listed as active."
        )

    print("Volatility 50 market confirmed.")

    response = request(
        ws,
        {
            "ticks_history": SYMBOL,
            "end": "latest",
            "count": CANDLE_COUNT,
            "style": "candles",
            "granularity": TIMEFRAME
        },
        "candles"
    )

    candles = response.get("candles", [])

    if len(candles) < 220:
        raise RuntimeError(
            "Not enough candles for indicators."
        )

    closes = [
        float(candle["close"])
        for candle in candles
    ]

    fast_previous = ema(closes[:-1], 9)
    fast_current = ema(closes, 9)

    slow_previous = ema(closes[:-1], 21)
    slow_current = ema(closes, 21)

    trend = ema(closes, 200)
    rsi = calculate_rsi(closes)

    price = closes[-1]

    print("--------------------------------")
    print("DERIV VOLATILITY 50")
    print("Latest price:", price)
    print("EMA 9:", round(fast_current, 4))
    print("EMA 21:", round(slow_current, 4))
    print("EMA 200:", round(trend, 4))
    print("RSI:", round(rsi, 2))
    print("--------------------------------")

    if (
        fast_previous <= slow_previous
        and fast_current > slow_current
        and price > trend
        and 50 < rsi < 70
    ):
        print("BUY SIGNAL DETECTED")

    elif (
        fast_previous >= slow_previous
        and fast_current < slow_current
        and price < trend
        and 30 < rsi < 50
    ):
        print("SELL SIGNAL DETECTED")

    else:
        print("NO TRADE - WAITING FOR SETUP")

    print("Demo order execution is currently disabled.")
    ws.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BOT ERROR:", error)
        raise
        
