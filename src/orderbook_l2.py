"""
src/orderbook_l2.py - L2 Order Book Microstructure Engine
Processes CCXT.pro real-time order book WebSocket feeds:
1. Calculates Order Book Imbalance (OBI) across top 20 levels
2. Detects large limit order walls (>= 5x top 20 average volume)
3. Implements 3-second anti-spoofing wall persistence filter
"""

import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np

import sys
from pathlib import Path

# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import ORDERBOOK_CONFIG


@dataclass
class OrderBookMetrics:
    obi: float
    is_bullish_obi: bool
    is_bearish_obi: bool
    top_bid_price: float
    top_ask_price: float
    bid_wall_detected: bool
    ask_wall_detected: bool
    bid_wall_price: Optional[float]
    ask_wall_price: Optional[float]
    anti_spoof_passed: bool


class OrderBookL2Engine:
    def __init__(
        self,
        depth_limit: int = ORDERBOOK_CONFIG["DEPTH_LIMIT"],
        obi_bull_thresh: float = ORDERBOOK_CONFIG["OBI_BULL_THRESH"],
        obi_bear_thresh: float = ORDERBOOK_CONFIG["OBI_BEAR_THRESH"],
        wall_multiplier: float = ORDERBOOK_CONFIG["WALL_MULTIPLIER"],
        spoof_filter_sec: float = ORDERBOOK_CONFIG["SPOOF_FILTER_SEC"],
    ):
        self.depth_limit = depth_limit
        self.obi_bull_thresh = obi_bull_thresh
        self.obi_bear_thresh = obi_bear_thresh
        self.wall_multiplier = wall_multiplier
        self.spoof_filter_sec = spoof_filter_sec

        # Wall Persistence Tracking: {price_level: first_seen_timestamp}
        self.detected_walls: Dict[float, float] = {}

    def calculate_obi(
        self, bids: List[Tuple[float, float]], asks: List[Tuple[float, float]]
    ) -> float:
        """Calculates Order Book Imbalance (OBI) across top L2 levels."""
        top_bids = bids[: self.depth_limit]
        top_asks = asks[: self.depth_limit]

        bid_volume = sum(vol for _, vol in top_bids)
        ask_volume = sum(vol for _, vol in top_asks)

        total_volume = bid_volume + ask_volume
        if total_volume == 0:
            return 0.0

        obi = (bid_volume - ask_volume) / total_volume
        return round(obi, 4)

    def detect_walls_and_spoofing(
        self,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        current_time: Optional[float] = None,
    ) -> Tuple[bool, bool, Optional[float], Optional[float], bool]:
        """Identifies order walls (>= 5x avg) and enforces 3-second persistence."""
        if current_time is None:
            current_time = time.time()

        top_bids = bids[: self.depth_limit]
        top_asks = asks[: self.depth_limit]

        avg_bid_vol = np.mean([vol for _, vol in top_bids]) if top_bids else 0
        avg_ask_vol = np.mean([vol for _, vol in top_asks]) if top_asks else 0

        bid_wall_found, ask_wall_found = False, False
        bid_wall_price, ask_wall_price = None, None
        anti_spoof_passed = False

        # Scan Bids for Wall
        for price, vol in top_bids:
            if vol >= avg_bid_vol * self.wall_multiplier:
                bid_wall_found = True
                bid_wall_price = price
                if price not in self.detected_walls:
                    self.detected_walls[price] = current_time
                break

        # Scan Asks for Wall
        for price, vol in top_asks:
            if vol >= avg_ask_vol * self.wall_multiplier:
                ask_wall_found = True
                ask_wall_price = price
                if price not in self.detected_walls:
                    self.detected_walls[price] = current_time
                break

        # Cleanup disappeared walls from tracking memory
        active_prices = {price for price, _ in top_bids + top_asks}
        self.detected_walls = {
            p: t for p, t in self.detected_walls.items() if p in active_prices
        }

        # Check anti-spoofing persistence (>= 3 seconds)
        for price, first_seen in self.detected_walls.items():
            if (current_time - first_seen) >= self.spoof_filter_sec:
                anti_spoof_passed = True
                break

        return (
            bid_wall_found,
            ask_wall_found,
            bid_wall_price,
            ask_wall_price,
            anti_spoof_passed,
        )

    def process_orderbook(
        self,
        orderbook: Dict[str, List[Tuple[float, float]]],
        current_time: Optional[float] = None,
    ) -> OrderBookMetrics:
        """Master function to process raw orderbook dict into solidified metrics."""
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])

        if not bids or not asks:
            return OrderBookMetrics(
                obi=0.0,
                is_bullish_obi=False,
                is_bearish_obi=False,
                top_bid_price=0.0,
                top_ask_price=0.0,
                bid_wall_detected=False,
                ask_wall_detected=False,
                bid_wall_price=None,
                ask_wall_price=None,
                anti_spoof_passed=False,
            )

        obi = self.calculate_obi(bids, asks)
        (
            bid_wall,
            ask_wall,
            bid_price,
            ask_price,
            anti_spoof,
        ) = self.detect_walls_and_spoofing(bids, asks, current_time)

        return OrderBookMetrics(
            obi=obi,
            is_bullish_obi=(obi >= self.obi_bull_thresh),
            is_bearish_obi=(obi <= self.obi_bear_thresh),
            top_bid_price=bids[0][0],
            top_ask_price=asks[0][0],
            bid_wall_detected=bid_wall,
            ask_wall_detected=ask_wall,
            bid_wall_price=bid_price,
            ask_wall_price=ask_price,
            anti_spoof_passed=anti_spoof,
        )


# ==========================================
# INTERNAL TEST EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    print("Testing orderbook_l2.py with synthetic L2 depth data...\n")

    # Generate Synthetic L2 Order Book with Heavy Bid Imbalance & Order Wall
    synthetic_bids = [(60000 - i * 10, 2.0) for i in range(20)]
    synthetic_bids[2] = (59980.0, 50.0)  # Large Bid Wall (50 BTC vs ~2 BTC avg)

    synthetic_asks = [(60005 + i * 10, 1.5) for i in range(20)]

    mock_orderbook = {"bids": synthetic_bids, "asks": synthetic_asks}

    engine = OrderBookL2Engine()

    # Simulate T=0s (Wall first seen)
    t0 = time.time()
    metrics_t0 = engine.process_orderbook(mock_orderbook, current_time=t0)

    print(f"📊 L2 Metrics at T=0s:")
    print(f"  • OBI: {metrics_t0.obi} (Bullish: {metrics_t0.is_bullish_obi})")
    print(f"  • Bid Wall Detected?: {'YES' if metrics_t0.bid_wall_detected else 'NO'} at ${metrics_t0.bid_wall_price}")
    print(f"  • Anti-Spoofing Passed (>=3s)?: {'YES' if metrics_t0.anti_spoof_passed else 'NO'}")

    # Simulate T=3.5s (Wall persisted past 3s threshold)
    t1 = t0 + 3.5
    metrics_t1 = engine.process_orderbook(mock_orderbook, current_time=t1)

    print(f"\n⏱️ L2 Metrics at T=3.5s (Wall Persistence Check):")
    print(f"  • Anti-Spoofing Passed (>=3s)?: {'YES' if metrics_t1.anti_spoof_passed else 'NO'}")

    print("\n✅ Module 3 test executed successfully!")