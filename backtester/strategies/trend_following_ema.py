"""
Trend Following EMA Strategy
Classic EMA crossover strategy for capturing sustained trends
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class TrendFollowingEMAStrategy(BaseStrategy):
    name = "Trend Following EMA"
    strategy_id = "trend-following-ema"
    strategy_type = "trend"
    description = "Classic EMA crossover strategy using 12/26 EMAs. Enters on golden cross, exits on death cross or trailing stop. Best for trending markets."

    preferred_categories = ["Indices", "Economics", "Stocks"]
    optimal_timeframes = ["4h", "24h"]

    default_params = {
        'fast_ema': 12,
        'slow_ema': 26,
        'trend_filter_ema': 50,
        'trailing_stop_pct': 0.04,
        'take_profit_pct': 0.12,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < self.params['trend_filter_ema']:
            return Signal.NONE

        indicators = self.calculate_indicators(history)

        ema_12 = indicators.get('ema_12')
        ema_26 = indicators.get('ema_26')
        sma_50 = indicators.get('sma_50')

        if not all([ema_12, ema_26, sma_50]):
            return Signal.NONE

        current_price = candle['close']

        # Need previous EMAs for crossover detection
        if len(history) < self.params['slow_ema'] + 2:
            return Signal.NONE

        # Calculate previous EMAs
        prev_closes = [c['close'] for c in history[:-1]]
        prev_ema_12 = self._ema(prev_closes, 12)
        prev_ema_26 = self._ema(prev_closes, 26)

        if not prev_ema_12 or not prev_ema_26:
            return Signal.NONE

        # Golden cross - fast EMA crosses above slow EMA
        golden_cross = prev_ema_12 <= prev_ema_26 and ema_12 > ema_26

        # Death cross - fast EMA crosses below slow EMA
        death_cross = prev_ema_12 >= prev_ema_26 and ema_12 < ema_26

        # Trend filter - only trade in direction of longer trend
        uptrend = current_price > sma_50
        downtrend = current_price < sma_50

        if golden_cross and uptrend:
            return Signal.BUY

        if death_cross and downtrend:
            return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        indicators = self.calculate_indicators(history)
        ema_12 = indicators.get('ema_12')
        ema_26 = indicators.get('ema_26')

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price

            # Exit on death cross
            if ema_12 and ema_26 and ema_12 < ema_26:
                return True, "EMA Cross Exit"
        else:
            pnl_pct = (entry_price - current_price) / entry_price

            # Exit on golden cross
            if ema_12 and ema_26 and ema_12 > ema_26:
                return True, "EMA Cross Exit"

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Stop loss
        if pnl_pct <= -self.params['trailing_stop_pct']:
            return True, "Stop Loss"

        return False, ""
