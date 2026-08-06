"""
tests/test_notifier.py - Manual Notification Trigger Simulator
Simulates a live Grade A entry signal and counter-divergence warning
to verify Telegram Bot and Discord Webhook configurations.
"""

import sys
from pathlib import Path

# Add project root directory to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.append(str(BASE_DIR))

from src.notifier import NotifierEngine, TradeAlertPayload


def run_test_simulation():
    print("==================================================")
    print("     🧪 QUANTBOOK-BOT NOTIFIER TEST ENGINE        ")
    print("==================================================\n")

    notifier = NotifierEngine()

    # 1. Simulate a Grade A Long Entry Alert
    print("1️⃣ Simulating Grade A Entry Signal Alert...")
    entry_payload = TradeAlertPayload(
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
        message="Simulated Confluence: 4H Bullish EMA99 + 30M Fib Retracement + S&R Cluster + OBI +0.48",
    )

    notifier.dispatch_alert(entry_payload)

    # 2. Simulate a 5M Counter-Divergence Warning Alert
    print("\n2️⃣ Simulating 5M Counter-Divergence Warning Alert...")
    warning_payload = TradeAlertPayload(
        event_type="COUNTER_DIVERGENCE_WARNING",
        symbol="BTC/USDT",
        side="BUY",
        grade="GRADE_A",
        confluence_score=85,
        entry_price=64850.00,
        stop_loss=64250.00,
        take_profit=66050.00,
        position_size=0.1666,
        rrr=2.0,
        timeframe="5m",
        message="⚠️ Bearish RSI Divergence detected on 5M timeframe. Consider moving SL to Break-Even or closing 50% position.",
    )

    notifier.dispatch_alert(warning_payload)

    print("\n✅ Simulation complete! Check your Telegram channel / Discord server.")


if __name__ == "__main__":
    run_test_simulation()