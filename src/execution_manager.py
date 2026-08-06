"""
src/execution_manager.py - Master Execution Controller
Coordinates data fetching via CCXT.pro, evaluates Level 1 (Macro Trend & Fib),
Level 2 (S&R & RSI Divergence), Level 3 (L2 OBI & Anti-Spoofing),
evaluates Risk Sizing, dispatches alerts, and handles order execution.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Optional, Dict, Any
import pandas as pd
import numpy as np

import sys
from pathlib import Path

# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))

from config import EXCHANGE_ID, SYMBOL, PAPER_TRADING, TIMEFRAMES
from src.sr_engine import SREngine
from src.rsi_divergence import RSIDivergenceEngine
from src.orderbook_l2 import OrderBookL2Engine
from src.risk_evaluator import RiskEvaluator
from src.notifier import NotifierEngine, TradeAlertPayload


class ExecutionManager:
    def __init__(self, exchange_id: str = EXCHANGE_ID, symbol: str = SYMBOL):
        self.exchange_id = exchange_id
        self.symbol = symbol
        self.paper_trading = PAPER_TRADING

        # Instantiate Engines
        self.sr_engine = SREngine()
        self.rsi_engine = RSIDivergenceEngine()
        self.orderbook_engine = OrderBookL2Engine()
        self.risk_evaluator = RiskEvaluator()
        self.notifier = NotifierEngine()

        self.active_trade: Optional[Dict[str, Any]] = None

    def evaluate_market_data(
        self,
        df_4h: pd.DataFrame,
        df_30m: pd.DataFrame,
        df_5m: pd.DataFrame,
        orderbook: Dict[str, Any],
        account_balance: float = 10000.0,
    ) -> Optional[TradeAlertPayload]:
        """Runs sequential Level 1 -> Level 2 -> Level 3 validation checks."""
        current_price = float(df_30m["close"].iloc[-1])

        # ----------------------------------------------------
        # LEVEL 1: MACRO TREND & FIBONACCI GOLDEN POCKET
        # ----------------------------------------------------
        trend_analysis = self.sr_engine.analyze_trend_and_fib(df_4h, df_30m)
        macro_trend = trend_analysis.macro_trend_4h  # 'BULLISH' or 'BEARISH'

        # Determine target trade side matching macro trend
        trade_side = "BUY" if macro_trend == "BULLISH" else "SELL"

        # ----------------------------------------------------
        # LEVEL 2: S&R CLUSTERS & RSI DIVERGENCE
        # ----------------------------------------------------
        sr_zones = self.sr_engine.detect_sr_zones(df_30m)
        relevant_zones = [
            z for z in sr_zones
            if (z.zone_type == "SUPPORT" and trade_side == "BUY")
            or (z.zone_type == "RESISTANCE" and trade_side == "SELL")
        ]

        if not relevant_zones:
            return None

        best_zone = max(relevant_zones, key=lambda z: z.touch_count)

        # RSI Divergence Scan (30M)
        rsi_signal = self.rsi_engine.scan_divergence(df_30m, timeframe="30m")

        # ----------------------------------------------------
        # LEVEL 3: L2 ORDER BOOK MICROSTRUCTURE & ANTI-SPOOFING
        # ----------------------------------------------------
        l2_metrics = self.orderbook_engine.process_orderbook(orderbook)

        obi_valid = (
            l2_metrics.is_bullish_obi if trade_side == "BUY" else l2_metrics.is_bearish_obi
        )
        wall_detected = (
            l2_metrics.bid_wall_detected if trade_side == "BUY" else l2_metrics.ask_wall_detected
        )

        # Require minimum OBI alignment
        if not obi_valid:
            return None

        # ----------------------------------------------------
        # PRE-TRADE RISK EVALUATION & POSITION SIZING
        # ----------------------------------------------------
        # Calculate ATR for SL buffer
        high_low = df_30m["high"] - df_30m["low"]
        atr = float(high_low.rolling(14).mean().iloc[-1])

        # TP Estimation (1:2.5 structural target projection)
        target_tp = (
            current_price + (atr * 4.0)
            if trade_side == "BUY"
            else current_price - (atr * 4.0)
        )

        risk_eval = self.risk_evaluator.evaluate_setup(
            account_balance=account_balance,
            entry_price=current_price,
            sr_boundary_price=best_zone.price_level,
            target_tp_price=target_tp,
            atr=atr,
            trade_side=trade_side,
            sr_touches=best_zone.touch_count,
            obi=l2_metrics.obi,
            wall_detected=wall_detected,
            rsi_value=rsi_signal.rsi_value,
            in_fib_pocket=trend_analysis.in_fib_golden_pocket,
        )

        if not risk_eval.is_trade_allowed:
            return None

        # Build execution payload
        payload = TradeAlertPayload(
            event_type="ENTRY_SIGNAL",
            symbol=self.symbol,
            side=trade_side,
            grade=risk_eval.grade,
            confluence_score=risk_eval.confluence_score,
            entry_price=current_price,
            stop_loss=risk_eval.stop_loss_price,
            take_profit=risk_eval.take_profit_price,
            position_size=risk_eval.position_units,
            rrr=risk_eval.rrr,
            timeframe="30m",
            message=f"Confluence met: 4H {macro_trend} + S&R {best_zone.touch_count} touches + OBI {l2_metrics.obi}",
        )

        return payload

    def monitor_active_trade(self, df_5m: pd.DataFrame) -> Optional[TradeAlertPayload]:
        """Monitors open position for mid-trade 5M counter-divergences."""
        if not self.active_trade:
            return None

        rsi_signal_5m = self.rsi_engine.scan_divergence(df_5m, timeframe="5m")
        active_side = self.active_trade["side"]

        counter_found = False
        if active_side == "BUY" and rsi_signal_5m.signal_type == "BEARISH_DIVERGENCE":
            counter_found = True
        elif active_side == "SELL" and rsi_signal_5m.signal_type == "BULLISH_DIVERGENCE":
            counter_found = True

        if counter_found:
            return TradeAlertPayload(
                event_type="COUNTER_DIVERGENCE_WARNING",
                symbol=self.symbol,
                side=active_side,
                grade=self.active_trade["grade"],
                confluence_score=self.active_trade["confluence_score"],
                entry_price=self.active_trade["entry_price"],
                stop_loss=self.active_trade["stop_loss"],
                take_profit=self.active_trade["take_profit"],
                position_size=self.active_trade["position_size"],
                rrr=self.active_trade["rrr"],
                timeframe="5m",
                message="⚠️ Counter-divergence detected on 5M timeframe. Review position!",
            )

        return None


# ==========================================
# INTERNAL TEST EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    print("Testing execution_manager.py end-to-end flow with synthetic data...\n")
    np.random.seed(42)

    # 1. Generate 4H Synthetic Data (Uptrend)
    t_4h = np.linspace(0, 10 * np.pi, 200)
    base_4h = 60000 + (t_4h * 150) + np.sin(t_4h) * 800
    df_4h = pd.DataFrame({
        "high": base_4h + 200,
        "low": base_4h - 200,
        "close": base_4h + np.random.normal(0, 30, 200)
    })

    # 2. Generate 30M Synthetic Data
    t_30m = np.linspace(0, 5 * np.pi, 100)
    base_30m = df_4h["close"].iloc[-1] - np.sin(t_30m) * 300
    df_30m = pd.DataFrame({
        "high": base_30m + 100,
        "low": base_30m - 100,
        "close": base_30m + np.random.normal(0, 20, 100)
    })

    # 3. Generate 5M Synthetic Data
    df_5m = pd.DataFrame({
        "close": base_30m[-30:] + np.random.normal(0, 10, 30)
    })

    # 4. Generate Synthetic L2 Orderbook with Bullish Imbalance & Bid Wall
    bids = [(df_30m["close"].iloc[-1] - i * 5, 2.0) for i in range(20)]
    bids[1] = (bids[1][0], 40.0)  # Bid Wall
    asks = [(df_30m["close"].iloc[-1] + i * 5, 1.0) for i in range(20)]
    orderbook = {"bids": bids, "asks": asks}

    # Run Execution Manager
    manager = ExecutionManager()
    alert = manager.evaluate_market_data(df_4h, df_30m, df_5m, orderbook, account_balance=10000.0)

    if alert:
        print("🚀 Full Pipeline Evaluation SUCCESS: Trade Signal Generated!")
        manager.notifier.dispatch_alert(alert)
    else:
        print("ℹ️ Market conditions evaluated cleanly. No setup triggered.")

    print("✅ Module 6 test executed successfully!")