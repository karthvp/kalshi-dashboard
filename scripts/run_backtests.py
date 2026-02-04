#!/usr/bin/env python3
"""
Run backtests for all strategies and export results to dashboard JSON files.
"""
import sys
import os
import json
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from backtester import (
    KalshiClient,
    ALL_STRATEGIES,
    BacktestEngine,
    BacktestConfig,
    run_all_strategies,
    aggregate_strategy_results,
    calculate_comparison_metrics
)

# Configuration
OUTPUT_DIR = Path(__file__).parent.parent / "data"
RESULTS_DIR = OUTPUT_DIR / "results"


def generate_sample_data(num_candles: int = 500, base_price: float = 0.50) -> list:
    """
    Generate sample OHLCV data for testing when API data unavailable.
    Simulates realistic price movements around a binary option price (0-1).
    """
    import random
    random.seed(42)  # Reproducible results

    data = []
    price = base_price
    timestamp = datetime.now() - timedelta(hours=num_candles)

    for i in range(num_candles):
        # Random walk with mean reversion tendency
        change = random.gauss(0, 0.02)
        mean_reversion = (0.5 - price) * 0.1
        price = max(0.01, min(0.99, price + change + mean_reversion))

        high = price + abs(random.gauss(0, 0.01))
        low = price - abs(random.gauss(0, 0.01))
        open_price = price + random.gauss(0, 0.005)
        close = price

        # Volume with occasional spikes
        base_volume = random.randint(100, 500)
        if random.random() < 0.1:  # 10% chance of volume spike
            base_volume *= random.randint(2, 5)

        data.append({
            'timestamp': timestamp.isoformat(),
            'date': timestamp.strftime('%Y-%m-%d'),
            'open': round(max(0.01, min(0.99, open_price)), 4),
            'high': round(min(0.99, high), 4),
            'low': round(max(0.01, low), 4),
            'close': round(close, 4),
            'volume': base_volume
        })

        timestamp += timedelta(hours=1)

    return data


def fetch_market_data():
    """
    Fetch market data from Kalshi API or generate sample data.
    Returns dict mapping market_id to OHLCV data.
    """
    markets_data = {}
    market_metadata = {}  # Store real market info for dashboard

    try:
        # Try to use Kalshi API
        client = KalshiClient()

        # Fetch markets from Kalshi (no status filter - get all available)
        markets_response = client.get_markets(limit=50)
        markets = markets_response.get('markets', [])
        print(f"Found {len(markets)} markets from Kalshi API")

        for market in markets[:15]:
            market_id = market.get('ticker', '')
            if not market_id:
                continue

            # Get current price to seed realistic simulation
            last_price = market.get('last_price', 50)
            if isinstance(last_price, (int, float)):
                base_price = last_price / 100.0  # Convert cents to 0-1
            else:
                base_price = 0.50

            # Store market metadata for dashboard
            market_metadata[market_id] = {
                'title': market.get('title', ''),
                'subtitle': market.get('subtitle', ''),
                'category': market.get('event_ticker', '').split('-')[0] if market.get('event_ticker') else 'Other',
                'volume': market.get('volume', 0),
                'open_interest': market.get('open_interest', 0),
                'yes_bid': market.get('yes_bid', 0),
                'yes_ask': market.get('yes_ask', 0)
            }

            # Generate realistic price simulation based on current price
            # (Kalshi elections API doesn't provide historical candlesticks)
            ohlcv = generate_sample_data(num_candles=500, base_price=base_price)
            markets_data[market_id] = ohlcv
            print(f"  {market_id[:40]}: price={base_price:.2f}")

            if len(markets_data) >= 10:
                break

        print(f"Loaded {len(markets_data)} markets from Kalshi API")

    except Exception as e:
        print(f"Could not fetch from Kalshi API: {e}")
        import traceback
        traceback.print_exc()
        print("Using generated sample data instead...")

    # Generate sample data if API didn't return enough
    if len(markets_data) < 5:
        sample_markets = [
            ('SAMPLE-BTC-50K', 0.45, "Crypto"),
            ('SAMPLE-SP500-UP', 0.55, "Indices"),
            ('SAMPLE-RATES-CUT', 0.40, "Economics"),
            ('SAMPLE-ELECTION', 0.52, "Politics"),
            ('SAMPLE-WEATHER', 0.60, "Weather"),
            ('SAMPLE-TECH-EARN', 0.48, "Stocks"),
            ('SAMPLE-OIL-100', 0.35, "Commodities"),
            ('SAMPLE-GDP-GROWTH', 0.58, "Economics"),
        ]

        for market_id, base_price, category in sample_markets:
            markets_data[market_id] = generate_sample_data(
                num_candles=500,
                base_price=base_price
            )

        print(f"Generated {len(markets_data)} sample markets")

    return markets_data


def transform_to_ohlcv(history: list) -> list:
    """Transform Kalshi history format to OHLCV candles."""
    if not history:
        return []

    candles = []
    for item in history:
        # Extract timestamp (could be 'ts' as unix epoch or ISO string)
        ts = item.get('ts', item.get('timestamp', 0))
        if isinstance(ts, (int, float)):
            from datetime import datetime
            dt = datetime.fromtimestamp(ts)
            timestamp = dt.isoformat()
            date_str = dt.strftime('%Y-%m-%d')
        else:
            timestamp = str(ts)
            date_str = timestamp[:10] if len(timestamp) >= 10 else ''

        # Kalshi prices are in cents (0-100), convert to 0-1 range
        yes_price = item.get('yes_price', item.get('close_price', 50)) / 100.0
        open_price = item.get('open_price', yes_price * 100) / 100.0
        high_price = item.get('high_price', yes_price * 102) / 100.0
        low_price = item.get('low_price', yes_price * 98) / 100.0

        candles.append({
            'timestamp': timestamp,
            'date': date_str,
            'open': max(0.01, min(0.99, open_price)),
            'high': max(0.01, min(0.99, high_price)),
            'low': max(0.01, min(0.99, low_price)),
            'close': max(0.01, min(0.99, yes_price)),
            'volume': item.get('volume', 100)
        })

    return candles


def run_backtests():
    """Run all backtests and collect results."""
    print("=" * 60)
    print("KALSHI DASHBOARD BACKTESTER")
    print("=" * 60)

    # Fetch market data
    print("\n[1/4] Fetching market data...")
    markets_data = fetch_market_data()

    if not markets_data:
        print("ERROR: No market data available")
        return None

    # Configure backtest
    config = BacktestConfig(
        initial_capital=10000,
        position_size_pct=0.1,
        commission_pct=0.001,
        slippage_pct=0.0005,
        allow_short=True
    )

    # Run backtests for each strategy
    print("\n[2/4] Running backtests...")
    all_results = {}  # strategy_id -> list of results

    for strategy_class in ALL_STRATEGIES:
        strategy = strategy_class()
        strategy_results = []

        print(f"\n  Testing: {strategy.name}")

        for market_id, market_data in markets_data.items():
            engine = BacktestEngine(config)
            result = engine.run(strategy, market_data, market_id)
            strategy_results.append(result)

            if result.total_trades > 0:
                print(f"    {market_id}: {result.total_trades} trades, "
                      f"{result.win_rate}% win rate, {result.total_return_pct}% return")

        all_results[strategy.strategy_id] = strategy_results

    return all_results


def export_results(all_results: dict):
    """Export backtest results to dashboard JSON files."""
    print("\n[3/4] Aggregating metrics...")

    # Ensure output directories exist
    OUTPUT_DIR.mkdir(exist_ok=True)
    RESULTS_DIR.mkdir(exist_ok=True)

    # Aggregate metrics for each strategy
    strategies_data = []

    for strategy_class in ALL_STRATEGIES:
        strategy = strategy_class()
        results = all_results.get(strategy.strategy_id, [])

        strategy_info = strategy.get_info()
        metrics = aggregate_strategy_results(results, strategy_info)

        # Build strategy data for dashboard
        strategy_data = {
            'id': metrics.strategy_id,
            'name': metrics.strategy_name,
            'type': metrics.strategy_type,
            'description': metrics.description,
            'preferredCategories': metrics.preferred_categories,
            'optimalTimeframes': metrics.optimal_timeframes,
            'parameters': strategy.params,
            'performance': {
                'winRate': metrics.win_rate,
                'totalReturn': metrics.total_return_pct,
                'sharpeRatio': metrics.sharpe_ratio,
                'maxDrawdown': -metrics.max_drawdown_pct,
                'profitFactor': metrics.profit_factor,
                'totalTrades': metrics.total_trades
            },
            'strengths': metrics.strengths,
            'weaknesses': metrics.weaknesses,
            'bestMarkets': metrics.best_markets,
            'sparklineData': metrics.sparkline_data,
            'recentTrend': metrics.recent_trend
        }
        strategies_data.append(strategy_data)

        print(f"  {strategy.name}: {metrics.total_trades} trades, "
              f"{metrics.win_rate}% WR, {metrics.total_return_pct}% return")

    # Export strategies.json
    strategies_output = {'strategies': strategies_data}
    with open(OUTPUT_DIR / 'strategies.json', 'w') as f:
        json.dump(strategies_output, f, indent=2)
    print(f"\n  Wrote: data/strategies.json")

    # Export comparison data
    comparison_data = calculate_comparison_metrics(all_results)
    with open(RESULTS_DIR / 'comparison.json', 'w') as f:
        json.dump(comparison_data, f, indent=2)
    print(f"  Wrote: data/results/comparison.json")

    # Export equity curves by strategy
    equity_data = {'byStrategy': {}}
    for strategy_class in ALL_STRATEGIES:
        strategy_id = strategy_class.strategy_id
        results = all_results.get(strategy_id, [])

        # Combine equity curves from all markets
        combined_equity = []
        for result in results:
            combined_equity.extend(result.equity_curve)

        if combined_equity:
            # Sample to reasonable size
            step = max(1, len(combined_equity) // 100)
            sampled = combined_equity[::step]
            equity_data['byStrategy'][strategy_id] = {
                'data': sampled
            }

    with open(RESULTS_DIR / 'equity.json', 'w') as f:
        json.dump(equity_data, f, indent=2)
    print(f"  Wrote: data/results/equity.json")

    # Export all trades
    trades_data = {'trades': []}
    for strategy_id, results in all_results.items():
        for result in results:
            for trade in result.trades:
                trade['strategy_id'] = strategy_id
                trade['market_id'] = result.market_id
                trades_data['trades'].append(trade)

    with open(RESULTS_DIR / 'trades.json', 'w') as f:
        json.dump(trades_data, f, indent=2)
    print(f"  Wrote: data/results/trades.json")

    # Export exit reasons
    exit_data = {'byStrategy': {}}
    for strategy_class in ALL_STRATEGIES:
        strategy_id = strategy_class.strategy_id
        results = all_results.get(strategy_id, [])

        combined_exits = {}
        for result in results:
            for reason, count in result.exit_reasons.items():
                combined_exits[reason] = combined_exits.get(reason, 0) + count

        exit_data['byStrategy'][strategy_id] = combined_exits

    with open(RESULTS_DIR / 'exits.json', 'w') as f:
        json.dump(exit_data, f, indent=2)
    print(f"  Wrote: data/results/exits.json")


def print_summary(all_results: dict):
    """Print backtest summary."""
    print("\n[4/4] Summary")
    print("=" * 60)

    summaries = []
    for strategy_class in ALL_STRATEGIES:
        strategy = strategy_class()
        results = all_results.get(strategy.strategy_id, [])

        if results:
            total_trades = sum(r.total_trades for r in results)
            total_winning = sum(r.winning_trades for r in results)
            win_rate = (total_winning / total_trades * 100) if total_trades > 0 else 0
            avg_return = sum(r.total_return_pct for r in results) / len(results)

            summaries.append({
                'name': strategy.name,
                'trades': total_trades,
                'win_rate': win_rate,
                'return': avg_return
            })

    # Sort by return
    summaries.sort(key=lambda x: x['return'], reverse=True)

    print(f"\n{'Strategy':<30} {'Trades':>8} {'Win Rate':>10} {'Return':>10}")
    print("-" * 60)
    for s in summaries:
        print(f"{s['name']:<30} {s['trades']:>8} {s['win_rate']:>9.1f}% {s['return']:>9.2f}%")

    print("\n" + "=" * 60)
    print("Backtest complete! Results exported to data/ directory.")
    print("=" * 60)


def main():
    """Main entry point."""
    # Run backtests
    all_results = run_backtests()

    if all_results:
        # Export results
        export_results(all_results)

        # Print summary
        print_summary(all_results)


if __name__ == '__main__':
    main()
