from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import urllib.request
import urllib.parse
import json
import math

PORT = 8080


def api_key():
    with open("config.js", "r") as f:
        text = f.read().strip()

    # Supports:
    # const API_KEY = "xxxx";
    # API_KEY = "xxxx";
    # var API_KEY = "xxxx";
    return text.split("=", 1)[1].strip().strip(";").strip('"').strip("'")


def get_candles():
    params = urllib.parse.urlencode({
        "symbol": "XAU/USD",
        "interval": "5min",
        "outputsize": 100,
        "apikey": api_key()
    })

    url = "https://api.twelvedata.com/time_series?" + params

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SAUD-GOLD-LABS/5M"}
    )

    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def ema(values, period):
    if len(values) < period:
        return None

    result = sum(values[:period]) / period
    multiplier = 2 / (period + 1)

    for value in values[period:]:
        result = (value - result) * multiplier + result

    return result


def rsi(values, period=14):
    if len(values) < period + 1:
        return None

    gains = []
    losses = []

    for i in range(1, len(values)):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):
        avg_gain = ((avg_gain * (period - 1)) + gains[i]) / period
        avg_loss = ((avg_loss * (period - 1)) + losses[i]) / period

    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def macd(values):
    fast = ema(values, 12)
    slow = ema(values, 26)

    if fast is None or slow is None:
        return None

    return fast - slow


def bollinger(values, period=20):
    if len(values) < period:
        return None

    x = values[-period:]
    middle = sum(x) / period

    variance = sum((v - middle) ** 2 for v in x) / period
    deviation = math.sqrt(variance)

    return {
        "upper": middle + 2 * deviation,
        "middle": middle,
        "lower": middle - 2 * deviation
    }


def atr(candles, period=14):
    if len(candles) < period + 1:
        return None

    tr = []

    for i in range(1, len(candles)):
        high = candles[i]["high"]
        low = candles[i]["low"]
        previous_close = candles[i - 1]["close"]

        tr.append(
            max(
                high - low,
                abs(high - previous_close),
                abs(low - previous_close)
            )
        )

    x = tr[-period:]
    return sum(x) / len(x)


def adx(candles, period=14):
    if len(candles) < period * 2:
        return None

    trs = []
    plus_dm = []
    minus_dm = []

    for i in range(1, len(candles)):
        current = candles[i]
        previous = candles[i - 1]

        up_move = current["high"] - previous["high"]
        down_move = previous["low"] - current["low"]

        plus_dm.append(
            up_move if up_move > down_move and up_move > 0 else 0
        )

        minus_dm.append(
            down_move if down_move > up_move and down_move > 0 else 0
        )

        trs.append(
            max(
                current["high"] - current["low"],
                abs(current["high"] - previous["close"]),
                abs(current["low"] - previous["close"])
            )
        )

    tr = sum(trs[-period:]) / period
    plus = sum(plus_dm[-period:]) / period
    minus = sum(minus_dm[-period:]) / period

    if tr == 0:
        return 0

    plus_di = 100 * plus / tr
    minus_di = 100 * minus / tr

    denominator = plus_di + minus_di

    if denominator == 0:
        return 0

    dx = 100 * abs(plus_di - minus_di) / denominator

    return dx


def supertrend_signal(candles):
    if len(candles) < 15:
        return "WAIT"

    a = atr(candles, 14)

    if not a:
        return "WAIT"

    last = candles[-1]

    midpoint = (last["high"] + last["low"]) / 2

    upper = midpoint + (3 * a)
    lower = midpoint - (3 * a)

    if last["close"] > upper:
        return "BUY"

    if last["close"] < lower:
        return "SELL"

    # Trend fallback using recent closes
    recent = [x["close"] for x in candles[-5:]]

    if recent[-1] > recent[0]:
        return "BUY"

    if recent[-1] < recent[0]:
        return "SELL"

    return "WAIT"


def analyze(candles):

    closes = [x["close"] for x in candles]

    price = closes[-1]

    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    rsi14 = rsi(closes, 14)
    macd_value = macd(closes)
    bb = bollinger(closes)
    atr_value = atr(candles, 14)
    adx_value = adx(candles, 14)
    st = supertrend_signal(candles)

    indicators = []

    # EMA
    ema_signal = "WAIT"

    if ema20 and ema50:
        ema_signal = "BUY" if ema20 > ema50 else "SELL"

    indicators.append({
        "name": "EMA 20 / 50",
        "signal": ema_signal,
        "value": ema20
    })

    # RSI
    rsi_signal = "WAIT"

    if rsi14 is not None:
        if 50 < rsi14 < 70:
            rsi_signal = "BUY"
        elif 30 < rsi14 < 50:
            rsi_signal = "SELL"

    indicators.append({
        "name": "RSI 14",
        "signal": rsi_signal,
        "value": rsi14
    })

    # MACD
    macd_signal = "WAIT"

    if macd_value is not None:
        macd_signal = "BUY" if macd_value > 0 else "SELL"

    indicators.append({
        "name": "MACD",
        "signal": macd_signal,
        "value": macd_value
    })

    # Bollinger
    bb_signal = "WAIT"

    if bb:
        if price > bb["middle"]:
            bb_signal = "BUY"
        elif price < bb["middle"]:
            bb_signal = "SELL"

    indicators.append({
        "name": "Bollinger Bands",
        "signal": bb_signal,
        "value": bb["middle"] if bb else None
    })

    # ADX
    adx_signal = "WAIT"

    if adx_value is not None and ema20 and ema50:
        if adx_value >= 25:
            adx_signal = "BUY" if ema20 > ema50 else "SELL"

    indicators.append({
        "name": "ADX 14",
        "signal": adx_signal,
        "value": adx_value
    })

    # Supertrend
    indicators.append({
        "name": "Supertrend",
        "signal": st,
        "value": None
    })

    buy = sum(1 for x in indicators if x["signal"] == "BUY")
    sell = sum(1 for x in indicators if x["signal"] == "SELL")

    # Strong confirmation rule
    if buy >= 5 and sell <= 1:
        final = "STRONG BUY"
    elif sell >= 5 and buy <= 1:
        final = "STRONG SELL"
    elif buy >= 4 and sell <= 2:
        final = "BUY"
    elif sell >= 4 and buy <= 2:
        final = "SELL"
    else:
        final = "WAIT"

    # Entry / risk setup
    entry_low = None
    entry_high = None
    stop_loss = None
    target1 = None
    target2 = None
    risk_reward = None

    if atr_value and final != "WAIT":

        # Entry zone based on current volatility
        zone = atr_value * 0.20

        entry_low = price - zone
        entry_high = price + zone

        risk = atr_value * 1.15

        if "BUY" in final:

            stop_loss = price - risk

            target1 = price + risk * 1.5
            target2 = price + risk * 2.3

        else:

            stop_loss = price + risk

            target1 = price - risk * 1.5
            target2 = price - risk * 2.3

        risk_reward = 1.5

    return {
        "price": price,
        "signal": final,
        "buy_score": buy,
        "sell_score": sell,
        "ema20": ema20,
        "ema50": ema50,
        "rsi": rsi14,
        "macd": macd_value,
        "adx": adx_value,
        "atr": atr_value,
        "supertrend": st,
        "bollinger": bb,
        "indicators": indicators,
        "entry_low": entry_low,
        "entry_high": entry_high,
        "stop_loss": stop_loss,
        "target1": target1,
        "target2": target2,
        "risk_reward": risk_reward
    }


class Handler(SimpleHTTPRequestHandler):

    def do_GET(self):

        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/api/analysis":

            try:

                raw = get_candles()

                if raw.get("status") != "ok":
                    raise Exception(
                        raw.get("message", "Twelve Data error")
                    )

                candles = []

                for x in reversed(raw["values"]):

                    candles.append({
                        "time": x["datetime"],
                        "open": float(x["open"]),
                        "high": float(x["high"]),
                        "low": float(x["low"]),
                        "close": float(x["close"])
                    })

                analysis = analyze(candles)

                result = {
                    "status": "ok",
                    "symbol": "XAU/USD",
                    "interval": "5min",
                    "candles": candles,
                    "analysis": analysis
                }

                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    "application/json"
                )
                self.send_header(
                    "Cache-Control",
                    "no-store"
                )
                self.end_headers()

                self.wfile.write(
                    json.dumps(result).encode()
                )

            except Exception as e:

                self.send_response(500)

                self.send_header(
                    "Content-Type",
                    "application/json"
                )

                self.end_headers()

                self.wfile.write(
                    json.dumps({
                        "status": "error",
                        "message": str(e)
                    }).encode()
                )

            return

        super().do_GET()


print("=" * 55)
print("          SAUD GOLD LABS PRO")
print("          5 MIN ANALYSIS ENGINE")
print("=" * 55)
print("Server : http://localhost:8080")
print("API    : /api/analysis")
print("Symbol : XAU/USD")
print("TF     : 5 MIN")
print("=" * 55)

server = ThreadingHTTPServer(
    ("127.0.0.1", PORT),
    Handler
)

try:
    server.serve_forever()

except KeyboardInterrupt:

    print("\nServer stopped.")

    server.server_close()
