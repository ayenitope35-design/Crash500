import asyncio
import json
import os
import websockets
from collections import deque

# ===== SETTINGS =====
SYMBOL = "1HZ25V"          # Volatility 25 (1s)
STAKE = 0.35
DURATION = 15              # ticks
EMA_PERIOD = 50
RSI_PERIOD = 14
RSI_OVERSOLD = 35
RSI_OVERBOUGHT = 65
COOLDOWN_TICKS = 15
MAX_TRADES = 10
MAX_CONSECUTIVE_LOSSES = 4
TAKE_PROFIT = 1.50
STOP_LOSS = -1.40
# ====================

APP_ID = os.environ.get("DERIV_APP_ID", "1089")`
TOKEN = os.environ.get("DERIV_API_TOKEN", "")
prices = deque(maxlen=300)

def ema(data, period):
    if len(data) < period:
        return None
    k = 2 / (period + 1)
    value = sum(list(data)[:period]) / period
    for price in list(data)[period:]:
        value = price * k + value * (1 - k)
    return value

def rsi(data, period=14):
    if len(data) < period + 1:
        return None
    gains, losses = [], []
    values = list(data)[-(period + 1):]
    for i in range(1, len(values)):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

async def main():
    trades = wins = losses = consecutive_losses = 0
    profit = 0.0
    cooldown = 0
    prev_rsi = None
    in_trade = False

    while trades < MAX_TRADES:
        try:
            uri = f"wss://ws.derivws.com/websockets/v3?app_id={APP_ID}"
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"authorize": TOKEN}))
                auth = json.loads(await ws.recv())
                if "error" in auth:
                    print("Auth error:", auth["error"]["message"], flush=True)
                    return
                print("Connected. Balance:", auth["authorize"]["balance"],
                      auth["authorize"]["currency"], flush=True)

                await ws.send(json.dumps({
                    "ticks_history": SYMBOL,
                    "count": 200,
                    "end": "latest",
                    "style": "ticks",
                    "subscribe": 1
                }))

                while trades < MAX_TRADES:
                    msg = json.loads(await ws.recv())

                    if "history" in msg:
                        prices.clear()
                        prices.extend(msg["history"]["prices"])
                        print(f"Loaded {len(prices)} ticks. Watching {SYMBOL}...", flush=True)
                        continue

                    if "tick" in msg:
                        price = msg["tick"]["quote"]
                        prices.append(price)
                        if cooldown > 0:
                            cooldown -= 1
                        if in_trade or len(prices) < 60:
                            continue

                        trend = ema(prices, EMA_PERIOD)
                        current_rsi = rsi(prices, RSI_PERIOD)
                        if trend is None or current_rsi is None:
                            continue

                        signal = None
                        if prev_rsi is not None and cooldown == 0:
                            if price > trend and prev_rsi <= RSI_OVERSOLD < current_rsi:
                                signal = "CALL"
                            elif price < trend and prev_rsi >= RSI_OVERBOUGHT > current_rsi:
                                signal = "PUT"
                        prev_rsi = current_rsi

                        if signal:
                            print(f"Signal {signal} | price={price} EMA50={trend:.4f} RSI={current_rsi:.1f}", flush=True)
                            in_trade = True
                            await ws.send(json.dumps({
                                "buy": 1,
                                "price": STAKE,
                                "parameters": {
                                    "amount": STAKE,
                                    "basis": "stake",
                                    "contract_type": signal,
                                    "currency": "USD",
                                    "duration": DURATION,
                                    "duration_unit": "t",
                                    "symbol": SYMBOL
                                }
                            }))

                    elif "buy" in msg:
                        contract_id = msg["buy"]["contract_id"]
                        print("Trade placed. Contract:", contract_id, flush=True)
                        await ws.send(json.dumps({
                            "proposal_open_contract": 1,
                            "contract_id": contract_id,
                            "subscribe": 1
                        }))

                    elif "proposal_open_contract" in msg:
                        contract = msg["proposal_open_contract"]
                        if contract.get("is_sold"):
                            trade_profit = float(contract.get("profit", 0))
                            profit += trade_profit
                            trades += 1
                            if trade_profit > 0:
                                wins += 1
                                consecutive_losses = 0
                                result = "WIN"
                            else:
                                losses += 1
                                consecutive_losses += 1
                                result = "LOSS"
                            print(f"Trade {trades}/{MAX_TRADES}: {result} {trade_profit:+.2f} | Total profit: {profit:+.2f}", flush=True)
                            in_trade = False
                            cooldown = COOLDOWN_TICKS
                            prev_rsi = None

                            if consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
                                print("Stopping: max consecutive losses reached.", flush=True)
                                trades = MAX_TRADES
                            elif profit >= TAKE_PROFIT:
                                print("Stopping: take profit reached.", flush=True)
                                trades = MAX_TRADES
                            elif profit <= STOP_LOSS:
                                print("Stopping: stop loss reached.", flush=True)
                                trades = MAX_TRADES

                    elif "error" in msg:
                        print("Error:", msg["error"]["message"], flush=True)
                        in_trade = False

        except Exception as e:
            print("Connection lost:", e, "- reconnecting in 5s...", flush=True)
            in_trade = False
            await asyncio.sleep(5)

    print(f"Final wins: {wins}, losses: {losses}, profit: {profit:+.2f}", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
