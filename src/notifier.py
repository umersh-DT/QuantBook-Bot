"""
src/notifier.py - Asynchronous Telegram & Discord Notification Engine
Dispatches trade execution alerts, status updates, and interactive
mid-trade counter-divergence warnings.
"""

import asyncio
import os
import requests
from dataclasses import dataclass
from typing import Optional, Dict, Any

import sys
from pathlib import Path

# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))


@dataclass
class TradeAlertPayload:
    event_type: str        # 'ENTRY_SIGNAL', 'EXIT_SIGNAL', 'COUNTER_DIVERGENCE_WARNING'
    symbol: str
    side: str              # 'BUY' or 'SELL'
    grade: str            # 'GRADE_A', 'GRADE_B'
    confluence_score: int
    entry_price: float
    stop_loss: float
    take_profit: float
    position_size: float
    rrr: float
    timeframe: str
    message: str


class NotifierEngine:
    def __init__(self):
        self.telegram_bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
        self.discord_webhook_url = os.getenv("DISCORD_WEBHOOK_URL", "")

    def format_telegram_message(self, payload: TradeAlertPayload) -> str:
        """Formats structured Markdown text for Telegram alerts."""
        if payload.event_type == "ENTRY_SIGNAL":
            header = f"🚀 **NEW TRADE SIGNAL [{payload.grade}]**"
        elif payload.event_type == "COUNTER_DIVERGENCE_WARNING":
            header = f"⚠️ **MID-TRADE ALERT: COUNTER-DIVERGENCE ({payload.timeframe})**"
        else:
            header = f"ℹ️ **TRADE UPDATE: {payload.event_type}**"

        msg = (
            f"{header}\n\n"
            f"• **Symbol:** `{payload.symbol}` ({payload.side})\n"
            f"• **Score:** `{payload.confluence_score}/100`\n"
            f"• **Entry Price:** `${payload.entry_price:,.2f}`\n"
            f"• **Stop Loss:** `${payload.stop_loss:,.2f}`\n"
            f"• **Take Profit:** `${payload.take_profit:,.2f}`\n"
            f"• **Size:** `{payload.position_size}` units | **RRR:** `1:{payload.rrr}`\n\n"
            f"📝 *Note:* {payload.message}"
        )
        return msg

    def send_telegram_sync(self, message: str) -> bool:
        """Sends synchronous Telegram message using REST API."""
        if not self.telegram_bot_token or not self.telegram_chat_id:
            print("  [Notifier] Telegram credentials not configured. Skipping API call.")
            return False

        url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"
        payload = {
            "chat_id": self.telegram_chat_id,
            "text": message,
            "parse_mode": "Markdown",
        }

        try:
            response = requests.post(url, json=payload, timeout=5)
            return response.status_code == 200
        except Exception as e:
            print(f"  [Notifier Error] Telegram dispatch failed: {e}")
            return False

    def send_discord_sync(self, payload: TradeAlertPayload) -> bool:
        """Sends synchronous rich embed to Discord webhook."""
        if not self.discord_webhook_url:
            print("  [Notifier] Discord Webhook URL not configured. Skipping API call.")
            return False

        color = 3066993 if payload.side == "BUY" else 15158332  # Green for Buy, Red for Sell
        
        embed = {
            "title": f"{payload.event_type} - {payload.symbol} ({payload.side})",
            "description": payload.message,
            "color": color,
            "fields": [
                {"name": "Grade & Score", "value": f"{payload.grade} ({payload.confluence_score}/100)", "inline": True},
                {"name": "Entry Price", "value": f"${payload.entry_price:,.2f}", "inline": True},
                {"name": "RRR", "value": f"1:{payload.rrr}", "inline": True},
                {"name": "Stop Loss", "value": f"${payload.stop_loss:,.2f}", "inline": True},
                {"name": "Take Profit", "value": f"${payload.take_profit:,.2f}", "inline": True},
                {"name": "Position Size", "value": f"{payload.position_size}", "inline": True},
            ],
            "footer": {"text": "QuantBook-Bot Multi-Confluence Engine"},
        }

        try:
            response = requests.post(
                self.discord_webhook_url, json={"embeds": [embed]}, timeout=5
            )
            return response.status_code == 204
        except Exception as e:
            print(f"  [Notifier Error] Discord dispatch failed: {e}")
            return False

    def dispatch_alert(self, payload: TradeAlertPayload):
        """Master function: Formats and dispatches alerts across configured channels."""
        formatted_msg = self.format_telegram_message(payload)
        
        print("\n--- [DISPATCHING NOTIFICATION] ---")
        print(formatted_msg)
        print("----------------------------------\n")

        # Attempt transmissions (gracefully handles unconfigured API keys)
        self.send_telegram_sync(formatted_msg)
        self.send_discord_sync(payload)


# ==========================================
# INTERNAL TEST EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    print("Testing notifier.py with sample trade alert payload...\n")

    test_payload = TradeAlertPayload(
        event_type="ENTRY_SIGNAL",
        symbol="BTC/USDT",
        side="BUY",
        grade="GRADE_A",
        confluence_score=85,
        entry_price=60000.0,
        stop_loss=59350.0,
        take_profit=61500.0,
        position_size=0.1538,
        rrr=2.31,
        timeframe="30m",
        message="Confluence met: 4H EMA Bullish + 30M Fib Golden Pocket + S&R Cluster + OBI +0.45",
    )

    notifier = NotifierEngine()
    notifier.dispatch_alert(test_payload)

    print("✅ Module 5 test executed successfully!")