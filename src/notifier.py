"""
src/notifier.py - Alert & Notification Engine
Formats and dispatches structured trade signals, risk metrics, and warnings
to Telegram and Discord using asyncio requests.
"""

import os
import sys
import requests
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv, find_dotenv

# Force reload of .env file from disk on every invocation
load_dotenv(find_dotenv(), override=True)


@dataclass
class TradeAlertPayload:
    """Dataclass holding normalized trade alert fields for dispatching."""
    event_type: str            # 'ENTRY_SIGNAL', 'COUNTER_DIVERGENCE_WARNING', 'STOP_LOSS', etc.
    symbol: str               # 'BTC/USDT'
    side: str                 # 'BUY' or 'SELL'
    grade: str                # 'GRADE_A', 'GRADE_B', etc.
    confluence_score: int     # 0 to 100
    entry_price: float
    stop_loss: float
    take_profit: float
    position_size: float
    rrr: float
    timeframe: str            # '30m', '5m', etc.
    message: str              # Custom textual explanation or indicator rationale


class NotifierEngine:
    """Handles alert message generation and HTTP API dispatches to Telegram and Discord."""

    def __init__(self):
        self.telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID")
        self.discord_webhook = os.getenv("DISCORD_WEBHOOK_URL")

    def _format_telegram_message(self, payload: TradeAlertPayload) -> str:
        """Formats the payload into a markdown-styled Telegram alert."""
        icon = "🚨" if payload.event_type == "ENTRY_SIGNAL" else "⚠️"
        side_icon = "🟢" if payload.side.upper() == "BUY" else "🔴"

        msg = (
            f"{icon} *QUANTBOOK-BOT ALERT: {payload.event_type}*\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• *Symbol:* `{payload.symbol}` ({side_icon} {payload.side.upper()})\n"
            f"• *Setup Grade:* `{payload.grade}`\n"
            f"• *Confluence Score:* `{payload.confluence_score}/100`\n"
            f"• *Timeframe:* `{payload.timeframe}`\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• *Entry Price:* `${payload.entry_price:,.2f}`\n"
            f"• *Stop Loss:* `${payload.stop_loss:,.2f}`\n"
            f"• *Take Profit:* `${payload.take_profit:,.2f}`\n"
            f"• *Position Size:* `{payload.position_size:.4f}` units\n"
            f"• *RRR Gate:* `1:{payload.rrr:.1f}`\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📝 *Details:* {payload.message}"
        )
        return msg

    def send_telegram_alert(self, payload: TradeAlertPayload) -> bool:
        """Dispatches an alert to Telegram using the Bot API."""
        if not self.telegram_token or not self.telegram_chat_id:
            print("  [Notifier] Telegram credentials not configured. Skipping API call.")
            return False

        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        message_text = self._format_telegram_message(payload)

        data = {
            "chat_id": self.telegram_chat_id,
            "text": message_text,
            "parse_mode": "Markdown",
        }

        try:
            response = requests.post(url, json=data, timeout=5)
            if response.status_code == 200:
                print("  [Notifier] Telegram alert sent successfully!")
                return True
            else:
                print(f"  [Notifier] Failed to send Telegram alert. Code: {response.status_code}, Error: {response.text}")
                return False
        except Exception as e:
            print(f"  [Notifier] Exception when sending Telegram alert: {e}")
            return False

    def send_discord_alert(self, payload: TradeAlertPayload) -> bool:
        """Dispatches an embed alert to a Discord Webhook channel."""
        if not self.discord_webhook:
            print("  [Notifier] Discord Webhook URL not configured. Skipping API call.")
            return False

        color = 3066993 if payload.side.upper() == "BUY" else 15158332  # Green vs Red

        embed = {
            "title": f"🚨 QuantBook-Bot: {payload.event_type}",
            "description": payload.message,
            "color": color,
            "fields": [
                {"name": "Symbol", "value": payload.symbol, "inline": True},
                {"name": "Side", "value": payload.side.upper(), "inline": True},
                {"name": "Grade", "value": payload.grade, "inline": True},
                {"name": "Confluence Score", "value": f"{payload.confluence_score}/100", "inline": True},
                {"name": "Entry Price", "value": f"${payload.entry_price:,.2f}", "inline": True},
                {"name": "Stop Loss", "value": f"${payload.stop_loss:,.2f}", "inline": True},
                {"name": "Take Profit", "value": f"${payload.take_profit:,.2f}", "inline": True},
                {"name": "Position Size", "value": f"{payload.position_size:.4f}", "inline": True},
                {"name": "RRR", "value": f"1:{payload.rrr:.1f}", "inline": True},
            ],
            "footer": {"text": f"Timeframe: {payload.timeframe} | Execution Mode: Paper Trading"},
        }

        try:
            response = requests.post(self.discord_webhook, json={"embeds": [embed]}, timeout=5)
            if response.status_code in (200, 204):
                print("  [Notifier] Discord alert sent successfully!")
                return True
            else:
                print(f"  [Notifier] Failed to send Discord alert. Code: {response.status_code}")
                return False
        except Exception as e:
            print(f"  [Notifier] Exception when sending Discord alert: {e}")
            return False

    def dispatch_alert(self, payload: TradeAlertPayload):
        """Helper method to dispatch an alert to all configured channels simultaneously."""
        self.send_telegram_alert(payload)
        self.send_discord_alert(payload)


if __name__ == "__main__":
    # Internal quick test
    test_notifier = NotifierEngine()
    test_payload = TradeAlertPayload(
        event_type="ENTRY_SIGNAL",
        symbol="BTC/USDT",
        side="BUY",
        grade="GRADE_A",
        confluence_score=85,
        entry_price=64850.00,
        stop_loss=64250.00,
        take_profit=66050.00,
        position_size=0.1666,
        rrr=2.0,
        timeframe="30m",
        message="Test alert directly from notifier.py execution",
    )
    test_notifier.dispatch_alert(test_payload)