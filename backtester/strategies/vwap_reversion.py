"""
VWAP Reversion Strategy
Trades price deviations from Volume Weighted Average Price
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class VWAPReversionStrategy(BaseStrategy):
    name = "VWAP Reversion"
    strategy_id = "vwap-reversion"
    strategy_type = "mean-reversion"
    description = "Trades mean reversion to VWAP. Enters when price deviates significantly from VWAP with volume confirmation, expecting return to fair value."

    preferred_categories = ["Indices", "Stocks", "Commodities"]
    optimal_timeframes = ["15m", "1h"]

    default_params = {
        'vwap_deviation_pct': 0.03,  # 3% deviation from VWAP
        'volume_threshold': 1.2,  # 1.2x average volume
        'stop_loss_pct': 0.025,
        'take_profit_pct': 0.02,  # Target return to VWAP
    }

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < 20:
            return Signal.NONE

        # Calculate VWAP
        highs = [c['high'] for c in history]
        lows = [c['low'] for c in history]
        closes = [c['close'] for c in history]
        volumes = [c.get('volume', 0) for c in history]

        vwap = self._vwap(highs, lows, closes, volumes)

        if not vwap or vwap == 0:
            return Signal.NONE

        current_price = candle['close']
        current_volume = candle.get('volume', 0)

        indicators = self.calculate_indicators(history)
        volume_sma = indicators.get('volume_sma', 0)
        rsi = indicators.get('rsi', 50)

        # Calculate deviation from VWAP
        deviation = (current_price - vwap) / vwap

        # Volume confirmation
        volume_confirmed = volume_sma > 0 and current_volume > volume_sma * self.params['volume_threshold']

        # Price significantly below VWAP - buy for mean reversion
        if deviation < -self.params['vwap_deviation_pct'] and rsi < 40:
            if volume_confirmed:
                return Signal.BUY

        # Price significantly above VWAP - sell for mean reversion
        if deviation > self.params['vwap_deviation_pct'] and rsi > 60:
            if volume_confirmed:
                return Signal.SELL

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        # Recalculate VWAP
        highs = [c['high'] for c in history]
        lows = [c['low'] for c in history]
        closes = [c['close'] for c in history]
        volumes = [c.get('volume', 0) for c in history]

        vwap = self._vwap(highs, lows, closes, volumes)

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price

            # Target: price returns to VWAP
            if vwap and current_price >= vwap:
                return True, "VWAP Target"
        else:
            pnl_pct = (entry_price - current_price) / entry_price

            # Target: price returns to VWAP
            if vwap and current_price <= vwap:
                return True, "VWAP Target"

        # Take profit
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        # Stop loss
        if pnl_pct <= -self.params['stop_loss_pct']:
            return True, "Stop Loss"

        return False, ""
