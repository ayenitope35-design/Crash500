import os
import sys
import json
import time
import logging
from datetime import datetime, timezone

import requests
import websocket
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# ==========================================================
# V50 AI BOT — DEMO ONLY
# ==========================================================

SYMBOL = "R_50"
STAKE = 3.0
DAILY_LOSS_LIMIT = 3.0
MAX_TRADES_PER_DAY = 35

GRANULARITY = 60
CANDLE_COUNT = 500

# Keep this false until demo signals and account verification
# have been tested successfully.
AUTO_TRADE = False

# Five-minute Rise/Fall contracts
DURATION = 5
DURATION_UNIT = "m"

APP_ID = os.getenv("DERIV_APP_ID", "").strip()
TOKEN = os.getenv("DERIV_TOKEN", "").strip()
ACCOUNT_ID = os.getenv("DERIV_ACCOUNT_ID", "").strip()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s: %(message)s"
)

log = logging.getLogger("V50_AI")


def stop(message):
    log.error(message)
    sys.exit(1)


def get_demo_websocket_url():
    """Obtain the account-specific demo WebSocket URL."""
    if not APP_ID or not TOKEN or not ACCOUNT_ID:
        stop(
            "Missing DERIV_APP_ID, DERIV_TOKEN "
            "or DERIV_ACCOUNT_ID secret."
        )

    endpoint = (
        "https://api.derivws.com/trading/v1/options/"
        f"accounts/{ACCOUNT_ID}/otp"
    )

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Deriv-App-ID": APP_ID
    }

    try:
        response = requests.post(
            endpoint,
            headers=headers,
            timeout=20
        )
        response.raise_for_status()
        result = response.json()
        url = result["data"]["url"]

        if "/demo?" not in url:
            stop("Safety check failed: this is not a DEMO URL.")

        return url

    except requests.RequestException as exc:
        stop(f"Could not obtain demo OTP: {exc}")
    except (KeyError, ValueError):
        stop("Unexpected OTP response from Deriv.")


class DerivConnection:
    def __init__(self, url):
        self.ws = websocket.create_connection(
            url,
            timeout=25
        )
        self.request_id = 0

    def request(self, payload):
        self.request_id += 1
        payload["req_id"] = self.request_id

        self.ws.send(json.dumps(payload))

        while True:
            message = json.loads(self.ws.recv())

            if message.get("req_id") == self.request_id:
                if "error" in message:
                    raise RuntimeError(
                        message["error"].get("message", str(message))
                    )
                return message

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def get_candles(conn):
    response = conn.request({
        "ticks_history": SYMBOL,
        "adjust_start_time": 1,
        "count": CANDLE_COUNT,
        "end": "latest",
        "granularity": GRANULARITY,
        "style": "candles"
    })

    candles = response.get("candles")
    if not candles or len(candles) < 220:
        raise RuntimeError("Not enough V50 candle data.")

    df = pd.DataFrame(candles)
    df["close"] = pd.to_numeric(df["close"])
    df["open"] = pd.to_numeric(df["open"])
    df["high"] = pd.to_numeric(df["high"])
    df["low"] = pd.to_numeric(df["low"])

    return df


def calculate_indicators(df):
    close = df["close"]

    df["ema9"] = close.ewm(span=9, adjust=False).mean()
    df["ema21"] = close.ewm(span=21, adjust=False).mean()
    df["ema200"] = close.ewm(span=200, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / 14,
        adjust=False
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / 14,
        adjust=False
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    fast = close.ewm(span=12, adjust=False).mean()
    slow = close.ewm(span=26, adjust=False).mean()

    df["macd"] = fast - slow
    df["macd_signal"] = df["macd"].ewm(
        span=9,
        adjust=False
    ).mean()

    df["return"] = close.pct_change()
    df["volatility"] = df["return"].rolling(14).std()

    return df.dropna().reset_index(drop=True)


def train_model(df):
    """
    Train on historical candle direction.
    This is a basic adaptive statistical classifier,
    not a guarantee of predictive accuracy.
    """
    features = [
        "ema9",
        "ema21",
        "ema200",
        "rsi",
        "macd",
        "macd_signal",
        "return",
        "volatility"
    ]

    data = df.copy()
    data["target"] = (
        data["close"].shift(-1) > data["close"]
    ).astype(int)

    data = data.iloc[:-1].dropna()

    if len(data) < 100 or data["target"].nunique() < 2:
        raise RuntimeError("Insufficient training data.")

    X = data[features]
    y = data["target"]

    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(
            max_iter=1000,
            class_weight="balanced"
        )
    )

    # Chronological holdout: train only on earlier candles.
    split = int(len(data) * 0.8)

    model.fit(X.iloc[:split], y.iloc[:split])

    test_score = model.score(
        X.iloc[split:],
        y.iloc[split:]
    )

    log.info(
        "Historical holdout accuracy: %.3f",
        test_score
    )

    # Refit on all available historical observations.
    model.fit(X, y)

    return model, features


def get_signal(df, model, features):
    latest = df.iloc[-1]
    probability = model.predict_proba(
        df[features].iloc[[-1]]
    )[0]

    probability_up = float(probability[1])

    bullish = (
        latest["ema9"] > latest["ema21"]
        and latest["close"] > latest["ema200"]
        and latest["macd"] > latest["macd_signal"]
        and 50 < latest["rsi"] < 70
        and probability_up >= 0.60
    )

    bearish = (
        latest["ema9"] < latest["ema21"]
        and latest["close"] < latest["ema200"]
        and latest["macd"] < latest["macd_signal"]
        and 30 < latest["rsi"] < 50
        and probability_up <= 0.40
    )

    if bullish:
        return "CALL", probability_up

    if bearish:
        return "PUT", probability_up

    return "NO TRADE", probability_up


def main():
    log.info("Starting V50 AI bot.")
    log.info("Symbol: %s | Stake: $%.2f", SYMBOL, STAKE)
    log.info("Automatic trading enabled: %s", AUTO_TRADE)

    if AUTO_TRADE:
        stop(
            "Automatic trading is locked in this first version. "
            "Complete demo verification first."
        )

    url = get_demo_websocket_url()
    conn = DerivConnection(url)

    try:
        log.info("Connected to DEMO endpoint.")

        candles = get_candles(conn)
        candles = calculate_indicators(candles)

        model, features = train_model(candles)

        signal, probability = get_signal(
            candles,
            model,
            features
        )

        log.info("Market: %s", SYMBOL)
        log.info("Latest close: %s", candles.iloc[-1]["close"])
        log.info("AI probability of upward movement: %.2f%%",
                 probability * 100)
        log.info("Signal: %s", signal)

        log.info(
            "Signal-only run complete. No contract was purchased."
        )

    finally:
        conn.close()


if __name__ == "__main__":
    main()
    
