
import os
import requests

from config import BOT_TOKEN, REQUEST_TIMEOUT


CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"


def send_message(message):
    if not BOT_TOKEN or not CHANNEL_ID:
        print("Telegram credentials are missing.")
        return False

    # Only allow private Telegram channel IDs
    if not CHANNEL_ID.startswith("-100"):
        print("Invalid private channel ID.")
        return False

    url = f"{TELEGRAM_API}/sendMessage"

    try:
        response = requests.post(
            url,
            json={
                "chat_id": CHANNEL_ID,
                "text": message[:4000],
                "disable_web_page_preview": True
            },
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            print("Telegram rejected the message:", result)
            return False

        print("Telegram channel message sent.")
        return True

    except requests.RequestException as error:
        print("Telegram error:", error)
        return False


def send_project_alert(project):
    name = project.get("project_name", "Unknown")
    symbol = project.get("token_symbol", "UNKNOWN")

    credibility = project.get("credibility_score", 0)
    risk = project.get("risk_score", 0)
    risk_level = project.get("risk_level", "UNKNOWN")

    status = project.get("status", "discovered")
    source = project.get("source", "Unknown")

    contract = project.get("contract_address") or "Not available"

    flags = project.get("risk_flags", [])
    warnings = project.get("warnings", [])

    message = (
        "🚀 TON RADAR | NEW ALERT\n\n"
        f"Project: {name}\n"
        f"Token: {symbol}\n"
        f"Status: {status}\n\n"
        f"Information score: {credibility}/100\n"
        f"Risk score: {risk}/100 ({risk_level})\n\n"
        f"Source: {source}\n"
        f"Contract: {contract}\n"
    )

    if project.get("article_url"):
        message += f"\n🔗 Announcement: {project['article_url']}\n"

    if flags:
        message += "\n⚠️ Risk flags:\n"
        for flag in flags[:8]:
            message += f"• {flag}\n"

    if warnings:
        message += "\nℹ️ Missing information:\n"
        for warning in warnings[:8]:
            message += f"• {warning}\n"

    message += (
        "\n⚠️ Preliminary automated analysis. "
        "Not financial advice."
    )

    return send_message(message)


def send_text(text):
    return send_message(text)
