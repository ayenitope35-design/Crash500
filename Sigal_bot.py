
import os
import json
import time
import websocket
from collections import deque

# CRASH 500 DEMO TRADING BOT

APP_ID = os.getenv("DERIV_APP_ID")
TOKEN = os.getenv("DERIV_TOKEN")

SYMBOL = "CRASH500"
STAKE = 0.35
FAST_EMA = 9
SLOW_EMA = 21
DURATION = 5

MAX_TRADES = 5
COOLDOWN_TICKS = 10

URL = f"wss://ws.derivws.com/websockets/v3?app_id={APP_ID}"

prices = deque(maxlen=200)
trade_count = 0
tick_count = 0
last_trade_tick = -COOLDOWN_TICKS

request_id = 0


def send_request(ws, data):
    global request_id

    request_id += 1
    data["req_id"] = request_id
    ws.send(json.dumps(data))

    ws.settimeout(20)

    while True:
        response = json.loads(ws.recv())

        if response.get("req_id") == request_id:
            if "error" in response:
                raise Exception(response["error"]["message"])
            return response


def calculate_ema(values, period):
    multiplier = 2 / (period + 1)
    result = values[0]

    for price in values[1:]:
        result = (price * multiplier) + (
            result * (1 - multiplier)
        )

    return result


def place_trade(ws, direction):
    contract = send_request(ws, {
        "proposal": 1,
        "amount": STAKE,
        "basis": "stake",
        "contract_type": direction,
        "currency": "USD",
        "duration": DURATION,
        "duration_unit": "t",
        "symbol": SYMBOL
    })

    proposal = contract["proposal"]

    result = send_request(ws, {
        "buy": proposal["id"],
        "price": proposal["ask_price"]
    })

    print(
        "TRADE PLACED:",
        direction,
        "Stake: $",
        STAKE,
        "Contract:",
        result["buy"]["contract_id"]
    )


def main():
    global trade_count, tick_count, last_trade_tick

    if not TOKEN or not APP_ID:
        raise Exception("Missing Deriv API token or App ID.")

    print("Connecting to Deriv...")

    ws = websocket.create_connection(URL, timeout=20)

    auth = send_request(ws, {
        "authorize": TOKEN
    })

    account = auth["authorize"]

    if not account.get("is_virtual"):
        raise Exception(
            "STOPPED: This is not a confirmed demo account. "
            "Use a Deriv demo API token."
        )

    if account.get("currency") != "USD":
        raise Exception("This bot is configured for USD accounts.")

    print("DEMO ACCOUNT CONFIRMED.")
    print("Loading Crash 500 prices...")

    history = send_request(ws, {
        "ticks_history": SYMBOL,
        "count": 100,
        "end": "latest",
        "style": "ticks"
    })

    for price in history["history"]["prices"]:
        prices.append(float(price))

    print("Price history loaded.")
    print("Starting EMA 9/21 strategy...")

    ws.send(json.dumps({
        "ticks": SYMBOL,
        "subscribe": 1
    }))

    ws.settimeout(None)

    while trade_count < MAX_TRADES:
        message = json.loads(ws.recv())

        if "error" in message:
            print("Deriv error:", message["error"]["message"])
            continue

        tick = message.get("tick")

        if not tick:
            continue

        prices.append(float(tick["quote"]))
        tick_count += 1

        if len(prices) < SLOW_EMA + 2:
            continue

        values = list(prices)

        fast_now = calculate_ema(values, FAST_EMA)
        slow_now = calculate_ema(values, SLOW_EMA)

        fast_before = calculate_ema(
            values[:-1], FAST_EMA
        )
        slow_before = calculate_ema(
            values[:-1], SLOW_EMA
        )

        if tick_count - last_trade_tick < COOLDOWN_TICKS:
            continue

        direction = None

        if fast_before <= slow_before and fast_now > slow_now:
            direction = "CALL"

        elif fast_before >= slow_before and fast_now < slow_now:
            direction = "PUT"

        if direction:
            print("Signal detected:", direction)

            try:
                place_trade(ws, direction)
                trade_count += 1
                last_trade_tick = tick_count

                print(
                    "Trades completed:",
                    trade_count,
                    "/",
                    MAX_TRADES
                )

            except Exception as error:
                print("Trade failed:", error)

    print("SESSION LIMIT REACHED.")
    print("Bot stopped after 5 trades.")
    ws.close()


if __name__ == "__main__":
    main()
