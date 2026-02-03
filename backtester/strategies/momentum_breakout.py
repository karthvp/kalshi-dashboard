"""
Momentum Breakout Strategy
Enters when price breaks above recent highs with volume confirmation
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class MomentumBreakoutStrategy(BaseStrategy):
    name = "Momentum Breakout"
    strategy_id = "momentum-breakout"
    strategy_type = "momentum"
    description = "Identifies strong price momentum and enters when price breaks above recent highs with volume confirmation. Uses trailing stops to capture extended moves."

    preferred_categories = ["Indices", "Crypto", "Stocks"]
    optimal_timeframes = ["4h", "24h"]

    default_params = {
        'lookback_period': 20,
        'breakout_threshold': 0.02,  # 2% above high
        'volume_multiplier': 1.5,
        'trailing_stop_pct': 0.03,
        'take_profit_pct': 0.10,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < self.params['lookback_period']:
            return Signal.NONE

        # Calculate indicators
        indicators = self.calculate_indicators(history)

        current_price = candle['close']
        highest_price = indicators.get('highest_20', current_price)
        volume_sma = indicators.get('volume_sma', 0)
        current_volume = candle.get('volume', 0)

        # Breakout conditions
        price_breakout = current_price > highest_price * (1 + self.params['breakout_threshold'])
        volume_confirmation = volume_sma > 0 and current_volume > volume_sma * self.params['volume_multiplier']

        # Additional momentum confirmation using EMA
        ema_12 = indicators.get('ema_12')
        ema_26 = indicators.get('ema_26')
        ema_bullish = ema_12 and ema_26 and ema_12 > ema_26

        if price_breakout and volume_confirmation and ema_bullish:
            return Signal.BUY

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        # Calculate profit/loss percentage
        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price
        else:
            pnl_pct = (entry_price - current_price) / entry_price

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Trailing stop - check if we've had a peak and now dropped
        if len(history) >= 5:
            recent_high = max(c['high'] for c in history[-5:])
            drawdown_from_peak = (recent_high - current_price) / recent_high

            if drawdown_from_peak > self.params['trailing_stop_pct'] and pnl_pct > 0:
                return True, "Trailing Stop"

        # Stop loss
        if pnl_pct <= -self.params['trailing_stop_pct']:
            return True, "Stop Loss"

        return False, ""
