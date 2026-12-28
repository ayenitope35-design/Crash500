
import os, json, requests, websocket
from collections import deque

APP_ID = os.environ["DERIV_APP_ID"]
TOKEN = os.environ["DERIV_API_TOKEN"]
SYMBOL = "CRASH500"
STAKE = 0.35
DURATION = 5
MAX_TRADES = 5
FAST_EMA = 9
SLOW_EMA = 21
COOLDOWN_TICKS = 10
BASE = "https://api.derivws.com"
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Deriv-App-ID": APP_ID, "Content-Type": "application/json"}
prices = deque(maxlen=300)
req_id = 0

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for v in values[1:]:
        result = v * k + result * (1 - k)
    return result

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

def place_trade(ws, direction):
    proposal = send_req(ws, {
        "proposal": 1, "amount": STAKE, "basis": "stake",
        "contract_type": direction, "currency": "USD",
        "duration": DURATION, "duration_unit": "t",
        "underlying_symbol": SYMBOL,
    })
    p = proposal["proposal"]
    print("Proposal:", p.get("display_value"), "Payout:", p.get("payout"))
    buy = send_req(ws, {"buy": p["id"], "price": STAKE})
    print("BOUGHT:", buy["buy"].get("contract_id"), buy["buy"].get("longcode"))

def main():
    print("Getting demo account...")
    r = requests.get(f"{BASE}/trading/v1/options/accounts", headers=HEADERS, timeout=20)
    print("Accounts status:", r.status_code)
    if not r.ok:
        raise Exception(r.text)
    accounts = r.json().get("data", [])
    demo = None
    for a in accounts:
        print("Account:", a.get("account_id") or a.get("id"), a.get("account_type"), a.get("currency"))
        if str(a.get("account_type", "")).lower() == "demo":
            demo = a
    if not demo:
        raise Exception("No demo account found")
    account_id = demo.get("account_id") or demo.get("id")

    r = requests.post(f"{BASE}/trading/v1/options/accounts/{account_id}/otp", headers=HEADERS, timeout=20)
    if not r.ok:
        raise Exception(r.text)
    ws_url = r.json()["data"]["url"]
    print("Connecting to Deriv demo...")
    ws = websocket.create_connection(ws_url, timeout=20)
    print("CONNECTED. DEMO CONFIRMED.")

    history = send_req(ws, {"ticks_history": SYMBOL, "count": 100, "end": "latest", "style": "ticks"})
    for price in history["history"]["prices"]:
        prices.append(float(price))
    print("Price history loaded:", len(prices))

    ws.send(json.dumps({"ticks": SYMBOL, "subscribe": 1}))
    ws.settimeout(None)
    trades = 0
    tick_count = 0
    last_trade_tick = -999

    while trades < MAX_TRADES:
        msg = json.loads(ws.recv())
        if "error" in msg:
            print("Deriv error:", msg["error"].get("message"))
            continue
        tick = msg.get("tick")
        if not tick:
            continue
        prices.append(float(tick["quote"]))
        tick_count += 1
        if len(prices) < SLOW_EMA + 2:
            continue
        values = list(prices)
        fast_now, slow_now = ema(values, FAST_EMA), ema(values, SLOW_EMA)
        fast_before, slow_before = ema(values[:-1], FAST_EMA), ema(values[:-1], SLOW_EMA)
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
                trades += 1
                last_trade_tick = tick_count
                print("Trades completed:", trades, "/", MAX_TRADES)
            except Exception as e:
                print("Trade failed:", e)
                last_trade_tick = tick_count

    print("SESSION LIMIT REACHED.")
    ws.close()

if __name__ == "__main__":
    main()
