"""
src/risk_evaluator.py - Confluence Risk Evaluator & Position Sizer
1. Calculates dynamic position sizing based on fixed account equity risk
2. Computes a 0-100 Confluence Risk Score across L1, L2, and L3 filters
3. Enforces Minimum Risk-to-Reward Ratio (>= 1:2) and SL placement bounds
"""

from dataclasses import dataclass
from typing import Optional, Tuple
import sys
from pathlib import Path

# Add root directory to path for config access
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import RISK_CONFIG


@dataclass
class SetupRiskEvaluation:
    grade: str                # 'GRADE_A' (Low Risk), 'GRADE_B' (Moderate), 'GRADE_C' (High Risk)
    confluence_score: int     # 0 to 100 score
    allocated_risk_pct: float # 0.01 (1%) or 0.005 (0.5%)
    position_units: float     # Calculated asset contracts/units
    entry_price: float
    stop_loss_price: float
    take_profit_price: float
    rrr: float
    is_trade_allowed: bool
    rejection_reason: Optional[str]


class RiskEvaluator:
    def __init__(
        self,
        risk_per_trade_pct: float = RISK_CONFIG["RISK_PER_TRADE_PCT"],
        min_rrr: float = RISK_CONFIG["MIN_RRR"],
        atr_buffer_mult: float = RISK_CONFIG["ATR_BUFFER_MULT"],
    ):
        self.risk_per_trade_pct = risk_per_trade_pct
        self.min_rrr = min_rrr
        self.atr_buffer_mult = atr_buffer_mult

    def calculate_confluence_score(
        self,
        sr_touches: int,
        obi: float,
        wall_detected: bool,
        rsi_value: float,
        in_fib_pocket: bool,
    ) -> int:
        """Calculates a 0-100 Confluence Score based on setup parameters."""
        score = 0

        # 1. S&R Zone Strength (Max 25 pts)
        if sr_touches >= 5:
            score += 25
        elif sr_touches >= 3:
            score += 15

        # 2. OBI Imbalance Intensity (Max 25 pts)
        abs_obi = abs(obi)
        if abs_obi >= 0.50:
            score += 25
        elif abs_obi >= 0.35:
            score += 15

        # 3. Order Wall Presence & Anti-Spoofing (Max 25 pts)
        if wall_detected:
            score += 25

        # 4. RSI Extreme Depth & Fib Pocket (Max 25 pts)
        if rsi_value <= 25 or rsi_value >= 75:
            score += 15
        elif rsi_value <= 30 or rsi_value >= 70:
            score += 10

        if in_fib_pocket:
            score += 10

        return min(score, 100)

    def evaluate_setup(
        self,
        account_balance: float,
        entry_price: float,
        sr_boundary_price: float,
        target_tp_price: float,
        atr: float,
        trade_side: str,  # 'BUY' or 'SELL'
        sr_touches: int,
        obi: float,
        wall_detected: bool,
        rsi_value: float,
        in_fib_pocket: bool,
    ) -> SetupRiskEvaluation:
        """Master function: evaluates setup quality, RRR, and computes position sizing."""
        # 1. Calculate Structural Stop Loss with ATR Buffer
        if trade_side == "BUY":
            stop_loss = sr_boundary_price - (atr * self.atr_buffer_mult)
            risk_per_unit = entry_price - stop_loss
            reward_per_unit = target_tp_price - entry_price
        else:  # SELL
            stop_loss = sr_boundary_price + (atr * self.atr_buffer_mult)
            risk_per_unit = stop_loss - entry_price
            reward_per_unit = entry_price - target_tp_price

        # Check for invalid SL placement
        if risk_per_unit <= 0:
            return SetupRiskEvaluation(
                grade="GRADE_C",
                confluence_score=0,
                allocated_risk_pct=0.0,
                position_units=0.0,
                entry_price=entry_price,
                stop_loss_price=stop_loss,
                take_profit_price=target_tp_price,
                rrr=0.0,
                is_trade_allowed=False,
                rejection_reason="Invalid Stop Loss relative to Entry Price",
            )

        # 2. Calculate Risk-to-Reward Ratio (RRR)
        rrr = round(reward_per_unit / risk_per_unit, 2)
        if rrr < self.min_rrr:
            return SetupRiskEvaluation(
                grade="GRADE_C",
                confluence_score=0,
                allocated_risk_pct=0.0,
                position_units=0.0,
                entry_price=entry_price,
                stop_loss_price=round(stop_loss, 2),
                take_profit_price=target_tp_price,
                rrr=rrr,
                is_trade_allowed=False,
                rejection_reason=f"RRR ({rrr}) below minimum threshold ({self.min_rrr})",
            )

        # 3. Calculate Confluence Score and Grade
        score = self.calculate_confluence_score(
            sr_touches, obi, wall_detected, rsi_value, in_fib_pocket
        )

        if score >= 80:
            grade = "GRADE_A"
            allocated_risk_pct = self.risk_per_trade_pct  # 1.0%
        elif score >= 60:
            grade = "GRADE_B"
            allocated_risk_pct = self.risk_per_trade_pct * 0.5  # 0.5%
        else:
            return SetupRiskEvaluation(
                grade="GRADE_C",
                confluence_score=score,
                allocated_risk_pct=0.0,
                position_units=0.0,
                entry_price=entry_price,
                stop_loss_price=round(stop_loss, 2),
                take_profit_price=target_tp_price,
                rrr=rrr,
                is_trade_allowed=False,
                rejection_reason=f"Confluence Score ({score}) below minimum Grade B threshold (60)",
            )

        # 4. Position Sizing Calculation
        cash_risk_amount = account_balance * allocated_risk_pct
        position_units = round(cash_risk_amount / risk_per_unit, 4)

        return SetupRiskEvaluation(
            grade=grade,
            confluence_score=score,
            allocated_risk_pct=allocated_risk_pct,
            position_units=position_units,
            entry_price=entry_price,
            stop_loss_price=round(stop_loss, 2),
            take_profit_price=target_tp_price,
            rrr=rrr,
            is_trade_allowed=True,
            rejection_reason=None,
        )


# ==========================================
# INTERNAL TEST EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    print("Testing risk_evaluator.py with sample setup metrics...\n")

    evaluator = RiskEvaluator()

    # Test Scenario: $10,000 account, Long setup on BTC at $60,000
    res = evaluator.evaluate_setup(
        account_balance=10000.0,
        entry_price=60000.0,
        sr_boundary_price=59500.0, # Support at $59,500
        target_tp_price=61500.0,   # TP target at $61,500
        atr=100.0,                 # ATR = 100 -> SL = 59500 - 150 = 59350
        trade_side="BUY",
        sr_touches=5,              # +25 pts
        obi=0.45,                  # +15 pts
        wall_detected=True,        # +25 pts
        rsi_value=28.0,            # +10 pts
        in_fib_pocket=True,        # +10 pts -> Total = 85 pts (Grade A)
    )

    print(f"📊 Risk Evaluation Results:")
    print(f"  • Trade Allowed?: {'YES' if res.is_trade_allowed else 'NO'}")
    print(f"  • Setup Grade: {res.grade} (Score: {res.confluence_score}/100)")
    print(f"  • Risk Allocated: {res.allocated_risk_pct * 100}%")
    print(f"  • Position Sizing: {res.position_units} BTC")
    print(f"  • Stop Loss: ${res.stop_loss_price} | Take Profit: ${res.take_profit_price}")
    print(f"  • Risk-to-Reward Ratio (RRR): 1:{res.rrr}")

    print("\n✅ Module 4 test executed successfully!")