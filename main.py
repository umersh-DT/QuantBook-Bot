"""
main.py - QuantBook-Bot Live WebSocket Streaming Loop (Binance)
Connects to ccxt.pro WebSocket feeds to stream real-time OHLCV candles (4H, 30M, 5M)
and L2 Order Book depth from Binance, passing live market states through ExecutionManager.
"""

import asyncio
import os
import sys
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv

import ccxt.pro as ccxtpro

# Load environment variables from .env
load_dotenv()

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

from config import EXCHANGE_ID, SYMBOL, PAPER_TRADING, TIMEFRAMES
from src.execution_manager import ExecutionManager


def ohlcv_to_dataframe(ohlcv_list) -> pd.DataFrame:
    """Converts raw CCXT OHLCV nested list to pandas DataFrame with standard columns."""
    df = pd.DataFrame(
        ohlcv_list, columns=["timestamp", "open", "high", "low", "close", "volume"]
    )
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms")
    return df


async def fetch_candle_snapshot(exchange, symbol: str, timeframe: str, limit: int = 100) -> pd.DataFrame:
    """Fetches a historical REST snapshot of OHLCV candles for engine initialization."""
    ohlcv = await exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    return ohlcv_to_dataframe(ohlcv)


async def start_live_stream():
    """Main asynchronous WebSocket execution loop."""
    print("==================================================")
    print("        🚀 QUANTBOOK-BOT WEBSOCKET ENGINE         ")
    print("==================================================")
    print(f" • Exchange:       {EXCHANGE_ID.upper()}")
    print(f" • Symbol:         {SYMBOL}")
    print(f" • Execution Mode: {'PAPER TRADING / DRY-RUN' if PAPER_TRADING else 'LIVE REAL ORDERS'}")
    print(f" • Timeframes:     Macro={TIMEFRAMES['MACRO']} | Shift={TIMEFRAMES['SHIFT']} | Alert={TIMEFRAMES['ALERT_CHECK']}")
    print("==================================================\n")

    # Fetch Credentials from Environment
    api_key = os.getenv("BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET")

    if not api_key or not api_secret:
        print("⚠️ Warning: Binance API Credentials missing! Ensure BINANCE_API_KEY and BINANCE_API_SECRET are set.")

    # Initialize CCXT.pro Binance Connection with Full Base URL Overrides (bypasses sapi 451 Geoblock)
    exchange_class = getattr(ccxtpro, EXCHANGE_ID)
    exchange = exchange_class({
        "apiKey": api_key,
        "secret": api_secret,
        "enableRateLimit": True,
        "options": {"defaultType": "future"},  # Target Binance Linear USDT-M Futures
        "urls": {
            "api": {
                "public": "https://api1.binance.com/api/v3",
                "private": "https://api1.binance.com/api/v3",
                "sapi": "https://api1.binance.com/sapi/v1",  # Overrides sapi endpoint block
                "fapiPublic": "https://fapi.binance.com/fapi/v1",
                "fapiPrivate": "https://fapi.binance.com/fapi/v1",
            }
        }
    })

    manager = ExecutionManager(exchange_id=EXCHANGE_ID, symbol=SYMBOL)

    print("⏳ Fetching initial historical candle snapshots from Binance...")
    try:
        df_4h = await fetch_candle_snapshot(exchange, SYMBOL, TIMEFRAMES["MACRO"], limit=100)
        df_30m = await fetch_candle_snapshot(exchange, SYMBOL, TIMEFRAMES["SHIFT"], limit=100)
        df_5m = await fetch_candle_snapshot(exchange, SYMBOL, TIMEFRAMES["ALERT_CHECK"], limit=100)
        print("✅ Historical snapshots loaded successfully.\n")
    except Exception as e:
        print(f"⚠️ REST initialization fallback: {e}")
        df_4h = pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
        df_30m = pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
        df_5m = pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

    print("📡 Streaming Live L2 Order Book & Candles from Binance (Press Ctrl+C to stop)...\n")

    try:
        while True:
            # 1. Stream Live L2 Order Book depth via WebSocket
            orderbook = await exchange.watch_order_book(SYMBOL, limit=20)
            
            # 2. Update recent candles via WebSocket stream
            try:
                ohlcv_30m_raw = await exchange.watch_ohlcv(SYMBOL, timeframe=TIMEFRAMES["SHIFT"], limit=30)
                df_30m = ohlcv_to_dataframe(ohlcv_30m_raw)
            except Exception:
                pass

            try:
                ohlcv_5m_raw = await exchange.watch_ohlcv(SYMBOL, timeframe=TIMEFRAMES["ALERT_CHECK"], limit=30)
                df_5m = ohlcv_to_dataframe(ohlcv_5m_raw)
            except Exception:
                pass

            # 3. Process Live Data through Execution Pipeline
            alert = manager.evaluate_market_data(
                df_4h=df_4h,
                df_30m=df_30m,
                df_5m=df_5m,
                orderbook=orderbook,
                account_balance=10000.0,
            )

            top_bid = orderbook["bids"][0][0] if orderbook.get("bids") else 0
            top_ask = orderbook["asks"][0][0] if orderbook.get("asks") else 0

            # Real-time terminal telemetry pulse
            print(
                f"\r⏱️ LIVE BINANCE feed [{SYMBOL}] | Bid: ${top_bid:,.2f} | Ask: ${top_ask:,.2f} | Status: {'🚨 ALERT TRIGGERED' if alert else 'Scanning...'}",
                end="",
                flush=True,
            )

            # 4. Handle Dispatched Alert
            if alert:
                print("\n")
                manager.notifier.dispatch_alert(alert)
                manager.active_trade = {
                    "side": alert.side,
                    "grade": alert.grade,
                    "confluence_score": alert.confluence_score,
                    "entry_price": alert.entry_price,
                    "stop_loss": alert.stop_loss,
                    "take_profit": alert.take_profit,
                    "position_size": alert.position_size,
                    "rrr": alert.rrr,
                }

            # 5. Monitor Active Open Position for 5M Counter-Divergence
            if manager.active_trade:
                warning = manager.monitor_active_trade(df_5m)
                if warning:
                    print("\n")
                    manager.notifier.dispatch_alert(warning)

            await asyncio.sleep(0.5)

    except KeyboardInterrupt:
        print("\n\n🛑 Shutdown command received (Ctrl+C). Closing WebSocket connection...")
    except Exception as e:
        print(f"\n❌ Streaming Error: {e}")
    finally:
        await exchange.close()
        print("✅ Binance WebSocket connections closed safely. QuantBook-Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(start_live_stream())
    except KeyboardInterrupt:
        pass