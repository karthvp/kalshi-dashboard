"""
Performance Metrics Calculator
Aggregates and analyzes backtest results
"""
from typing import Dict, List
from dataclasses import dataclass, field
from .backtest_engine import BacktestResult


@dataclass
class StrategyMetrics:
    """Aggregated metrics for a strategy across multiple markets."""
    strategy_id: str
    strategy_name: str
    strategy_type: str
    description: str
    preferred_categories: List[str]
    optimal_timeframes: List[str]

    # Performance metrics
    total_trades: int = 0
    win_rate: float = 0
    total_return_pct: float = 0
    avg_return_pct: float = 0
    max_drawdown_pct: float = 0
    sharpe_ratio: float = 0
    profit_factor: float = 0

    # Strengths and weaknesses
    strengths: str = ""
    weaknesses: str = ""

    # Market performance
    best_markets: List[str] = field(default_factory=list)
    worst_markets: List[str] = field(default_factory=list)

    # Exit analysis
    exit_reasons: Dict[str, int] = field(default_factory=dict)

    # Equity sparkline data (last N values normalized)
    sparkline_data: List[float] = field(default_factory=list)
    recent_trend: List[float] = field(default_factory=list)


def aggregate_strategy_results(results: List[BacktestResult], strategy_info: Dict) -> StrategyMetrics:
    """
    Aggregate multiple backtest results for a single strategy.

    Args:
        results: List of backtest results for same strategy, different markets
        strategy_info: Strategy metadata (name, description, etc.)

    Returns:
        Aggregated StrategyMetrics
    """
    if not results:
        return StrategyMetrics(
            strategy_id=strategy_info.get('id', 'unknown'),
            strategy_name=strategy_info.get('name', 'Unknown'),
            strategy_type=strategy_info.get('type', 'unknown'),
            description=strategy_info.get('description', ''),
            preferred_categories=strategy_info.get('preferredCategories', []),
            optimal_timeframes=strategy_info.get('optimalTimeframes', [])
        )

    # Aggregate basic metrics
    total_trades = sum(r.total_trades for r in results)
    total_winning = sum(r.winning_trades for r in results)

    win_rate = (total_winning / total_trades * 100) if total_trades > 0 else 0

    # Weight returns by number of trades
    if total_trades > 0:
        weighted_return = sum(r.total_return_pct * r.total_trades for r in results) / total_trades
    else:
        weighted_return = 0

    # Average return per market
    avg_return = sum(r.total_return_pct for r in results) / len(results) if results else 0

    # Max drawdown (worst case)
    max_drawdown = max(r.max_drawdown_pct for r in results) if results else 0

    # Average Sharpe ratio
    sharpe_ratios = [r.sharpe_ratio for r in results if r.sharpe_ratio != 0]
    avg_sharpe = sum(sharpe_ratios) / len(sharpe_ratios) if sharpe_ratios else 0

    # Average profit factor
    profit_factors = [r.profit_factor for r in results if r.profit_factor > 0]
    avg_profit_factor = sum(profit_factors) / len(profit_factors) if profit_factors else 0

    # Best and worst markets
    sorted_results = sorted(results, key=lambda r: r.total_return_pct, reverse=True)
    best_markets = [r.market_id for r in sorted_results[:3] if r.total_return_pct > 0]
    worst_markets = [r.market_id for r in sorted_results[-3:] if r.total_return_pct < 0]

    # Aggregate exit reasons
    exit_reasons = {}
    for r in results:
        for reason, count in r.exit_reasons.items():
            exit_reasons[reason] = exit_reasons.get(reason, 0) + count

    # Generate sparkline data from combined equity curves
    all_equity = []
    for r in results:
        if r.equity_curve:
            all_equity.extend([e['equity'] for e in r.equity_curve])

    if all_equity:
        # Normalize to percentage change from start
        start_equity = all_equity[0] if all_equity else 10000
        sparkline = [(e / start_equity - 1) * 100 for e in all_equity[-50:]]

        # Recent trend (last 10 points)
        recent = [(e / start_equity - 1) * 100 for e in all_equity[-10:]]
    else:
        sparkline = []
        recent = []

    # Determine strengths and weaknesses
    strengths, weaknesses = _analyze_strategy_characteristics(results, strategy_info)

    return StrategyMetrics(
        strategy_id=strategy_info.get('id', results[0].strategy_id),
        strategy_name=strategy_info.get('name', results[0].strategy_name),
        strategy_type=strategy_info.get('type', 'unknown'),
        description=strategy_info.get('description', ''),
        preferred_categories=strategy_info.get('preferredCategories', []),
        optimal_timeframes=strategy_info.get('optimalTimeframes', []),
        total_trades=total_trades,
        win_rate=round(win_rate, 1),
        total_return_pct=round(weighted_return, 2),
        avg_return_pct=round(avg_return, 2),
        max_drawdown_pct=round(max_drawdown, 2),
        sharpe_ratio=round(avg_sharpe, 2),
        profit_factor=round(avg_profit_factor, 2),
        strengths=strengths,
        weaknesses=weaknesses,
        best_markets=best_markets,
        worst_markets=worst_markets,
        exit_reasons=exit_reasons,
        sparkline_data=[round(s, 2) for s in sparkline],
        recent_trend=[round(r, 2) for r in recent]
    )


def _analyze_strategy_characteristics(results: List[BacktestResult], strategy_info: Dict) -> tuple:
    """Analyze results to determine strategy strengths and weaknesses."""
    strategy_type = strategy_info.get('type', '')

    strengths_map = {
        'momentum': "Captures strong directional moves; performs well in trending markets",
        'mean-reversion': "Profits from price corrections; works well in ranging markets",
        'trend': "Rides extended trends; good risk-reward on big moves",
        'scalping': "High trade frequency; quick profit taking minimizes exposure",
        'breakout': "Catches early trend starts; clear entry signals",
        'volume': "Uses volume confirmation; avoids false signals",
        'arbitrage': "Market-neutral approach; consistent in volatile conditions"
    }

    weaknesses_map = {
        'momentum': "Suffers in choppy/ranging markets; late entries on reversals",
        'mean-reversion': "Struggles in strong trends; can hold losing positions",
        'trend': "Whipsawed in sideways markets; delayed exits",
        'scalping': "High transaction costs; requires tight spreads",
        'breakout': "False breakouts common; needs volume confirmation",
        'volume': "Dependent on volume data quality; may miss low-volume moves",
        'arbitrage': "Requires correlated assets; spread can diverge further"
    }

    # Add performance-based analysis
    if results:
        avg_win_rate = sum(r.win_rate for r in results) / len(results)
        avg_drawdown = sum(r.max_drawdown_pct for r in results) / len(results)

        if avg_win_rate > 55:
            extra_strength = "; High win rate provides consistent returns"
        elif avg_win_rate < 45:
            extra_strength = ""
        else:
            extra_strength = ""

        if avg_drawdown > 15:
            extra_weakness = "; Higher drawdowns require strong risk tolerance"
        elif avg_drawdown < 5:
            extra_weakness = "; Limited profit potential from conservative stops"
        else:
            extra_weakness = ""
    else:
        extra_strength = ""
        extra_weakness = ""

    strengths = strengths_map.get(strategy_type, "Adaptive to market conditions")
    weaknesses = weaknesses_map.get(strategy_type, "May underperform in unexpected conditions")

    return strengths + extra_strength, weaknesses + extra_weakness


def calculate_comparison_metrics(all_results: Dict[str, List[BacktestResult]]) -> Dict:
    """
    Calculate comparison metrics across all strategies.

    Args:
        all_results: Dict mapping strategy_id to list of results

    Returns:
        Comparison data for dashboard
    """
    comparison = {
        'strategies': [],
        'rankings': {
            'by_return': [],
            'by_win_rate': [],
            'by_sharpe': [],
            'by_drawdown': []
        },
        'insights': []
    }

    strategy_summaries = []

    for strategy_id, results in all_results.items():
        if not results:
            continue

        total_trades = sum(r.total_trades for r in results)
        total_winning = sum(r.winning_trades for r in results)
        win_rate = (total_winning / total_trades * 100) if total_trades > 0 else 0
        avg_return = sum(r.total_return_pct for r in results) / len(results) if results else 0
        max_dd = max(r.max_drawdown_pct for r in results) if results else 0
        sharpes = [r.sharpe_ratio for r in results if r.sharpe_ratio != 0]
        avg_sharpe = sum(sharpes) / len(sharpes) if sharpes else 0

        summary = {
            'id': strategy_id,
            'name': results[0].strategy_name if results else strategy_id,
            'total_trades': total_trades,
            'win_rate': round(win_rate, 1),
            'total_return_pct': round(avg_return, 2),
            'max_drawdown_pct': round(max_dd, 2),
            'sharpe_ratio': round(avg_sharpe, 2)
        }
        strategy_summaries.append(summary)

    comparison['strategies'] = strategy_summaries

    # Rankings
    comparison['rankings']['by_return'] = sorted(
        [s['id'] for s in strategy_summaries],
        key=lambda x: next((s['total_return_pct'] for s in strategy_summaries if s['id'] == x), 0),
        reverse=True
    )
    comparison['rankings']['by_win_rate'] = sorted(
        [s['id'] for s in strategy_summaries],
        key=lambda x: next((s['win_rate'] for s in strategy_summaries if s['id'] == x), 0),
        reverse=True
    )
    comparison['rankings']['by_sharpe'] = sorted(
        [s['id'] for s in strategy_summaries],
        key=lambda x: next((s['sharpe_ratio'] for s in strategy_summaries if s['id'] == x), 0),
        reverse=True
    )
    comparison['rankings']['by_drawdown'] = sorted(
        [s['id'] for s in strategy_summaries],
        key=lambda x: next((s['max_drawdown_pct'] for s in strategy_summaries if s['id'] == x), 0)
    )

    # Generate insights
    if strategy_summaries:
        best_return = max(strategy_summaries, key=lambda x: x['total_return_pct'])
        best_winrate = max(strategy_summaries, key=lambda x: x['win_rate'])
        best_sharpe = max(strategy_summaries, key=lambda x: x['sharpe_ratio'])
        lowest_dd = min(strategy_summaries, key=lambda x: x['max_drawdown_pct'])

        comparison['insights'] = [
            f"Highest Return: {best_return['name']} ({best_return['total_return_pct']}%)",
            f"Best Win Rate: {best_winrate['name']} ({best_winrate['win_rate']}%)",
            f"Best Risk-Adjusted: {best_sharpe['name']} (Sharpe: {best_sharpe['sharpe_ratio']})",
            f"Lowest Drawdown: {lowest_dd['name']} ({lowest_dd['max_drawdown_pct']}%)"
        ]

    return comparison
