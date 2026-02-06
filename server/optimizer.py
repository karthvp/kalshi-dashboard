"""
Strategy Optimizer - Grid search over parameter ranges using BacktestEngine.
Stores best params in DB. Can run as background task.
"""
import logging
import threading
import itertools
from datetime import datetime
from typing import Dict, List, Optional

from .database import get_cursor, is_configured
from psycopg2.extras import Json

logger = logging.getLogger(__name__)


# Parameter grid ranges per strategy
DEFAULT_PARAM_GRIDS = {
    'vwap-reversion': {
        'vwap_deviation_pct': [0.02, 0.025, 0.03, 0.035, 0.04],
        'stop_loss_pct': [0.015, 0.02, 0.025, 0.03],
    },
    'rsi-divergence': {
        'rsi_period': [10, 14, 18],
        'oversold_threshold': [25, 30, 35],
        'overbought_threshold': [65, 70, 75],
    },
    'momentum-breakout': {
        'lookback_period': [8, 10, 12, 15],
        'breakout_threshold': [0.01, 0.015, 0.02],
    },
    'mean-reversion-bands': {
        'bb_period': [15, 20, 25],
        'bb_std': [1.5, 2.0, 2.5],
        'stop_loss_pct': [0.02, 0.025, 0.03],
    },
    'trend-following-ema': {
        'fast_period': [8, 10, 12],
        'slow_period': [20, 26, 30],
    },
}


class StrategyOptimizer:
    """Grid search optimizer for strategy parameters."""

    def __init__(self):
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.last_run: Optional[datetime] = None

    def optimize(self, strategy_id: str, ohlcv: List[dict], param_grid: Optional[Dict] = None) -> dict:
        """
        Run grid search optimization for a strategy.

        Args:
            strategy_id: Strategy to optimize
            ohlcv: Market data (OHLCV candles)
            param_grid: Optional custom parameter grid

        Returns:
            {best_params, best_sharpe, best_win_rate, best_return, results}
        """
        if param_grid is None:
            param_grid = DEFAULT_PARAM_GRIDS.get(strategy_id, {})

        if not param_grid:
            return {'error': f'No parameter grid defined for {strategy_id}'}

        if not ohlcv or len(ohlcv) < 30:
            return {'error': 'Insufficient data for optimization (need 30+ candles)'}

        try:
            from backtester.strategies import STRATEGY_MAP
            from backtester.backtest_engine import BacktestEngine, BacktestConfig
        except ImportError:
            return {'error': 'Backtester module not available'}

        strategy_cls = STRATEGY_MAP.get(strategy_id)
        if not strategy_cls:
            return {'error': f'Strategy {strategy_id} not found'}

        # Generate all parameter combinations
        param_names = list(param_grid.keys())
        param_values = list(param_grid.values())
        combinations = list(itertools.product(*param_values))

        best_sharpe = float('-inf')
        best_params = {}
        best_result = None
        all_results = []

        config = BacktestConfig(initial_capital=10000, position_size_pct=0.1)
        engine = BacktestEngine(config)

        for combo in combinations:
            params = dict(zip(param_names, combo))
            try:
                strategy = strategy_cls(params=params)
                result = engine.run(strategy, ohlcv, strategy_id)

                entry = {
                    'params': params,
                    'sharpe_ratio': round(result.sharpe_ratio, 4),
                    'win_rate': round(result.win_rate, 4),
                    'total_return': round(result.total_return_pct, 4),
                    'total_trades': result.total_trades,
                    'max_drawdown': round(result.max_drawdown_pct, 4),
                }
                all_results.append(entry)

                if result.sharpe_ratio > best_sharpe and result.total_trades >= 3:
                    best_sharpe = result.sharpe_ratio
                    best_params = params
                    best_result = entry
            except Exception as e:
                logger.debug(f"[Optimizer] Combo {params} failed: {e}")
                continue

        if best_result:
            self._store_result(strategy_id, best_params, best_result)

        return {
            'strategy_id': strategy_id,
            'best_params': best_params,
            'best_sharpe': round(best_sharpe, 4) if best_sharpe > float('-inf') else 0,
            'best_win_rate': best_result['win_rate'] if best_result else 0,
            'best_return': best_result['total_return'] if best_result else 0,
            'combinations_tested': len(combinations),
            'results': sorted(all_results, key=lambda x: x['sharpe_ratio'], reverse=True)[:10]
        }

    def _store_result(self, strategy_id: str, params: dict, result: dict):
        """Store optimization result in database."""
        if not is_configured():
            return
        try:
            with get_cursor() as cur:
                if cur is None:
                    return
                cur.execute("""
                    INSERT INTO optimized_params (strategy_id, params, sharpe_ratio, win_rate, total_return, market_data_range)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    strategy_id, Json(params),
                    result['sharpe_ratio'], result['win_rate'], result['total_return'],
                    f"Last {result.get('total_trades', 0)} trades"
                ))
        except Exception as e:
            logger.error(f"[Optimizer] Error storing result: {e}")

    def get_optimized_params(self, strategy_id: str) -> Optional[dict]:
        """Get the latest optimized parameters for a strategy."""
        if not is_configured():
            return None
        with get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return None
            cur.execute("""
                SELECT params, sharpe_ratio, win_rate, total_return, optimized_at
                FROM optimized_params
                WHERE strategy_id = %s
                ORDER BY optimized_at DESC LIMIT 1
            """, (strategy_id,))
            row = cur.fetchone()
            if row:
                return {
                    'params': row['params'],
                    'sharpe_ratio': float(row['sharpe_ratio']) if row['sharpe_ratio'] else 0,
                    'win_rate': float(row['win_rate']) if row['win_rate'] else 0,
                    'total_return': float(row['total_return']) if row['total_return'] else 0,
                    'optimized_at': row['optimized_at'].isoformat() if row['optimized_at'] else None
                }
            return None
