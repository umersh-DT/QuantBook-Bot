"""
src/sr_engine.py - Programmatic S&R, Trend, and Fibonacci Cluster Detector
Combines:
1. EMA 99 Macro (4H) and Shift (30M) trend detection
2. Fibonacci Retracement Golden Pocket (38.2%, 50%, 61.8%)
3. SciPy local extrema peak/trough density clustering (touch counts >= 3)
"""

from dataclasses import dataclass
from typing import List, Dict, Tuple
import numpy as np
import pandas as pd
from scipy.signal import find_peaks

import sys
from pathlib import Path

# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import SR_CONFIG, TREND_CONFIG


@dataclass
class SRZone:
    price_level: float
    zone_min: float
    zone_max: float
    touch_count: int
    zone_type: str  # 'SUPPORT', 'RESISTANCE', or 'PIVOT_ZONE'
    last_touch_idx: int


@dataclass
class TrendAnalysis:
    macro_trend_4h: str       # 'BULLISH', 'BEARISH', or 'NEUTRAL'
    shift_signal_30m: str     # 'BULLISH_SHIFT', 'BEARISH_SHIFT', or 'ALIGNED'
    ema_99_4h: float
    ema_99_30m: float
    fib_levels_4h: Dict[str, float]
    in_fib_golden_pocket: bool


class SREngine:
    def __init__(
        self,
        distance_peaks: int = SR_CONFIG["DISTANCE_PEAKS"],
        proximity_pct: float = SR_CONFIG["PROXIMITY_PCT"],
        min_touches: int = SR_CONFIG["MIN_TOUCHES"],
        ema_period: int = TREND_CONFIG["EMA_PERIOD"],
    ):
        self.distance_peaks = distance_peaks
        self.proximity_pct = proximity_pct
        self.min_touches = min_touches
        self.ema_period = ema_period

    def calculate_ema(self, series: pd.Series, period: int = 99) -> pd.Series:
        """Calculates Exponential Moving Average."""
        return series.ewm(span=period, adjust=False).mean()

    def analyze_trend_and_fib(
        self, df_4h: pd.DataFrame, df_30m: pd.DataFrame
    ) -> TrendAnalysis:
        """Determines 4H Macro trend, 30M Shift signal, and 4H Fib retracement zones."""
        # 1. Calculate EMAs
        ema_4h = self.calculate_ema(df_4h["close"], self.ema_period)
        ema_30m = self.calculate_ema(df_30m["close"], self.ema_period)

        current_price_4h = float(df_4h["close"].iloc[-1])
        current_price_30m = float(df_30m["close"].iloc[-1])

        current_ema_4h = float(ema_4h.iloc[-1])
        current_ema_30m = float(ema_30m.iloc[-1])

        # Macro Trend (4H)
        macro_trend = "BULLISH" if current_price_4h > current_ema_4h else "BEARISH"

        # Shift Check (30M vs 4H alignment)
        shift_30m = "BULLISH" if current_price_30m > current_ema_30m else "BEARISH"
        
        if shift_30m == macro_trend:
            shift_status = "ALIGNED"
        else:
            shift_status = "BULLISH_SHIFT" if shift_30m == "BULLISH" else "BEARISH_SHIFT"

        # 2. Fibonacci Retracement Calculation on 4H Swing High / Swing Low
        high_4h = float(df_4h["high"].max())
        low_4h = float(df_4h["low"].min())
        price_diff = high_4h - low_4h

        if macro_trend == "BULLISH":
            # Retracement measured down from High
            fib_382 = high_4h - (0.382 * price_diff)
            fib_500 = high_4h - (0.500 * price_diff)
            fib_618 = high_4h - (0.618 * price_diff)
            in_pocket = fib_618 <= current_price_30m <= fib_382
        else:
            # Retracement measured up from Low
            fib_382 = low_4h + (0.382 * price_diff)
            fib_500 = low_4h + (0.500 * price_diff)
            fib_618 = low_4h + (0.618 * price_diff)
            in_pocket = fib_382 <= current_price_30m <= fib_618

        fib_levels = {
            "fib_382": round(fib_382, 2),
            "fib_500": round(fib_500, 2),
            "fib_618": round(fib_618, 2),
            "swing_high": round(high_4h, 2),
            "swing_low": round(low_4h, 2),
        }

        return TrendAnalysis(
            macro_trend_4h=macro_trend,
            shift_signal_30m=shift_status,
            ema_99_4h=round(current_ema_4h, 2),
            ema_99_30m=round(current_ema_30m, 2),
            fib_levels_4h=fib_levels,
            in_fib_golden_pocket=in_pocket,
        )

    def extract_pivots(self, df: pd.DataFrame) -> Dict[str, np.ndarray]:
        """Identifies local highs (resistance pivots) and local lows (support pivots)."""
        highs = df["high"].values
        lows = df["low"].values

        res_peaks, _ = find_peaks(highs, distance=self.distance_peaks)
        sup_peaks, _ = find_peaks(-lows, distance=self.distance_peaks)

        return {
            "resistance_indices": res_peaks,
            "resistance_prices": highs[res_peaks],
            "support_indices": sup_peaks,
            "support_prices": lows[sup_peaks],
        }

    def cluster_levels(
        self, prices: np.ndarray, indices: np.ndarray, current_price: float
    ) -> List[SRZone]:
        """Groups nearby pivot points into clustered S&R price zones."""
        if len(prices) == 0:
            return []

        sorted_indices = np.argsort(prices)
        sorted_prices = prices[sorted_indices]
        sorted_bar_indices = indices[sorted_indices]

        clusters: List[List[tuple]] = []
        current_cluster = [(sorted_prices[0], sorted_bar_indices[0])]

        for i in range(1, len(sorted_prices)):
            price = sorted_prices[i]
            bar_idx = sorted_bar_indices[i]
            prev_price = current_cluster[-1][0]

            if (price - prev_price) / prev_price <= self.proximity_pct:
                current_cluster.append((price, bar_idx))
            else:
                clusters.append(current_cluster)
                current_cluster = [(price, bar_idx)]

        if current_cluster:
            clusters.append(current_cluster)

        sr_zones = []
        for cluster in clusters:
            c_prices = [p for p, _ in cluster]
            c_indices = [idx for _, idx in cluster]
            touch_count = len(cluster)

            if touch_count >= self.min_touches:
                mean_price = float(np.mean(c_prices))
                min_price = float(np.min(c_prices))
                max_price = float(np.max(c_prices))
                last_idx = int(np.max(c_indices))

                if mean_price > current_price:
                    z_type = "RESISTANCE"
                elif mean_price < current_price:
                    z_type = "SUPPORT"
                else:
                    z_type = "PIVOT_ZONE"

                sr_zones.append(
                    SRZone(
                        price_level=round(mean_price, 2),
                        zone_min=round(min_price, 2),
                        zone_max=round(max_price, 2),
                        touch_count=touch_count,
                        zone_type=z_type,
                        last_touch_idx=last_idx,
                    )
                )

        return sr_zones

    def detect_sr_zones(self, df: pd.DataFrame) -> List[SRZone]:
        """Master function for S&R detection."""
        pivots = self.extract_pivots(df)
        all_prices = np.concatenate(
            [pivots["resistance_prices"], pivots["support_prices"]]
        )
        all_indices = np.concatenate(
            [pivots["resistance_indices"], pivots["support_indices"]]
        )

        current_price = float(df["close"].iloc[-1])
        return self.cluster_levels(all_prices, all_indices, current_price)


# ==========================================
# INTERNAL TEST EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    print("Testing hybrid sr_engine.py with 4H and 30M synthetic data...\n")
    np.random.seed(42)

    # Generate 4H synthetic trend data (Uptrend)
    t_4h = np.linspace(0, 10 * np.pi, 200)
    base_4h = 60000 + (t_4h * 150) + np.sin(t_4h) * 800  # Upward trending
    df_4h = pd.DataFrame({
        "high": base_4h + 200,
        "low": base_4h - 200,
        "close": base_4h + np.random.normal(0, 30, 200)
    })

    # Generate 30M synthetic data (Pullback into Fib pocket)
    t_30m = np.linspace(0, 5 * np.pi, 100)
    base_30m = df_4h["close"].iloc[-1] - np.sin(t_30m) * 300
    df_30m = pd.DataFrame({
        "high": base_30m + 100,
        "low": base_30m - 100,
        "close": base_30m + np.random.normal(0, 20, 100)
    })

    engine = SREngine()
    trend = engine.analyze_trend_and_fib(df_4h, df_30m)
    zones = engine.detect_sr_zones(df_30m)

    print(f"📊 4H Macro Trend: {trend.macro_trend_4h} (4H EMA99: ${trend.ema_99_4h})")
    print(f"⚡ 30M Shift Signal: {trend.shift_signal_30m} (30M EMA99: ${trend.ema_99_30m})")
    print(f"🎯 4H Swing Low: ${trend.fib_levels_4h['swing_low']} | Swing High: ${trend.fib_levels_4h['swing_high']}")
    print(f"📐 4H Fib Golden Pocket (38.2% - 61.8%): ${trend.fib_levels_4h['fib_618']} - ${trend.fib_levels_4h['fib_382']}")
    print(f"📍 In Golden Pocket?: {'YES' if trend.in_fib_golden_pocket else 'NO'}")

    print(f"\n✅ Detected {len(zones)} 30M S&R Clusters:")
    for zone in zones:
        print(f"  • [{zone.zone_type}] Level: ${zone.price_level} | Touches: {zone.touch_count}")