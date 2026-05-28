# =============================================================================
#  TradingView --> Telegram  Webhook Server
#  Deploy on Render (render.com) or Railway (railway.app) -- both FREE
#
#  Flow:
#    TradingView alert fires
#    --> POST to  https://your-app.onrender.com/webhook?secret=YOUR_SECRET
#    --> This server formats the message
#    --> Sends to your Telegram bot
# =============================================================================

from flask import Flask, request, jsonify
import requests
import os
from datetime import datetime, timezone

app = Flask(__name__)

# ── CONFIGURATION  (override via environment variables on Render/Railway) ──
TELEGRAM_BOT_TOKEN = os.environ.get(
    "TELEGRAM_BOT_TOKEN",
    "8698183706:AAFGtbfHFkD0AydZlyAGlRagsaLpWyhWJpw"
)
TELEGRAM_CHAT_ID = os.environ.get(
    "TELEGRAM_CHAT_ID",
    "-1001224392243"
)
# Change this to something private -- add it to your TradingView webhook URL
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "tv2tg_secret_2025")


# ── TELEGRAM HELPER ────────────────────────────────────────────────────────
def send_telegram(text: str) -> bool:
    """Send a plain-text message to Telegram. Returns True on success."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=10
        )
        if resp.status_code != 200:
            print(f"Telegram error: {resp.status_code}  {resp.text}")
        return resp.status_code == 200
    except Exception as exc:
        print(f"Telegram exception: {exc}")
        return False


# ── MESSAGE FORMATTER ──────────────────────────────────────────────────────
def format_signal(data: dict) -> str:
    """
    Build a clean Telegram message from the TradingView JSON payload.

    Expected JSON keys (all optional except 'action'):
        symbol    : "CRUDEOIL"
        exchange  : "MCX"
        action    : "BUY" | "SHORT" | "SELL" | "COVER"
        price     : closing price at alert time
        high      : bar high
        low       : bar low
        interval  : "15" (minutes)
        time      : "2025-09-24 12:30"
        note      : any extra text you add in the alert message
    """
    symbol   = str(data.get("symbol",   "")).strip()
    exchange = str(data.get("exchange", "")).strip()
    action   = str(data.get("action",   "ALERT")).strip().upper()
    price    = str(data.get("price",    "N/A")).strip()
    high     = str(data.get("high",     "")).strip()
    low      = str(data.get("low",      "")).strip()
    interval = str(data.get("interval", "N/A")).strip()
    note     = str(data.get("note",     "")).strip()

    # Time: use payload time if provided, else current UTC
    raw_time = data.get("time", "")
    if raw_time:
        time_str = str(raw_time).strip()
    else:
        time_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    sym_full = f"{symbol}.{exchange}" if exchange else symbol

    # Header line per action
    headers = {
        "BUY":   "== BUY SIGNAL ==",
        "SHORT": "== SHORT SIGNAL ==",
        "SELL":  "== SELL  (Exit Long) ==",
        "COVER": "== COVER (Exit Short) ==",
    }
    header = headers.get(action, f"== {action} ==")

    lines = [
        header,
        "-" * len(header),
        f"Symbol  : {sym_full}",
        f"Action  : {action}",
        f"Price   : {price}",
    ]

    if high:
        lines.append(f"High    : {high}")
    if low:
        lines.append(f"Low     : {low}")

    lines.append(f"TF      : {interval} min")
    lines.append(f"Time    : {time_str}")

    if note:
        lines.append(f"Note    : {note}")

    return "\n".join(lines)


# ── ROUTES ─────────────────────────────────────────────────────────────────
@app.route("/", methods=["GET"])
def health():
    """Health check -- confirms server is running."""
    return jsonify({
        "status":  "running",
        "service": "TradingView --> Telegram Webhook",
        "usage":   "POST /webhook?secret=YOUR_SECRET  with JSON body"
    })


@app.route("/webhook", methods=["POST"])
def webhook():
    """
    Main endpoint.  TradingView sends a POST here when an alert fires.

    URL format:
        https://your-app.onrender.com/webhook?secret=tv2tg_secret_2025

    Body (set this in TradingView alert 'Message' field):
        {
          "symbol":   "{{ticker}}",
          "exchange": "{{exchange}}",
          "action":   "BUY",
          "price":    "{{close}}",
          "high":     "{{high}}",
          "low":      "{{low}}",
          "interval": "{{interval}}",
          "time":     "{{timenow}}"
        }
    """
    # ── 1. Authenticate ──
    secret = request.args.get("secret") or request.headers.get("X-Webhook-Secret", "")
    if secret != WEBHOOK_SECRET:
        print(f"Unauthorized request from {request.remote_addr}")
        return jsonify({"error": "Unauthorized"}), 401

    # ── 2. Parse JSON ──
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "Empty or invalid JSON body"}), 400

    # ── 3. Format & Send ──
    msg = format_signal(data)
    print(f"Sending to Telegram:\n{msg}\n")
    ok  = send_telegram(msg)

    return jsonify({
        "status":  "sent" if ok else "telegram_error",
        "message": msg
    }), 200 if ok else 502


@app.route("/test", methods=["GET"])
def test():
    """
    Quick test -- hit this URL in browser to verify bot token + chat ID work.
    https://your-app.onrender.com/test
    """
    sample = {
        "symbol":   "CRUDEOIL",
        "exchange": "MCX",
        "action":   "SHORT",
        "price":    "6850.00",
        "high":     "6875.00",
        "low":      "6840.00",
        "interval": "15",
        "time":     datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "note":     "Test signal from webhook server"
    }
    msg = format_signal(sample)
    ok  = send_telegram(msg)
    return jsonify({
        "status":  "ok" if ok else "telegram_error",
        "message": msg
    })


# ── ENTRY POINT ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
