# Kalshi Dashboard Backtester
from .kalshi_api import KalshiClient
from .strategies import ALL_STRATEGIES, STRATEGY_MAP, BaseStrategy, Signal, Trade
from .backtest_engine import BacktestEngine, BacktestConfig, BacktestResult, run_all_strategies
from .metrics import StrategyMetrics, aggregate_strategy_results, calculate_comparison_metrics

__all__ = [
    'KalshiClient',
    'ALL_STRATEGIES',
    'STRATEGY_MAP',
    'BaseStrategy',
    'Signal',
    'Trade',
    'BacktestEngine',
    'BacktestConfig',
    'BacktestResult',
    'run_all_strategies',
    'StrategyMetrics',
    'aggregate_strategy_results',
    'calculate_comparison_metrics',
]
