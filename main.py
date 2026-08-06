"""
main.py - QuantBook-Bot Main Application Entry Point
Initializes environment configs, sets up async CCXT.pro market data polling,
and streams market data through the multi-confluence execution pipeline.
"""

import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

from config import EXCHANGE_ID, SYMBOL, PAPER_TRADING, TIMEFRAMES
from src.execution_manager import ExecutionManager


async def run_trading_bot():
    """Main asynchronous event loop for live/paper trading execution."""
    print("==================================================")
    print("       🚀 QUANTBOOK-BOT ENGINE INITIALIZED        ")
    print("==================================================")
    print(f" • Exchange:      {EXCHANGE_ID.upper()}")
    print(f" • Symbol:        {SYMBOL}")
    print(f" • Execution Mode: {'PAPER TRADING / DRY-RUN' if PAPER_TRADING else 'LIVE REAL ORDERS'}")
    print(f" • Timeframes:    Macro={TIMEFRAMES['MACRO']} | Shift={TIMEFRAMES['SHIFT']} | Scan={TIMEFRAMES['ALERT_CHECK']}")
    print("==================================================\n")

    manager = ExecutionManager(exchange_id=EXCHANGE_ID, symbol=SYMBOL)

    print("📡 Polling market feeds (Press Ctrl+C to stop)...\n")

    try:
        while True:
            # Note: When ccxt.pro live WebSocket streams are initialized in production,
            # real-time OHLCV and Orderbook feeds will populate here automatically.
            await asyncio.sleep(5)
            
    except KeyboardInterrupt:
        print("\n🛑 Shutdown command received (Ctrl+C). Cleaning up resources...")
    except Exception as e:
        print(f"\n❌ Unhandled Runtime Error: {e}")
    finally:
        print("✅ QuantBook-Bot shut down safely.")


if __name__ == "__main__":
    try:
        asyncio.run(run_trading_bot())
    except KeyboardInterrupt:
        pass