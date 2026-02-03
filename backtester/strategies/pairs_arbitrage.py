"""
Pairs Arbitrage Strategy
Trades spread between correlated markets
"""
from typing import Dict, List, Tuple
from .base_strategy import BaseStrategy, Signal, Trade


class PairsArbitrageStrategy(BaseStrategy):
    name = "Pairs Arbitrage"
    strategy_id = "pairs-arbitrage"
    strategy_type = "arbitrage"
    description = "Trades spread between correlated markets or related contracts. Enters when spread deviates from historical mean, expecting convergence."

    preferred_categories = ["Indices", "Economics", "Crypto"]
    optimal_timeframes = ["1h", "4h", "24h"]

    default_params = {
        'spread_lookback': 20,
        'spread_std_threshold': 2.0,  # Enter when spread > 2 std dev
        'mean_reversion_target': 0.5,  # Exit at 0.5 std dev
        'stop_loss_std': 3.0,  # Stop at 3 std dev
        'take_profit_pct': 0.04,
    }

    def _calculate_spread_stats(self, history: List[Dict]) -> Tuple[float, float, float]:
        """
        Calculate spread statistics from price history.
        For single-asset mode, we use price deviation from moving average as a proxy.
        """
        if len(history) < self.params['spread_lookback']:
            return 0, 0, 0

        closes = [c['close'] for c in history[-self.params['spread_lookback']:]]
        mean_price = sum(closes) / len(closes)

        if mean_price == 0:
            return 0, 0, 0

        # Calculate "spread" as deviation from mean (normalized)
        spreads = [(c - mean_price) / mean_price for c in closes]
        spread_mean = sum(spreads) / len(spreads)
        spread_std = (sum((s - spread_mean) ** 2 for s in spreads) / len(spreads)) ** 0.5

        current_spread = spreads[-1] if spreads else 0

        return current_spread, spread_mean, spread_std

    def generate_signal(self, candle: Dict, history: List[Dict]) -> Signal:
        if len(history) < self.params['spread_lookback']:
            return Signal.NONE

        current_spread, spread_mean, spread_std = self._calculate_spread_stats(history)

        if spread_std == 0:
            return Signal.NONE

        # Calculate z-score of current spread
        z_score = (current_spread - spread_mean) / spread_std

        indicators = self.calculate_indicators(history)
        rsi = indicators.get('rsi', 50)

        # Spread too high (price above mean) - expect reversion down
        if z_score > self.params['spread_std_threshold'] and rsi > 60:
            return Signal.SELL

        # Spread too low (price below mean) - expect reversion up
        if z_score < -self.params['spread_std_threshold'] and rsi < 40:
            return Signal.BUY

        return Signal.NONE

    def get_exit_signal(self, candle: Dict, position: Trade, history: List[Dict]) -> Tuple[bool, str]:
        current_price = candle['close']
        entry_price = position.entry_price

        current_spread, spread_mean, spread_std = self._calculate_spread_stats(history)

        if spread_std == 0:
            # Fallback to simple PnL exit
            if position.direction == 'long':
                pnl_pct = (current_price - entry_price) / entry_price
            else:
                pnl_pct = (entry_price - current_price) / entry_price

            if pnl_pct >= self.params['take_profit_pct']:
                return True, "Take Profit"
            if pnl_pct <= -self.params['take_profit_pct']:
                return True, "Stop Loss"
            return False, ""

        z_score = (current_spread - spread_mean) / spread_std

        if position.direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price

            # Exit when spread reverts toward mean
            if z_score >= -self.params['mean_reversion_target']:
                return True, "Spread Converged"

            # Stop loss if spread diverges further
            if z_score < -self.params['stop_loss_std']:
                return True, "Spread Diverged"

        else:  # short
            pnl_pct = (entry_price - current_price) / entry_price

            # Exit when spread reverts toward mean
            if z_score <= self.params['mean_reversion_target']:
                return True, "Spread Converged"

            # Stop loss if spread diverges further
            if z_score > self.params['stop_loss_std']:
                return True, "Spread Diverged"

        # Take profit on PnL
        if pnl_pct >= self.params['take_profit_pct']:
            return True, "Take Profit"

        return False, ""
