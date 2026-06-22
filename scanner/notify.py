"""
scanner/notify.py
Optional Telegram push for the morning scanner shortlist.
Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in environment or .env file.

Usage (automatic — scanner.py calls this if tokens are set):
  export TELEGRAM_BOT_TOKEN=your_token
  export TELEGRAM_CHAT_ID=your_chat_id
  python scanner/scanner.py

To get your token: message @BotFather on Telegram → /newbot
To get your chat ID: message @userinfobot on Telegram
"""
import os
import requests

def send(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat  = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        return False          # silently skip if not configured
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text, "parse_mode": "HTML"},
            timeout=8)
        return r.status_code == 200
    except Exception:
        return False

def format_report(up_df, dn_df, vix: float, date_str: str) -> str:
    lines = [f"<b>FNO Morning Scanner — {date_str}</b>",
             f"VIX: <b>{vix:.2f}</b>\n"]

    if not up_df.empty:
        lines.append("🟢 <b>TRENDING UP — Call candidates</b>")
        for _, r in up_df.iterrows():
            lines.append(f"  <b>{r['symbol']}</b>  ADX {r['adx']}  "
                         f"PF {r['pf_1y']}  Score {r['score']:.3f}")
    else:
        lines.append("🟢 No trending-up setups today")

    lines.append("")
    if not dn_df.empty:
        lines.append("🔴 <b>TRENDING DOWN — Put candidates</b>")
        for _, r in dn_df.iterrows():
            lines.append(f"  <b>{r['symbol']}</b>  ADX {r['adx']}  "
                         f"PF {r['pf_1y']}  Score {r['score']:.3f}")
    else:
        lines.append("🔴 No trending-down setups today")

    lines.append("\nFull report: open scanner_report.html")
    return "\n".join(lines)
