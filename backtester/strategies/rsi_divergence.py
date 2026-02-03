"""
RSI Divergence Strategy
Identifies bullish and bearish divergences between price and RSI
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class RSIDivergenceStrategy(BaseStrategy):
    name = "RSI Divergence"
    strategy_id = "rsi-divergence"
    strategy_type = "mean-reversion"
    description = "Identifies divergences between price and RSI momentum. Bullish divergence (price lower low, RSI higher low) signals buy; bearish divergence signals sell."

    preferred_categories = ["Indices", "Crypto", "Economics"]
    optimal_timeframes = ["1h", "4h"]

    default_params = {
        'rsi_period': 14,
        'divergence_lookback': 10,
        'min_price_change': 0.02,  # 2% price movement for divergence
        'stop_loss_pct': 0.04,
        'take_profit_pct': 0.06,
    }

    def _calculate_rsi_series(self, closes: List[float], period: int = 14) -> List[float]:
        """Calculate RSI values for recent history."""
        if len(closes) < period + 1:
            return []

        rsi_values = []
        for i in range(period, len(closes)):
            subset = closes[:i+1]
            rsi = self._rsi(subset, period)
            if rsi is not None:
                rsi_values.append(rsi)

        return rsi_values

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        lookback = self.params['divergence_lookback']
        if len(history) < lookback + self.params['rsi_period']:
            return Signal.NONE

        closes = [c['close'] for c in history]
        lows = [c['low'] for c in history]
        highs = [c['high'] for c in history]

        # Calculate RSI series
        rsi_series = self._calculate_rsi_series(closes, self.params['rsi_period'])
        if len(rsi_series) < lookback:
            return Signal.NONE

        recent_closes = closes[-lookback:]
        recent_lows = lows[-lookback:]
        recent_highs = highs[-lookback:]
        recent_rsi = rsi_series[-lookback:]

        current_price = candle['close']
        current_rsi = recent_rsi[-1] if recent_rsi else 50

        # Find local lows for bullish divergence
        price_low_idx = recent_lows.index(min(recent_lows))
        rsi_low_idx = recent_rsi.index(min(recent_rsi))

        # Find local highs for bearish divergence
        price_high_idx = recent_highs.index(max(recent_highs))
        rsi_high_idx = recent_rsi.index(max(recent_rsi))

        # Bullish divergence: price makes lower low, RSI makes higher low
        if price_low_idx > lookback // 2:  # Recent low
            old_price_low = min(recent_lows[:lookback//2])
            new_price_low = min(recent_lows[lookback//2:])
            old_rsi_low = min(recent_rsi[:lookback//2])
            new_rsi_low = min(recent_rsi[lookback//2:])

            price_change = (new_price_low - old_price_low) / old_price_low if old_price_low > 0 else 0

            # Price lower low but RSI higher low = bullish divergence
            if price_change < -self.params['min_price_change'] and new_rsi_low > old_rsi_low:
                if current_rsi < 40:  # Confirm oversold
                    return Signal.BUY

        # Bearish divergence: price makes higher high, RSI makes lower high
        if price_high_idx > lookback // 2:  # Recent high
            old_price_high = max(recent_highs[:lookback//2])
            new_price_high = max(recent_highs[lookback//2:])
            old_rsi_high = max(recent_rsi[:lookback//2])
            new_rsi_high = max(recent_rsi[lookback//2:])

            price_change = (new_price_high - old_price_high) / old_price_high if old_price_high > 0 else 0

            # Price higher high but RSI lower high = bearish divergence
            if price_change > self.params['min_price_change'] and new_rsi_high < old_rsi_high:
                if current_rsi > 60:  # Confirm overbought
                    return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        indicators = self.calculate_indicators(history)
        rsi = indicators.get('rsi', 50)

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price

            # Exit when RSI reaches overbought
            if rsi > 70:
                return True, "RSI Overbought"
        else:
            pnl_pct = (entry_price - current_price) / entry_price

            # Exit when RSI reaches oversold
            if rsi < 30:
                return True, "RSI Oversold"

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Stop loss
        if pnl_pct <= -self.params['stop_loss_pct']:
            return True, "Stop Loss"

        return False, ""
