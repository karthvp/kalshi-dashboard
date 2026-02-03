"""
Breakout Consolidation Strategy
Trades breakouts from tight consolidation ranges
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class BreakoutConsolidationStrategy(BaseStrategy):
    name = "Breakout Consolidation"
    strategy_id = "breakout-consolidation"
    strategy_type = "breakout"
    description = "Identifies tight consolidation ranges and trades the breakout. Enters when price breaks out of a defined range with increased volume."

    preferred_categories = ["Crypto", "Indices", "Tech"]
    optimal_timeframes = ["1h", "4h"]

    default_params = {
        'consolidation_periods': 10,
        'range_threshold_pct': 0.05,  # Max 5% range for consolidation
        'breakout_threshold_pct': 0.02,  # 2% above/below range
        'volume_multiplier': 1.3,
        'stop_loss_pct': 0.03,
        'take_profit_pct': 0.08,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        period = self.params['consolidation_periods']
        if len(history) < period:
            return Signal.NONE

        indicators = self.calculate_indicators(history)

        # Look at recent consolidation period
        recent_history = history[-period:]
        highs = [c['high'] for c in recent_history]
        lows = [c['low'] for c in recent_history]

        range_high = max(highs)
        range_low = min(lows)

        if range_low == 0:
            return Signal.NONE

        range_pct = (range_high - range_low) / range_low

        # Check if we're in consolidation (tight range)
        if range_pct > self.params['range_threshold_pct']:
            return Signal.NONE

        current_price = candle['close']
        current_volume = candle.get('volume', 0)
        volume_sma = indicators.get('volume_sma', 0)

        # Check for volume confirmation
        volume_confirmed = volume_sma > 0 and current_volume > volume_sma * self.params['volume_multiplier']

        # Breakout above consolidation range
        breakout_threshold = range_high * (1 + self.params['breakout_threshold_pct'])
        if current_price > breakout_threshold and volume_confirmed:
            return Signal.BUY

        # Breakdown below consolidation range
        breakdown_threshold = range_low * (1 - self.params['breakout_threshold_pct'])
        if current_price < breakdown_threshold and volume_confirmed:
            return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price
        else:
            pnl_pct = (entry_price - current_price) / entry_price

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Stop loss
        if pnl_pct <= -self.params['stop_loss_pct']:
            return True, "Stop Loss"

        # Check for failed breakout (price returns into range)
        if len(history) >= self.params['consolidation_periods']:
            recent = history[-self.params['consolidation_periods']:]
            range_high = max(c['high'] for c in recent)
            range_low = min(c['low'] for c in recent)
            mid_point = (range_high + range_low) / 2

            if position.direction == 'long' and current_price < mid_point:
                return True, "Failed Breakout"
            elif position.direction == 'short' and current_price > mid_point:
                return True, "Failed Breakout"

        return False, ""
