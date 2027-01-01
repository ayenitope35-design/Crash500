
        

import os
import json
import time
import logging
import websocket

# ==========================================
# DERIV V50 AUTOMATIC DEMO TRADING BOT
# ==========================================

APP_ID = os.getenv("DERIV_APP_ID")
TOKEN = os.getenv("DERIV_TOKEN")

WS_URL = (
    f"wss://ws.derivws.com/websockets/v3"
    f"?app_id={APP_ID}"
)

SYMBOL = "R_50"

TIMEFRAME = 300
CANDLE_COUNT = 250

FAST_EMA = 9
SLOW_EMA = 21
TREND_EMA = 200

STAKE = 10
CONTRACT_DURATION = 5
DURATION_UNIT = "m"

MAX_TRADES_PER_DAY = 10
MAX_DAILY_LOSS = 20
MAX_CONSECUTIVE_LOSSES = 2

CHECK_INTERVAL = 60

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

ws = None
request_id = 0

daily_trades = 0
daily_profit = 0.0
consecutive_losses = 0
trading_day = time.strftime("%Y-%m-%d")


# ==========================================
# API CONNECTION
# ==========================================

def connect():

    global ws

    if not APP_ID or not TOKEN:
        raise RuntimeError(
            "Missing DERIV_APP_ID or DERIV_TOKEN secret."
        )

    logging.info("Connecting to Deriv V50...")

    ws = websocket.create_connection(
        WS_URL,
        timeout=30
    )

    response = request({
        "authorize": TOKEN
    })

    account = response["authorize"]

    if account.get("is_virtual") is not True:
        raise RuntimeError(
            "STOP: This bot requires a DEMO account."
        )

    logging.info("Demo account authenticated.")
    logging.info(
        "Account currency: %s",
        account.get("currency")
    )

    return account.get("currency")


def request(data):

    global request_id

    request_id += 1
    current_id = request_id

    data["req_id"] = current_id

    ws.send(json.dumps(data))

    while True:

        raw = ws.recv()
        response = json.loads(raw)

        if response.get("req_id") != current_id:
            continue

        if "error" in response:
            raise RuntimeError(
                response["error"].get("message", str(response["error"]))
            )

        return response


# ==========================================
# EMA INDICATOR
# ==========================================

def ema(values, period):

    if len(values) < period:
        raise ValueError("Not enough prices for EMA.")

    multiplier = 2 / (period + 1)

    result = sum(values[:period]) / period

    for price in values[period:]:

        result = (
            price * multiplier
            + result * (1 - multiplier)
        )

    return result


def ema_series(values, period):

    multiplier = 2 / (period + 1)

    result = [None] * (period - 1)

    current = sum(values[:period]) / period

    result.append(current)

    for price in values[period:]:

        current = (
            price * multiplier
            + current * (1 - multiplier)
        )

        result.append(current)

    return result


# ==========================================
# RSI INDICATOR
# ==========================================

def calculate_rsi(prices, period=14):

    if len(prices) < period + 1:
        raise ValueError("Not enough prices for RSI.")

    gains = []
    losses = []

    for i in range(1, len(prices)):

        change = prices[i] - prices[i - 1]

        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):

        avg_gain = (
            avg_gain * (period - 1) + gains[i]
        ) / period

        avg_loss = (
            avg_loss * (period - 1) + losses[i]
        ) / period

    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0

    rs = avg_gain / avg_loss

    return 100 - (100 / (1 + rs))


# ==========================================
# CHECK VOLATILITY 50
# ==========================================

def check_market():

    response = request({
        "active_symbols": "brief"
    })

    symbols = response.get("active_symbols", [])

    available = [
        item.get("symbol")
        for item in symbols
        if isinstance(item, dict)
    ]

    logging.info("Checking V50 market...")

    if SYMBOL not in available:

        raise RuntimeError(
            "Volatility 50 R_50 is not currently listed."
        )

    logging.info("Volatility 50 market confirmed.")


# ==========================================
# GET MARKET CANDLES
# ==========================================

def get_candles():

    response = request({

        "ticks_history": SYMBOL,

        "end": "latest",

        "count": CANDLE_COUNT,

        "style": "candles",

        "granularity": TIMEFRAME

    })

    candles = response.get("candles", [])

    if len(candles) < 220:

        raise RuntimeError(
            "Not enough candles for indicators."
        )

    # Exclude the currently forming candle.
    closed_candles = candles[:-1]

    closes = [
        float(candle["close"])
        for candle in closed_candles
    ]

    return closes


# ==========================================
# GENERATE TRADING SIGNAL
# ==========================================

def generate_signal(closes):

    fast = ema_series(closes, FAST_EMA)

    slow = ema_series(closes, SLOW_EMA)

    trend = ema_series(closes, TREND_EMA)

    rsi = calculate_rsi(closes)

    previous_fast = fast[-2]
    current_fast = fast[-1]

    previous_slow = slow[-2]
    current_slow = slow[-1]

    current_trend = trend[-1]

    price = closes[-1]

    logging.info("------------------------------")
    logging.info("DERIV VOLATILITY 50")
    logging.info("Price: %s", price)
    logging.info("EMA 9: %.4f", current_fast)
    logging.info("EMA 21: %.4f", current_slow)
    logging.info("EMA 200: %.4f", current_trend)
    logging.info("RSI: %.2f", rsi)

    bullish_cross = (
        previous_fast <= previous_slow
        and current_fast > current_slow
    )

    bearish_cross = (
        previous_fast >= previous_slow
        and current_fast < current_slow
    )

    if (
        bullish_cross
        and price > current_trend
        and 50 <= rsi <= 70
    ):

        logging.info("BUY SIGNAL: RISE")

        return "RISE"

    if (
        bearish_cross
        and price < current_trend
        and 30 <= rsi <= 50
    ):

        logging.info("SELL SIGNAL: FALL")

        return "FALL"

    logging.info("No valid trading signal.")

    return None


# ==========================================
# EXECUTE DEMO TRADE
# ==========================================

def place_trade(direction, currency):

    global daily_trades

    # Deriv's documented Rise/Fall contract mapping.
    contract_type = (
        "PUT" if direction == "RISE" else "CALL"
    )

    logging.info(
        "Requesting %s contract proposal...",
        direction
    )

    proposal = request({

        "proposal": 1,

        "amount": STAKE,

        "basis": "stake",

        "contract_type": contract_type,

        "currency": currency,

        "duration": CONTRACT_DURATION,

        "duration_unit": DURATION_UNIT,

        "underlying_symbol": SYMBOL

    })

    proposal_id = proposal["proposal"]["id"]

    purchase = request({

        "buy": proposal_id,

        "price": STAKE

    })

    contract = purchase["buy"]

    daily_trades += 1

    logging.info("DEMO TRADE PURCHASED")
    logging.info("Contract ID: %s", contract["contract_id"])
    logging.info("Direction: %s", direction)
    logging.info("Stake: %s %s", STAKE, currency)

    return contract["contract_id"]


# ==========================================
# MONITOR OPEN TRADE
# ==========================================

def monitor_trade(contract_id):

    global daily_profit
    global consecutive_losses

    logging.info("Monitoring open contract...")

    while True:

        response = request({

            "proposal_open_contract": 1,

            "contract_id": contract_id

        })

        contract = response.get(
            "proposal_open_contract", {}
        )

        if contract.get("is_sold"):

            profit = float(contract.get("profit", 0))

            daily_profit += profit

            if profit < 0:
                consecutive_losses += 1
            else:
                consecutive_losses = 0

            logging.info("------------------------------")
            logging.info("TRADE COMPLETED")
            logging.info("Trade profit: %.2f", profit)
            logging.info("Daily profit: %.2f", daily_profit)
            logging.info(
                "Consecutive losses: %s",
                consecutive_losses
            )

            return

        time.sleep(5)


# ==========================================
# DAILY RISK MANAGEMENT
# ==========================================

def reset_daily_stats():

    global trading_day
    global daily_trades
    global daily_profit
    global consecutive_losses

    today = time.strftime("%Y-%m-%d")

    if today != trading_day:

        trading_day = today

        daily_trades = 0
        daily_profit = 0.0
        consecutive_losses = 0

        logging.info("New trading day. Limits reset.")


def trading_allowed():

    reset_daily_stats()

    if daily_trades >= MAX_TRADES_PER_DAY:

        logging.warning("Daily trade limit reached.")
        return False

    if daily_profit <= -MAX_DAILY_LOSS:

        logging.warning("Daily loss limit reached.")
        return False

    if consecutive_losses >= MAX_CONSECUTIVE_LOSSES:

        logging.warning("Consecutive loss limit reached.")
        return False

    return True


# ==========================================
# MAIN BOT
# ==========================================

def main():

    global ws

    logging.info("STARTING V50 DEMO BOT")

    currency = connect()

    check_market()

    while True:

        try:

            if not trading_allowed():

                logging.info(
                    "Trading paused until the next trading day."
                )

                time.sleep(300)
                continue

            closes = get_candles()

            signal = generate_signal(closes)

            if signal:

                contract_id = place_trade(
                    signal,
                    currency
                )

                monitor_trade(contract_id)

            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:

            logging.info("Bot stopped by user.")

            break

        except Exception as error:

            logging.exception("BOT ERROR: %s", error)

            logging.info(
                "Stopping to avoid duplicate trades. "
                "Check the open Deriv positions before restarting."
            )

            break

    if ws:
        ws.close()


if __name__ == "__main__":
    main()
