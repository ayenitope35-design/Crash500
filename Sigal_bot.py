
import os, json, time, requests, websocket

APP_ID = os.environ["DERIV_APP_ID"]
TOKEN = os.environ["DERIV_API_TOKEN"]

SYMBOL = "1HZ10V"          # Volatility 10 (1s)
STAKE = 0.35
DURATION = 10              # ticks
MAX_TRADES = 10
FAST_EMA = 20
SLOW_EMA = 50
COOLDOWN_TICKS = 30
MIN_GAP_PCT = 0.000003
MAX_CONSECUTIVE_LOSSES = 2
STOP_LOSS = -1.00
TAKE_PROFIT = 1.00

BASE = "https://api.derivws.com"
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Deriv-App-ID": APP_ID,
    "Content-Type": "application/json",
}

req_id = 0
prices = []

def ema(data, period):
    k = 2 / (period + 1)
    value = data[0]
    for price in data[1:]:
        value = price * k + value * (1 - k)
    return value

def send_req(ws, payload):
    global req_id
    req_id += 1
    payload["req_id"] = req_id
    ws.send(json.dumps(payload))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("req_id") != req_id:
            continue
        if "error" in msg:
            raise Exception(msg["error"].get("message", msg["error"]))
        return msg

def connect_demo():
    print("Getting demo account...")
    r = requests.get(f"{BASE}/trading/v1/options/accounts", headers=HEADERS)
    print("Accounts status:", r.status_code)
    if not r.ok:
        raise Exception(r.text)

    demo = None
    for a in r.json().get("data", []):
        print("Account:", a.get("account_id") or a.get("id"), a.get("account_type"))
        if str(a.get("account_type", "")).lower() == "demo":
            demo = a

    if not demo:
        raise Exception("No demo account found")

    account_id = demo.get("account_id") or demo.get("id")
    r = requests.post(
        f"{BASE}/trading/v1/options/accounts/{account_id}/otp",
        headers=HEADERS,
    )
    if not r.ok:
        raise Exception(r.text)

    ws_url = r.json()["data"]["url"]
    print("Connecting to Deriv demo...")
    ws = websocket.create_connection(ws_url, timeout=25)
    print("CONNECTED. DEMO CONFIRMED.")

    history = send_req(ws, {
        "ticks_history": SYMBOL,
        "count": 200,
        "end": "latest",
    })
    prices.clear()
    for price in history["history"]["prices"]:
        prices.append(float(price))
    print("Price history loaded:", len(prices))

    ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
    ws.settimeout(25)
    return ws

def wait_result(ws, contract_id):
    for _ in range(60):
        msg = send_req(ws, {
            "proposal_open_contract": 1,
            "contract_id": contract_id,
        })
        contract = msg.get("proposal_open_contract", {})
        if contract.get("is_sold") or contract.get("status") in ("won", "lost"):
            return float(contract.get("profit", 0))
        time.sleep(1)
    print("Result check timed out")
    return 0.0

def place_trade(ws, direction):
    proposal = send_req(ws, {
        "proposal": 1,
        "amount": STAKE,
        "basis": "stake",
        "contract_type": direction,
        "currency": "USD",
        "duration": DURATION,
        "duration_unit": "t",
        "underlying_symbol": SYMBOL,
    })
    p = proposal["proposal"]
    print("Proposal:", p.get("display_value"), "Payout:", p.get("payout"))
    buy = send_req(ws, {"buy": p["id"], "price": STAKE})
    contract_id = buy["buy"].get("contract_id")
    print("BOUGHT:", contract_id, buy["buy"].get("longcode"))
    profit = wait_result(ws, contract_id)
    print("RESULT:", "WIN" if profit > 0 else "LOSS", profit)
    return profit

def main():
    ws = connect_demo()

    trades = 0
    tick_count = 0
    last_trade_tick = -999
    total_profit = 0.0
    consecutive_losses = 0
    wins = 0
    losses = 0

    while trades < MAX_TRADES:
        if total_profit <= STOP_LOSS:
            print("STOP LOSS reached:", total_profit)
            break
        if total_profit >= TAKE_PROFIT:
            print("TAKE PROFIT reached:", total_profit)
            break
        if consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
            print("Stopped after", consecutive_losses, "losses in a row")
            break

        try:
            raw = ws.recv()
        except websocket.WebSocketTimeoutException:
            try:
                ws.ping()
                print("Ping sent, waiting for ticks...")
            except Exception:
                print("Connection lost, reconnecting...")
                ws = connect_demo()
            continue
        except Exception as e:
            print("Connection error:", e)
            print("Reconnecting in 5 seconds...")
            time.sleep(5)
            ws = connect_demo()
            continue

        if not raw:
            continue

        msg = json.loads(raw)
        if "error" in msg:
            print("Deriv error:", msg["error"].get("message"))
            continue

        tick = msg.get("tick")
        if not tick:
            continue

        price = float(tick["quote"])
        prices.append(price)
        tick_count += 1

        if len(prices) < SLOW_EMA + 3:
            continue
        if tick_count - last_trade_tick < COOLDOWN_TICKS:
            continue

        fast_now = ema(prices[-150:], FAST_EMA)
        slow_now = ema(prices[-150:], SLOW_EMA)
        fast_prev = ema(prices[-151:-1], FAST_EMA)
        slow_prev = ema(prices[-151:-1], SLOW_EMA)

        gap_pct = abs(fast_now - slow_now) / slow_now
        direction = None

        if fast_prev <= slow_prev and fast_now > slow_now and price > slow_now:
            direction = "CALL"
        elif fast_prev >= slow_prev and fast_now < slow_now and price < slow_now:
            direction = "PUT"

        if not direction:
            continue

        print("Signal:", direction, "Price:", price, "EMA gap %:", round(gap_pct * 100, 5))

        if gap_pct < MIN_GAP_PCT:
            print("Signal skipped, EMA gap too small")
            continue

        trades += 1
        last_trade_tick = tick_count
        print(f"Trade {trades}/{MAX_TRADES}: {direction}")

        try:
            profit = place_trade(ws, direction)
        except Exception as e:
            print("Trade error:", e)
            print("Reconnecting...")
            time.sleep(5)
            ws = connect_demo()
            continue

        total_profit += profit

        if profit > 0:
            wins += 1
            consecutive_losses = 0
        else:
            losses += 1
            consecutive_losses += 1

        print("Wins:", wins, "Losses:", losses, "Total profit:", round(total_profit, 2))

    print("Done.", trades, "trades completed.")
    print("Final wins:", wins, "losses:", losses, "profit:", round(total_profit, 2))
    ws.close()

if __name__ == "__main__":
    main()
