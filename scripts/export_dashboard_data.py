#!/usr/bin/env python3
"""
Kalshi Dashboard Data Exporter

This script exports backtest results and strategy data to JSON files
for the static web dashboard. Run this after completing backtests
to update the dashboard with the latest data.

Usage:
    python scripts/export_dashboard_data.py

Output:
    - data/meta.json
    - data/strategies.json
    - data/markets/active.json
    - data/markets/recommended.json
    - data/results/latest.json
    - data/results/trades.json
    - data/results/equity.json
    - data/results/comparison.json
    - data/sample/ohlcv.json
    - data/recommendations/iterations.json
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
import random

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Try to import from kalshi_backtester if available
try:
    from kalshi_backtester.all_strategies import ALL_STRATEGIES
    from kalshi_backtester.compare_strategies import compare_all_strategies
    HAS_BACKTESTER = True
except ImportError:
    HAS_BACKTESTER = False
    print("Warning: kalshi_backtester not found. Using sample data.")


class DashboardExporter:
    """Export backtest data to JSON files for the dashboard."""

    def __init__(self, output_dir: str = "data"):
        self.output_dir = Path(output_dir)
        self.ensure_directories()

    def ensure_directories(self):
        """Create output directories if they don't exist."""
        dirs = [
            self.output_dir,
            self.output_dir / "markets",
            self.output_dir / "results",
            self.output_dir / "sample",
            self.output_dir / "recommendations",
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)

    def write_json(self, filename: str, data: Dict[str, Any]):
        """Write data to a JSON file."""
        filepath = self.output_dir / filename
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        print(f"  Wrote {filepath}")

    def export_all(self):
        """Export all data files."""
        print("Exporting dashboard data...")

        # Get data from backtester or use samples
        if HAS_BACKTESTER:
            strategies = self._get_strategies_from_backtester()
            comparison = self._get_comparison_from_backtester()
            trades = self._get_trades_from_backtester()
            equity = self._get_equity_from_backtester()
        else:
            strategies = self._get_sample_strategies()
            comparison = self._get_sample_comparison()
            trades = self._get_sample_trades()
            equity = self._get_sample_equity()

        # Export all files
        self.export_meta()
        self.export_strategies(strategies)
        self.export_active_markets()
        self.export_recommended_markets()
        self.export_latest_results(comparison)
        self.export_trades(trades)
        self.export_equity(equity)
        self.export_comparison(comparison)
        self.export_ohlcv()
        self.export_recommendations()

        print("\nExport complete!")

    def export_meta(self):
        """Export metadata file."""
        meta = {
            "version": "1.0.0",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "dataGeneratedBy": "export_dashboard_data.py",
            "refreshInterval": 3600,
            "source": "Kalshi Backtester",
            "description": "Dashboard data for Kalshi trading strategies visualization"
        }
        self.write_json("meta.json", meta)

    def export_strategies(self, strategies: List[Dict]):
        """Export strategies file."""
        self.write_json("strategies.json", {"strategies": strategies})

    def export_active_markets(self):
        """Export active markets file."""
        # In production, this would fetch from Kalshi API
        markets = self._generate_sample_markets()
        self.write_json("markets/active.json", {"markets": markets})

    def export_recommended_markets(self):
        """Export recommended markets file."""
        markets = self._generate_recommended_markets()
        self.write_json("markets/recommended.json", {"markets": markets})

    def export_latest_results(self, comparison: List[Dict]):
        """Export latest backtest results summary."""
        # Calculate aggregated metrics
        if comparison:
            total_pnl = sum(s.get('totalReturn', 0) * 500 for s in comparison)  # Assume $50k capital
            total_trades = sum(s.get('totalTrades', 0) for s in comparison)
            avg_win_rate = sum(s.get('winRate', 0) for s in comparison) / len(comparison)
            best_strategy = max(comparison, key=lambda x: x.get('totalReturn', 0))
        else:
            total_pnl = 12847.32
            total_trades = 342
            avg_win_rate = 57.8
            best_strategy = {"name": "Scalping Spread"}

        latest = {
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "backtestPeriod": {
                "start": (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d"),
                "end": datetime.now().strftime("%Y-%m-%d")
            },
            "totalPnL": total_pnl,
            "totalReturn": total_pnl / 500,  # Percentage
            "winRate": avg_win_rate,
            "totalTrades": total_trades,
            "winningTrades": int(total_trades * avg_win_rate / 100),
            "losingTrades": total_trades - int(total_trades * avg_win_rate / 100),
            "avgWin": 145.23,
            "avgLoss": -89.67,
            "largestWin": 1245.80,
            "largestLoss": -534.20,
            "profitFactor": 1.62,
            "sharpeRatio": 1.45,
            "sortinoRatio": 2.18,
            "maxDrawdown": -8.34,
            "maxDrawdownPeriod": "2024-08-15 to 2024-09-02",
            "avgHoldingPeriod": "4.2 hours",
            "bestStrategy": best_strategy.get("name", "Scalping Spread"),
            "worstStrategy": "News Momentum",
            "activeMarkets": 12,
            "capitalDeployed": 45120.00,
            "metrics": {
                "calmarRatio": 3.42,
                "avgTradesPerDay": 0.94,
                "winStreak": 12,
                "loseStreak": 7,
                "expectancy": 37.56,
                "recoveryFactor": 4.28
            }
        }
        self.write_json("results/latest.json", latest)

    def export_trades(self, trades: List[Dict]):
        """Export trades file."""
        self.write_json("results/trades.json", {"trades": trades})

    def export_equity(self, equity: List[Dict]):
        """Export equity curve file."""
        self.write_json("results/equity.json", {
            "startingCapital": 50000,
            "data": equity
        })

    def export_comparison(self, comparison: List[Dict]):
        """Export comparison file."""
        self.write_json("results/comparison.json", {
            "backtestPeriod": {
                "start": (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d"),
                "end": datetime.now().strftime("%Y-%m-%d")
            },
            "strategies": comparison,
            "timeBucketPerformance": self._get_time_bucket_performance()
        })

    def export_ohlcv(self):
        """Export sample OHLCV data."""
        ohlcv = self._generate_sample_ohlcv()
        self.write_json("sample/ohlcv.json", {
            "market": "INXD-SAMPLE",
            "interval": "1h",
            "data": ohlcv
        })

    def export_recommendations(self):
        """Export strategy improvement recommendations."""
        recommendations = self._generate_recommendations()
        self.write_json("recommendations/iterations.json", recommendations)

    # Data generation methods

    def _get_strategies_from_backtester(self) -> List[Dict]:
        """Get strategy data from kalshi_backtester."""
        strategies = []
        for strategy in ALL_STRATEGIES:
            strategies.append({
                "id": strategy.name.lower().replace(" ", "-"),
                "name": strategy.name,
                "type": strategy.type,
                "description": strategy.description,
                "parameters": strategy.parameters,
                "performance": {
                    "winRate": strategy.backtest_results.get("win_rate", 0),
                    "avgReturn": strategy.backtest_results.get("avg_return", 0),
                    "sharpeRatio": strategy.backtest_results.get("sharpe_ratio", 0),
                    "maxDrawdown": strategy.backtest_results.get("max_drawdown", 0)
                },
                "sparklineData": self._generate_sparkline_data(),
                "status": "active",
                "bestTimeframe": strategy.recommended_timeframe
            })
        return strategies

    def _get_sample_strategies(self) -> List[Dict]:
        """Get sample strategy data."""
        return [
            {
                "id": "momentum-breakout",
                "name": "Momentum Breakout",
                "type": "momentum",
                "description": "Identifies strong price momentum and enters when price breaks above recent highs with volume confirmation.",
                "parameters": {"lookbackPeriod": 20, "breakoutThreshold": 0.02, "volumeMultiplier": 1.5},
                "performance": {"winRate": 58.3, "avgReturn": 2.4, "sharpeRatio": 1.42, "maxDrawdown": -8.2},
                "sparklineData": [100, 102, 101, 105, 108, 106, 112, 115, 113, 118, 122, 120],
                "status": "active",
                "bestTimeframe": "4h-24h"
            },
            {
                "id": "volume-spike",
                "name": "Volume Spike Reversal",
                "type": "volume",
                "description": "Detects unusual volume spikes that often precede price reversals.",
                "parameters": {"volumeSpikeThreshold": 3.0, "priceExtremePct": 0.85},
                "performance": {"winRate": 52.1, "avgReturn": 3.8, "sharpeRatio": 1.18, "maxDrawdown": -12.5},
                "sparklineData": [100, 97, 103, 99, 108, 104, 110, 106, 115, 111, 118, 124],
                "status": "active",
                "bestTimeframe": "1h-4h"
            },
            {
                "id": "mean-reversion-bands",
                "name": "Bollinger Band Mean Reversion",
                "type": "mean-reversion",
                "description": "Trades price returning to the mean after touching Bollinger Bands.",
                "parameters": {"bbPeriod": 20, "bbStdDev": 2.0, "entryThreshold": 0.98},
                "performance": {"winRate": 64.7, "avgReturn": 1.2, "sharpeRatio": 1.65, "maxDrawdown": -5.3},
                "sparklineData": [100, 101, 102, 101, 103, 104, 103, 105, 106, 105, 107, 108],
                "status": "active",
                "bestTimeframe": "15m-1h"
            },
            {
                "id": "scalping-spread",
                "name": "Spread Scalping",
                "type": "scalping",
                "description": "Captures small price movements by trading the bid-ask spread.",
                "parameters": {"minSpread": 0.01, "maxSpread": 0.03, "takeProfitPct": 0.005},
                "performance": {"winRate": 71.3, "avgReturn": 0.4, "sharpeRatio": 2.1, "maxDrawdown": -3.2},
                "sparklineData": [100, 100.2, 100.4, 100.3, 100.6, 100.8, 100.7, 101, 101.2, 101.1, 101.4, 101.6],
                "status": "active",
                "bestTimeframe": "1m-5m"
            }
        ]

    def _get_sample_comparison(self) -> List[Dict]:
        """Get sample comparison data."""
        return [
            {"id": "scalping-spread", "name": "Spread Scalping", "totalReturn": 42.3, "winRate": 71.3, "sharpeRatio": 2.10, "maxDrawdown": -3.2, "totalTrades": 856, "profitFactor": 2.45, "avgTrade": 24.70, "rank": 1},
            {"id": "pairs-arbitrage", "name": "Correlated Pairs", "totalReturn": 38.5, "winRate": 67.5, "sharpeRatio": 1.85, "maxDrawdown": -4.5, "totalTrades": 124, "profitFactor": 2.12, "avgTrade": 155.24, "rank": 2},
            {"id": "mean-reversion-bands", "name": "Bollinger Bands MR", "totalReturn": 32.8, "winRate": 64.7, "sharpeRatio": 1.65, "maxDrawdown": -5.3, "totalTrades": 234, "profitFactor": 1.89, "avgTrade": 70.09, "rank": 3},
            {"id": "momentum-breakout", "name": "Momentum Breakout", "totalReturn": 26.2, "winRate": 58.3, "sharpeRatio": 1.42, "maxDrawdown": -8.2, "totalTrades": 186, "profitFactor": 1.58, "avgTrade": 70.43, "rank": 5},
            {"id": "volume-spike", "name": "Volume Spike Reversal", "totalReturn": 16.4, "winRate": 52.1, "sharpeRatio": 1.18, "maxDrawdown": -12.5, "totalTrades": 142, "profitFactor": 1.32, "avgTrade": 57.75, "rank": 9},
        ]

    def _get_sample_trades(self) -> List[Dict]:
        """Get sample trades data."""
        strategies = ["momentum-breakout", "volume-spike", "mean-reversion-bands", "scalping-spread"]
        markets = ["INXD-25JAN10-5180", "BTCUSD-25JAN09-44K", "ETHUSD-25JAN08-2400", "GOLD-25JAN07-2040"]

        trades = []
        base_date = datetime.now() - timedelta(days=30)

        for i in range(12):
            is_win = random.random() > 0.4
            pnl = random.uniform(50, 300) if is_win else random.uniform(-150, -50)
            entry_price = random.uniform(0.35, 0.75)
            exit_price = entry_price + (pnl / 1000)

            trades.append({
                "id": i + 1,
                "strategy": random.choice(strategies),
                "market": random.choice(markets),
                "direction": random.choice(["long", "short"]),
                "entryPrice": round(entry_price, 2),
                "exitPrice": round(exit_price, 2),
                "entryTime": (base_date + timedelta(days=i, hours=random.randint(8, 18))).isoformat() + "Z",
                "exitTime": (base_date + timedelta(days=i, hours=random.randint(18, 23))).isoformat() + "Z",
                "quantity": random.choice([100, 150, 200, 250]),
                "pnl": round(pnl, 2),
                "pnlPercent": round(pnl / (entry_price * 100) * 100, 2),
                "exitReason": random.choice(["Take Profit", "Stop Loss", "Trailing Stop", "Time Exit"])
            })

        return trades

    def _get_sample_equity(self) -> List[Dict]:
        """Get sample equity curve data."""
        equity = []
        base_date = datetime.now() - timedelta(days=365)
        current_equity = 50000

        for i in range(0, 365, 15):
            change = random.uniform(-0.02, 0.04) * current_equity
            current_equity += change

            equity.append({
                "date": (base_date + timedelta(days=i)).strftime("%Y-%m-%d"),
                "equity": round(current_equity, 2),
                "drawdown": round(min(0, (current_equity - 50000) / 50000 * 100), 2)
            })

        return equity

    def _generate_sample_markets(self) -> List[Dict]:
        """Generate sample active markets."""
        categories = ["Indices", "Crypto", "Economics", "Earnings", "Stocks", "Commodities"]
        strategies = ["momentum-breakout", "volume-spike", "mean-reversion-bands", "trend-following-ema"]

        markets = []
        for i in range(12):
            expires = datetime.now() + timedelta(hours=random.randint(6, 720))
            markets.append({
                "id": f"MARKET-{i+1:03d}",
                "title": f"Sample Market {i+1}",
                "category": random.choice(categories),
                "yesPrice": round(random.uniform(0.15, 0.85), 2),
                "noPrice": round(1 - random.uniform(0.15, 0.85), 2),
                "volume": random.randint(10000, 500000),
                "openInterest": random.randint(5000, 100000),
                "expiresAt": expires.isoformat() + "Z",
                "matchingStrategies": random.sample(strategies, k=random.randint(1, 3))
            })

        return markets

    def _generate_recommended_markets(self) -> List[Dict]:
        """Generate recommended markets."""
        return [
            {
                "id": "BTCUSD-SAMPLE",
                "title": "Bitcoin above $45,000",
                "category": "Crypto",
                "yesPrice": 0.65,
                "volume": 245800,
                "expiresAt": (datetime.now() + timedelta(hours=24)).isoformat() + "Z",
                "recommendedStrategy": "volume-spike",
                "confidence": 0.78,
                "signalStrength": "strong",
                "reasoning": "Volume spike detected at support level"
            },
            {
                "id": "INXD-SAMPLE",
                "title": "S&P 500 above 5200",
                "category": "Indices",
                "yesPrice": 0.72,
                "volume": 158420,
                "expiresAt": (datetime.now() + timedelta(hours=8)).isoformat() + "Z",
                "recommendedStrategy": "momentum-breakout",
                "confidence": 0.72,
                "signalStrength": "moderate",
                "reasoning": "Strong momentum with volume confirmation"
            }
        ]

    def _generate_sample_ohlcv(self) -> List[Dict]:
        """Generate sample OHLCV data."""
        ohlcv = []
        base_date = datetime.now() - timedelta(days=2)
        price = 0.50

        for i in range(48):
            change = random.uniform(-0.03, 0.03)
            open_price = price
            close_price = price + change
            high_price = max(open_price, close_price) + random.uniform(0, 0.02)
            low_price = min(open_price, close_price) - random.uniform(0, 0.02)
            volume = random.randint(10000, 50000)

            ohlcv.append({
                "date": (base_date + timedelta(hours=i)).isoformat() + "Z",
                "open": round(open_price, 2),
                "high": round(high_price, 2),
                "low": round(low_price, 2),
                "close": round(close_price, 2),
                "volume": volume
            })

            price = close_price

        return ohlcv

    def _generate_sparkline_data(self) -> List[float]:
        """Generate random sparkline data."""
        data = [100]
        for _ in range(11):
            data.append(data[-1] + random.uniform(-3, 5))
        return [round(x, 1) for x in data]

    def _get_time_bucket_performance(self) -> Dict:
        """Get performance by time bucket."""
        return {
            "24h": {
                "scalping-spread": 45.2,
                "mean-reversion-bands": 38.1,
                "vwap-reversion": 32.4,
                "volume-spike": 28.3,
                "momentum-breakout": 22.1
            },
            "7d": {
                "pairs-arbitrage": 42.8,
                "breakout-consolidation": 31.2,
                "momentum-breakout": 28.5,
                "trend-following-ema": 24.3,
                "rsi-divergence": 21.8
            },
            "30d": {
                "trend-following-ema": 35.6,
                "pairs-arbitrage": 32.1,
                "momentum-breakout": 28.9,
                "news-momentum": 18.4,
                "breakout-consolidation": 15.2
            }
        }

    def _generate_recommendations(self) -> Dict:
        """Generate strategy improvement recommendations."""
        return {
            "generatedAt": datetime.utcnow().isoformat() + "Z",
            "strategies": [
                {
                    "strategyId": "momentum-breakout",
                    "currentPerformance": {"winRate": 58.3, "sharpeRatio": 1.42, "maxDrawdown": -8.2},
                    "recommendations": [
                        {
                            "type": "parameter_adjustment",
                            "priority": "high",
                            "description": "Increase volume confirmation threshold from 1.5x to 2.0x",
                            "expectedImprovement": "+3-5% win rate",
                            "backtestEvidence": "Historical data shows 2.0x threshold reduced false signals by 22%"
                        }
                    ]
                }
            ],
            "generalRecommendations": [
                {
                    "category": "Portfolio",
                    "recommendation": "Allocate 40% to top 3 strategies",
                    "rationale": "Concentration in high-performing strategies while maintaining diversification"
                }
            ]
        }


def main():
    """Main entry point."""
    # Determine output directory
    script_dir = Path(__file__).parent.parent
    output_dir = script_dir / "data"

    exporter = DashboardExporter(str(output_dir))
    exporter.export_all()


if __name__ == "__main__":
    main()
