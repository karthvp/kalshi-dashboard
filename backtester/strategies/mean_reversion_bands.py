"""
Bollinger Band Mean Reversion Strategy
Trades price returning to the mean after touching Bollinger Bands
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class MeanReversionBandsStrategy(BaseStrategy):
    name = "Bollinger Band Mean Reversion"
    strategy_id = "mean-reversion-bands"
    strategy_type = "mean-reversion"
    description = "Trades price returning to the mean after touching Bollinger Bands. Enters long at lower band, short at upper band with tight profit targets."

    preferred_categories = ["Indices", "Stocks", "Economics"]
    optimal_timeframes = ["15m", "1h"]

    default_params = {
        'bb_period': 20,
        'bb_std_dev': 2.0,
        'entry_threshold': 0.98,  # Enter when price reaches 98% of band
        'take_profit_pct': 0.02,  # Exit at 2% profit
        'stop_loss_pct': 0.03,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < self.params['bb_period']:
            return Signal.NONE

        indicators = self.calculate_indicators(history)

        current_price = candle['close']
        bb_upper = indicators.get('bb_upper')
        bb_lower = indicators.get('bb_lower')
        bb_middle = indicators.get('bb_middle')

        if not all([bb_upper, bb_lower, bb_middle]):
            return Signal.NONE

        # Calculate band width for volatility check
        band_width = (bb_upper - bb_lower) / bb_middle

        # Avoid very low volatility environments
        if band_width < 0.02:
            return Signal.NONE

        # RSI for confirmation
        rsi = indicators.get('rsi', 50)

        # Price touching lower band with oversold RSI - buy
        lower_threshold = bb_lower * (1 + (1 - self.params['entry_threshold']))
        if current_price <= lower_threshold and rsi < 35:
            return Signal.BUY

        # Price touching upper band with overbought RSI - sell
        upper_threshold = bb_upper * self.params['entry_threshold']
        if current_price >= upper_threshold and rsi > 65:
            return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        indicators = self.calculate_indicators(history)
        bb_middle = indicators.get('bb_middle', entry_price)

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price

            # Target: mean reversion to middle band or take profit
            if current_price >= bb_middle:
                return True, "Target Reached"
        else:
            pnl_pct = (entry_price - current_price) / entry_price

            if current_price <= bb_middle:
                return True, "Target Reached"

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Stop loss
        if pnl_pct <= -self.params['stop_loss_pct']:
            return True, "Stop Loss"

        return False, ""
