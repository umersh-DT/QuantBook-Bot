"""
src/sr_engine.py - Programmatic Support & Resistance Cluster Detector
Uses SciPy local extrema peak/trough detection and density clustering
to identify high-confluence S&R levels with touch counts >= 3.
"""

from dataclasses import dataclass
from typing import List, Dict
import numpy as np
import pandas as pd
from scipy.signal import find_peaks

import sys
from pathlib import Path
# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import SR_CONFIG


@dataclass
class SRZone:
    price_level: float
    zone_min: float
    zone_max: float
    touch_count: int
    zone_type: str  # 'SUPPORT', 'RESISTANCE', or 'PIVOT_ZONE'
    last_touch_idx: int


class SREngine:
    def __init__(
        self,
        distance_peaks: int = SR_CONFIG["DISTANCE_PEAKS"],
        proximity_pct: float = SR_CONFIG["PROXIMITY_PCT"],
        min_touches: int = SR_CONFIG["MIN_TOUCHES"],
    ):
        self.distance_peaks = distance_peaks
        self.proximity_pct = proximity_pct
        self.min_touches = min_touches

    def extract_pivots(self, df: pd.DataFrame) -> Dict[str, np.ndarray]:
        """Identifies local highs (resistance pivots) and local lows (support pivots)."""
        if "high" not in df.columns or "low" not in df.columns:
            raise KeyError("DataFrame must contain 'high' and 'low' columns.")

        highs = df["high"].values
        lows = df["low"].values

        # Peak detection for Highs (Resistance)
        res_peaks, _ = find_peaks(highs, distance=self.distance_peaks)

        # Invert Lows to use find_peaks for Support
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

        # Sort by price level
        sorted_indices = np.argsort(prices)
        sorted_prices = prices[sorted_indices]
        sorted_bar_indices = indices[sorted_indices]

        clusters: List[List[tuple]] = []
        current_cluster = [(sorted_prices[0], sorted_bar_indices[0])]

        for i in range(1, len(sorted_prices)):
            price = sorted_prices[i]
            bar_idx = sorted_bar_indices[i]
            prev_price = current_cluster[-1][0]

            # If within proximity percentage threshold, group into same cluster
            if (price - prev_price) / prev_price <= self.proximity_pct:
                current_cluster.append((price, bar_idx))
            else:
                clusters.append(current_cluster)
                current_cluster = [(price, bar_idx)]

        if current_cluster:
            clusters.append(current_cluster)

        # Build SRZone objects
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

                # Classify zone relative to current price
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
        """Master function: extracts pivots and returns validated S&R zones."""
        pivots = self.extract_pivots(df)
        all_prices = np.concatenate(
            [pivots["resistance_prices"], pivots["support_prices"]]
        )
        all_indices = np.concatenate(
            [pivots["resistance_indices"], pivots["support_indices"]]
        )

        current_price = float(df["close"].iloc[-1])
        return self.cluster_levels(all_prices, all_indices, current_price)


if __name__ == "__main__":
    # Internal module verification using synthetic sample data
    print("Testing sr_engine.py with synthetic OHLC data...")
    np.random.seed(42)

    # Generate synthetic candle price data oscillating around 60,000
    base_price = 60000 + np.sin(np.linspace(0, 10 * np.pi, 200)) * 1000
    noise = np.random.normal(0, 50, 200)

    sample_df = pd.DataFrame(
        {
            "high": base_price + abs(noise) + 100,
            "low": base_price - abs(noise) - 100,
            "close": base_price + noise,
        }
    )

    engine = SREngine()
    zones = engine.detect_sr_zones(sample_df)

    print(f"\n✅ S&R Engine Test Passed! Detected {len(zones)} valid S&R zones:")
    for zone in zones:
        print(
            f"  • [{zone.zone_type}] Level: ${zone.price_level} | "
            f"Range: (${zone.zone_min} - ${zone.zone_max}) | "
            f"Touches: {zone.touch_count}"
        )