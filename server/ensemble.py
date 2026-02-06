"""
Ensemble Scorer - Aggregates signals across strategies per market into a single consensus signal.
Weights each strategy's vote by its DB-tracked win rate.
"""
import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class EnsembleScorer:
    """Aggregates multiple strategy signals into a consensus recommendation."""

    def __init__(self, get_win_rates_func=None):
        self._get_win_rates = get_win_rates_func

    def _get_strategy_win_rates(self) -> Dict[str, float]:
        """Get strategy win rates from signal_scorer cache."""
        if self._get_win_rates:
            return self._get_win_rates()
        try:
            from .signal_scorer import _get_strategy_win_rates
            return _get_strategy_win_rates()
        except Exception:
            return {}

    def score_market(self, ticker: str, strategy_results: Dict[str, dict]) -> dict:
        """
        Aggregate signals across strategies for a single market.

        Args:
            ticker: Market ticker
            strategy_results: {strategy_id: signal_result} where signal_result has
                              'signals' list and 'current_signal'

        Returns:
            {direction, consensus_score, agreeing_strategies, dissenting_strategies,
             individual_signals}
        """
        win_rates = self._get_strategy_win_rates()

        buy_weight = 0.0
        sell_weight = 0.0
        hold_weight = 0.0
        agreeing = []
        dissenting = []
        individual = []

        for strategy_id, result in strategy_results.items():
            signals = result.get('signals', [])
            if not signals:
                continue

            latest = signals[-1]
            signal_type = latest.get('type', 'HOLD')
            weight = win_rates.get(strategy_id, 0.5)

            individual.append({
                'strategy_id': strategy_id,
                'signal': signal_type,
                'weight': round(weight, 3),
                'price': latest.get('price'),
                'reason': latest.get('reason', '')
            })

            if signal_type == 'BUY':
                buy_weight += weight
            elif signal_type == 'SELL':
                sell_weight += weight
            else:
                hold_weight += weight

        total_weight = buy_weight + sell_weight + hold_weight
        if total_weight == 0:
            return {
                'ticker': ticker,
                'direction': 'HOLD',
                'consensus_score': 0.0,
                'agreeing_strategies': [],
                'dissenting_strategies': [],
                'individual_signals': individual
            }

        # Determine consensus direction
        if buy_weight > sell_weight and buy_weight > hold_weight:
            direction = 'BUY'
            consensus_score = buy_weight / total_weight
            agreeing = [s for s in individual if s['signal'] == 'BUY']
            dissenting = [s for s in individual if s['signal'] != 'BUY']
        elif sell_weight > buy_weight and sell_weight > hold_weight:
            direction = 'SELL'
            consensus_score = sell_weight / total_weight
            agreeing = [s for s in individual if s['signal'] == 'SELL']
            dissenting = [s for s in individual if s['signal'] != 'SELL']
        else:
            direction = 'HOLD'
            consensus_score = hold_weight / total_weight
            agreeing = [s for s in individual if s['signal'] == 'HOLD']
            dissenting = [s for s in individual if s['signal'] != 'HOLD']

        return {
            'ticker': ticker,
            'direction': direction,
            'consensus_score': round(consensus_score, 3),
            'buy_weight': round(buy_weight, 3),
            'sell_weight': round(sell_weight, 3),
            'hold_weight': round(hold_weight, 3),
            'agreeing_strategies': [s['strategy_id'] for s in agreeing],
            'dissenting_strategies': [s['strategy_id'] for s in dissenting],
            'individual_signals': individual
        }
