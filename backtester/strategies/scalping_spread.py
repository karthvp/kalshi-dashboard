"""
Scalping Spread Strategy
Captures small price movements in tight spread environments
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class ScalpingSpreadStrategy(BaseStrategy):
    name = "Scalping Spread"
    strategy_id = "scalping-spread"
    strategy_type = "scalping"
    description = "Captures small bid-ask spread movements in highly liquid markets. Uses tight stops and quick profit targets for high-frequency trading."

    preferred_categories = ["Indices", "Politics", "Weather"]
    optimal_timeframes = ["5m", "15m"]

    default_params = {
        'min_spread_pct': 0.005,  # Minimum spread to trade
        'max_spread_pct': 0.02,  # Maximum spread (avoid illiquid)
        'take_profit_pct': 0.008,  # Quick 0.8% profit
        'stop_loss_pct': 0.005,  # Tight 0.5% stop
        'rsi_oversold': 25,
        'rsi_overbought': 75,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < 20:
            return Signal.NONE

        indicators = self.calculate_indicators(history)

        current_price = candle['close']
        high = candle['high']
        low = candle['low']

        # Calculate intrabar spread
        if low > 0:
            spread_pct = (high - low) / low
        else:
            return Signal.NONE

        # Check spread is in acceptable range
        if spread_pct < self.params['min_spread_pct'] or spread_pct > self.params['max_spread_pct']:
            return Signal.NONE

        rsi = indicators.get('rsi', 50)
        sma_20 = indicators.get('sma_20')

        if not sma_20:
            return Signal.NONE

        # Quick scalp entries based on RSI extremes
        if rsi < self.params['rsi_oversold'] and current_price < sma_20:
            # Oversold - quick bounce expected
            return Signal.BUY

        if rsi > self.params['rsi_overbought'] and current_price > sma_20:
            # Overbought - quick pullback expected
            return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price
        else:
            pnl_pct = (entry_price - current_price) / entry_price

        # Quick take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Tight stop loss
        if pnl_pct <= -self.params['stop_loss_pct']:
            return True, "Stop Loss"

        # Time-based exit after 3 candles (scalping is quick)
        # This would need timestamp tracking in real implementation

        return False, ""
