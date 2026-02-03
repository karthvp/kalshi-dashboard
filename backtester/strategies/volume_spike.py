"""
Volume Spike Reversal Strategy
Detects unusual volume spikes that often precede price reversals
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class VolumeSpikeStrategy(BaseStrategy):
    name = "Volume Spike Reversal"
    strategy_id = "volume-spike"
    strategy_type = "volume"
    description = "Detects unusual volume spikes that often precede price reversals. Enters counter-trend positions when volume exceeds 3x average with price at extremes."

    preferred_categories = ["Crypto", "Indices", "Commodities"]
    optimal_timeframes = ["1h", "4h"]

    default_params = {
        'volume_spike_threshold': 3.0,  # 3x average volume
        'price_extreme_pct': 0.15,  # Price within 15% of high/low
        'hold_period_hours': 2,
        'stop_loss_pct': 0.05,
        'take_profit_pct': 0.08,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < 20:
            return Signal.NONE

        indicators = self.calculate_indicators(history)

        current_price = candle['close']
        current_volume = candle.get('volume', 0)
        volume_sma = indicators.get('volume_sma', 0)

        if volume_sma == 0:
            return Signal.NONE

        # Check for volume spike
        volume_ratio = current_volume / volume_sma
        is_volume_spike = volume_ratio >= self.params['volume_spike_threshold']

        if not is_volume_spike:
            return Signal.NONE

        # Check price extremes
        highest = indicators.get('highest_20', current_price)
        lowest = indicators.get('lowest_20', current_price)
        price_range = highest - lowest

        if price_range == 0:
            return Signal.NONE

        # Price position relative to range (0 = at low, 1 = at high)
        price_position = (current_price - lowest) / price_range

        # RSI confirmation
        rsi = indicators.get('rsi', 50)

        # Volume spike at price extreme with RSI confirmation
        if price_position <= self.params['price_extreme_pct'] and rsi < 30:
            # Price at low with oversold RSI - potential reversal up
            return Signal.BUY
        elif price_position >= (1 - self.params['price_extreme_pct']) and rsi > 70:
            # Price at high with overbought RSI - potential reversal down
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

        # Time-based exit (simplified - would need timestamp comparison in real impl)
        # For backtesting, we'll use a simpler approach
        return False, ""
