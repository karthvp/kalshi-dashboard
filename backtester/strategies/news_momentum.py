"""
News Momentum Strategy
Trades momentum following significant market events
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class NewsMomentumStrategy(BaseStrategy):
    name = "News Momentum"
    strategy_id = "news-momentum"
    strategy_type = "momentum"
    description = "Captures price momentum following significant events. Enters when sudden price moves occur with high volume, riding the momentum wave."

    preferred_categories = ["Politics", "Economics", "Weather"]
    optimal_timeframes = ["5m", "15m", "1h"]

    default_params = {
        'price_spike_threshold': 0.03,  # 3% sudden move
        'volume_spike_threshold': 2.5,  # 2.5x normal volume
        'momentum_confirmation_periods': 3,
        'trailing_stop_pct': 0.02,
        'take_profit_pct': 0.05,
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < 20:
            return Signal.NONE

        indicators = self.calculate_indicators(history)

        current_price = candle['close']
        current_volume = candle.get('volume', 0)
        volume_sma = indicators.get('volume_sma', 0)

        # Check for volume spike (news event indicator)
        if volume_sma == 0:
            return Signal.NONE

        volume_ratio = current_volume / volume_sma
        is_volume_spike = volume_ratio >= self.params['volume_spike_threshold']

        if not is_volume_spike:
            return Signal.NONE

        # Check for price spike
        if len(history) >= 2:
            prev_close = history[-1]['close']
            price_change = (current_price - prev_close) / prev_close if prev_close > 0 else 0
        else:
            return Signal.NONE

        # Momentum confirmation - check last few candles
        conf_periods = min(self.params['momentum_confirmation_periods'], len(history))
        if conf_periods < 2:
            return Signal.NONE

        recent_closes = [c['close'] for c in history[-conf_periods:]]
        momentum_up = all(recent_closes[i] <= recent_closes[i+1] for i in range(len(recent_closes)-1))
        momentum_down = all(recent_closes[i] >= recent_closes[i+1] for i in range(len(recent_closes)-1))

        # Bullish news momentum
        if price_change > self.params['price_spike_threshold'] and momentum_up:
            return Signal.BUY

        # Bearish news momentum
        if price_change < -self.params['price_spike_threshold'] and momentum_down:
            return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price

            # Check momentum continuation
            if len(history) >= 3:
                recent_closes = [c['close'] for c in history[-3:]]
                if recent_closes[-1] < recent_closes[-2] < recent_closes[-3]:
                    # Momentum fading
                    if pnl_pct > 0:
                        return True, "Momentum Fade"
        else:
            pnl_pct = (entry_price - current_price) / entry_price

            # Check momentum continuation
            if len(history) >= 3:
                recent_closes = [c['close'] for c in history[-3:]]
                if recent_closes[-1] > recent_closes[-2] > recent_closes[-3]:
                    # Momentum fading
                    if pnl_pct > 0:
                        return True, "Momentum Fade"

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Trailing stop
        if len(history) >= 5:
            if position.direction == 'long':
                recent_high = max(c['high'] for c in history[-5:])
                drawdown = (recent_high - current_price) / recent_high
            else:
                recent_low = min(c['low'] for c in history[-5:])
                drawdown = (current_price - recent_low) / recent_low

            if drawdown > self.params['trailing_stop_pct'] and pnl_pct > 0:
                return True, "Trailing Stop"

        # Hard stop loss
        if pnl_pct <= -self.params['trailing_stop_pct'] * 1.5:
            return True, "Stop Loss"

        return False, ""
