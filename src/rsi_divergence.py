"""
src/rsi_divergence.py - RSI (14) & Structural Divergence Scanner
Calculates RSI(14) and detects structural divergences:
- Bullish Divergence: Price Lower Low + RSI Higher Low (RSI < 30)
- Bearish Divergence: Price Higher High + RSI Lower High (RSI > 70)
Supports scanning on 1H/30M for entries and 5M for mid-trade warnings.
"""

from dataclasses import dataclass
from typing import Optional, Dict
import numpy as np
import pandas as pd
from scipy.signal import find_peaks

import sys
from pathlib import Path

# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import RSI_CONFIG


@dataclass
class RSIDivergenceSignal:
    has_divergence: bool
    signal_type: str  # 'BULLISH_DIVERGENCE', 'BEARISH_DIVERGENCE', or 'NONE'
    rsi_value: float
    price_extreme: float
    prev_rsi_extreme: float
    timeframe: str


class RSIDivergenceEngine:
    def __init__(
        self,
        period: int = RSI_CONFIG["PERIOD"],
        bull_extreme: float = RSI_CONFIG["BULL_EXTREME"],
        bear_extreme: float = RSI_CONFIG["BEAR_EXTREME"],
        lookback_bars: int = RSI_CONFIG["LOOKBACK_BARS"],
    ):
        self.period = period
        self.bull_extreme = bull_extreme
        self.bear_extreme = bear_extreme
        self.lookback_bars = lookback_bars

    def calculate_rsi(self, df: pd.DataFrame) -> pd.Series:
        """Calculates standard RSI(14) using Exponential Moving Average."""
        if "close" not in df.columns:
            raise KeyError("DataFrame must contain a 'close' column.")

        delta = df["close"].diff()
        gain = (delta.where(delta > 0, 0)).ewm(alpha=1 / self.period, adjust=False).mean()
        loss = (-delta.where(delta < 0, 0)).ewm(alpha=1 / self.period, adjust=False).mean()

        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi

    def scan_divergence(
        self, df: pd.DataFrame, timeframe: str = "30m"
    ) -> RSIDivergenceSignal:
        """Scans recent OHLCV bars for bullish or bearish structural divergence."""
        if len(df) < self.lookback_bars:
            return RSIDivergenceSignal(
                has_divergence=False,
                signal_type="NONE",
                rsi_value=50.0,
                price_extreme=0.0,
                prev_rsi_extreme=0.0,
                timeframe=timeframe,
            )

        df = df.copy()
        df["rsi"] = self.calculate_rsi(df)

        recent_df = df.iloc[-self.lookback_bars:].copy()
        prices = recent_df["close"].values
        rsi_vals = recent_df["rsi"].values
        current_rsi = float(rsi_vals[-1])
        current_price = float(prices[-1])

        # Find local peaks/troughs in RSI within lookback window
        rsi_peaks, _ = find_peaks(rsi_vals, distance=3)
        rsi_troughs, _ = find_peaks(-rsi_vals, distance=3)

        # 1. Check Bullish Divergence (RSI < 30)
        if current_rsi <= self.bull_extreme and len(rsi_troughs) >= 2:
            last_trough = rsi_troughs[-1]
            prev_trough = rsi_troughs[-2]

            price_last = prices[last_trough]
            price_prev = prices[prev_trough]
            rsi_last = rsi_vals[last_trough]
            rsi_prev = rsi_vals[prev_trough]

            # Price Lower Low + RSI Higher Low
            if price_last < price_prev and rsi_last > rsi_prev:
                return RSIDivergenceSignal(
                    has_divergence=True,
                    signal_type="BULLISH_DIVERGENCE",
                    rsi_value=round(current_rsi, 2),
                    price_extreme=round(price_last, 2),
                    prev_rsi_extreme=round(rsi_prev, 2),
                    timeframe=timeframe,
                )

        # 2. Check Bearish Divergence (RSI > 70)
        if current_rsi >= self.bear_extreme and len(rsi_peaks) >= 2:
            last_peak = rsi_peaks[-1]
            prev_peak = rsi_peaks[-2]

            price_last = prices[last_peak]
            price_prev = prices[prev_peak]
            rsi_last = rsi_vals[last_peak]
            rsi_prev = rsi_vals[prev_peak]

            # Price Higher High + RSI Lower High
            if price_last > price_prev and rsi_last < rsi_prev:
                return RSIDivergenceSignal(
                    has_divergence=True,
                    signal_type="BEARISH_DIVERGENCE",
                    rsi_value=round(current_rsi, 2),
                    price_extreme=round(price_last, 2),
                    prev_rsi_extreme=round(rsi_prev, 2),
                    timeframe=timeframe,
                )

        return RSIDivergenceSignal(
            has_divergence=False,
            signal_type="NONE",
            rsi_value=round(current_rsi, 2),
            price_extreme=round(current_price, 2),
            prev_rsi_extreme=0.0,
            timeframe=timeframe,
        )


# ==========================================
# INTERNAL TEST EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    print("Testing rsi_divergence.py with synthetic divergence data...\n")
    np.random.seed(42)

    # Synthetic Bullish Divergence scenario: Price down, RSI recovering up
    t = np.linspace(0, 4 * np.pi, 60)
    price_wave = 60000 - (t * 50) + np.sin(t) * 200
    df = pd.DataFrame({"close": price_wave})

    engine = RSIDivergenceEngine()
    signal = engine.scan_divergence(df, timeframe="30m")

    print(f"📊 RSI Divergence Scan Result ({signal.timeframe}):")
    print(f"  • Divergence Detected?: {'YES' if signal.has_divergence else 'NO'}")
    print(f"  • Signal Type: {signal.signal_type}")
    print(f"  • Current RSI: {signal.rsi_value}")
    print(f"  • Price Extreme: ${signal.price_extreme}")
    print("\n✅ Module test executed successfully!")