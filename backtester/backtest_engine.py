"""
Backtest Engine - Core backtesting logic
"""
from typing import Dict, List, Optional, Type
from dataclasses import dataclass, field
from datetime import datetime
from .strategies import BaseStrategy, Signal, Trade, ALL_STRATEGIES


@dataclass
class BacktestConfig:
    """Configuration for backtest run."""
    initial_capital: float = 10000.0
    position_size_pct: float = 0.1  # 10% of capital per trade
    commission_pct: float = 0.001  # 0.1% commission
    slippage_pct: float = 0.0005  # 0.05% slippage
    max_positions: int = 1
    allow_short: bool = True


@dataclass
class BacktestResult:
    """Results from a backtest run."""
    strategy_id: str
    strategy_name: str
    market_id: str
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_return: float
    total_return_pct: float
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_ratio: float
    profit_factor: float
    avg_trade_return: float
    avg_win: float
    avg_loss: float
    trades: List[Dict] = field(default_factory=list)
    equity_curve: List[Dict] = field(default_factory=list)
    exit_reasons: Dict[str, int] = field(default_factory=dict)


class BacktestEngine:
    """
    Core backtesting engine that runs strategies against historical data.
    """

    def __init__(self, config: BacktestConfig = None):
        self.config = config or BacktestConfig()
        self.reset()

    def reset(self):
        """Reset engine state for new backtest."""
        self.capital = self.config.initial_capital
        self.position: Optional[Trade] = None
        self.trades: List[Trade] = []
        self.equity_curve: List[Dict] = []
        self.peak_equity = self.config.initial_capital
        self.max_drawdown = 0

    def run(self, strategy: BaseStrategy, market_data: List[Dict], market_id: str = "unknown") -> BacktestResult:
        """
        Run backtest for a strategy on market data.

        Args:
            strategy: Strategy instance to test
            market_data: List of OHLCV candles
            market_id: Market identifier

        Returns:
            BacktestResult with performance metrics
        """
        self.reset()
        strategy.reset()

        if not market_data or len(market_data) < 2:
            return self._empty_result(strategy, market_id)

        history = []

        for i, candle in enumerate(market_data):
            # Update equity curve
            current_equity = self._calculate_equity(candle)
            self.equity_curve.append({
                'timestamp': candle.get('timestamp', candle.get('date', i)),
                'equity': current_equity,
                'price': candle['close']
            })

            # Track drawdown
            if current_equity > self.peak_equity:
                self.peak_equity = current_equity
            drawdown = (self.peak_equity - current_equity) / self.peak_equity
            if drawdown > self.max_drawdown:
                self.max_drawdown = drawdown

            # Check for exit signal if we have a position
            if self.position:
                should_exit, reason = strategy.get_exit_signal(candle, self.position, history)
                if should_exit:
                    self._close_position(candle, reason)

            # Check for entry signal if no position
            if not self.position:
                signal = strategy.generate_signal(candle, history)
                if signal == Signal.BUY:
                    self._open_position(candle, 'long')
                elif signal == Signal.SELL and self.config.allow_short:
                    self._open_position(candle, 'short')

            # Update history
            history.append(candle)

        # Close any open position at end
        if self.position and market_data:
            self._close_position(market_data[-1], "End of Data")

        return self._calculate_results(strategy, market_id)

    def _calculate_equity(self, candle: Dict) -> float:
        """Calculate current equity including open position."""
        equity = self.capital
        if self.position:
            current_price = candle['close']
            if self.position.direction == 'long':
                unrealized = (current_price - self.position.entry_price) * self.position.quantity
            else:
                unrealized = (self.position.entry_price - current_price) * self.position.quantity
            equity += unrealized
        return equity

    def _open_position(self, candle: Dict, direction: str):
        """Open a new position."""
        price = candle['close']

        # Apply slippage
        if direction == 'long':
            price *= (1 + self.config.slippage_pct)
        else:
            price *= (1 - self.config.slippage_pct)

        # Calculate position size
        position_value = self.capital * self.config.position_size_pct
        quantity = position_value / price

        # Apply commission
        commission = position_value * self.config.commission_pct
        self.capital -= commission

        self.position = Trade(
            entry_time=candle.get('timestamp', candle.get('date', '')),
            entry_price=price,
            direction=direction,
            quantity=quantity
        )

    def _close_position(self, candle: Dict, reason: str):
        """Close current position."""
        if not self.position:
            return

        exit_price = candle['close']

        # Apply slippage
        if self.position.direction == 'long':
            exit_price *= (1 - self.config.slippage_pct)
        else:
            exit_price *= (1 + self.config.slippage_pct)

        # Calculate PnL
        if self.position.direction == 'long':
            pnl = (exit_price - self.position.entry_price) * self.position.quantity
        else:
            pnl = (self.position.entry_price - exit_price) * self.position.quantity

        # Apply commission
        position_value = exit_price * self.position.quantity
        commission = position_value * self.config.commission_pct
        pnl -= commission

        # Update capital
        self.capital += pnl + (self.position.entry_price * self.position.quantity)

        # Record trade
        self.position.exit_time = candle.get('timestamp', candle.get('date', ''))
        self.position.exit_price = exit_price
        self.position.pnl = pnl
        self.position.exit_reason = reason

        self.trades.append(self.position)
        self.position = None

    def _calculate_results(self, strategy: BaseStrategy, market_id: str) -> BacktestResult:
        """Calculate backtest results and metrics."""
        if not self.trades:
            return self._empty_result(strategy, market_id)

        # Basic stats
        total_trades = len(self.trades)
        winning_trades = sum(1 for t in self.trades if t.pnl and t.pnl > 0)
        losing_trades = sum(1 for t in self.trades if t.pnl and t.pnl <= 0)

        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0

        # Returns
        total_pnl = sum(t.pnl or 0 for t in self.trades)
        total_return_pct = (total_pnl / self.config.initial_capital) * 100

        # Average returns
        returns = [t.pnl or 0 for t in self.trades]
        avg_return = sum(returns) / len(returns) if returns else 0

        wins = [t.pnl for t in self.trades if t.pnl and t.pnl > 0]
        losses = [abs(t.pnl) for t in self.trades if t.pnl and t.pnl <= 0]

        avg_win = sum(wins) / len(wins) if wins else 0
        avg_loss = sum(losses) / len(losses) if losses else 0

        # Profit factor
        gross_profit = sum(wins) if wins else 0
        gross_loss = sum(losses) if losses else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0

        # Sharpe ratio (simplified - annualized)
        if len(returns) > 1:
            avg_return_trade = sum(returns) / len(returns)
            std_returns = (sum((r - avg_return_trade) ** 2 for r in returns) / len(returns)) ** 0.5
            sharpe_ratio = (avg_return_trade / std_returns * (252 ** 0.5)) if std_returns > 0 else 0
        else:
            sharpe_ratio = 0

        # Exit reasons
        exit_reasons = {}
        for t in self.trades:
            reason = t.exit_reason or "Unknown"
            exit_reasons[reason] = exit_reasons.get(reason, 0) + 1

        # Format trades for output
        trades_data = [
            {
                'entry_time': t.entry_time,
                'entry_price': round(t.entry_price, 4),
                'exit_time': t.exit_time,
                'exit_price': round(t.exit_price, 4) if t.exit_price else None,
                'direction': t.direction,
                'pnl': round(t.pnl, 2) if t.pnl else 0,
                'exit_reason': t.exit_reason
            }
            for t in self.trades
        ]

        return BacktestResult(
            strategy_id=strategy.strategy_id,
            strategy_name=strategy.name,
            market_id=market_id,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=round(win_rate, 1),
            total_return=round(total_pnl, 2),
            total_return_pct=round(total_return_pct, 2),
            max_drawdown=round(self.max_drawdown * self.config.initial_capital, 2),
            max_drawdown_pct=round(self.max_drawdown * 100, 2),
            sharpe_ratio=round(sharpe_ratio, 2),
            profit_factor=round(profit_factor, 2),
            avg_trade_return=round(avg_return, 2),
            avg_win=round(avg_win, 2),
            avg_loss=round(avg_loss, 2),
            trades=trades_data,
            equity_curve=[{'timestamp': e['timestamp'], 'equity': round(e['equity'], 2)} for e in self.equity_curve],
            exit_reasons=exit_reasons
        )

    def _empty_result(self, strategy: BaseStrategy, market_id: str) -> BacktestResult:
        """Return empty result when no trades occurred."""
        return BacktestResult(
            strategy_id=strategy.strategy_id,
            strategy_name=strategy.name,
            market_id=market_id,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0,
            total_return=0,
            total_return_pct=0,
            max_drawdown=0,
            max_drawdown_pct=0,
            sharpe_ratio=0,
            profit_factor=0,
            avg_trade_return=0,
            avg_win=0,
            avg_loss=0,
            trades=[],
            equity_curve=[],
            exit_reasons={}
        )


def run_all_strategies(market_data: List[Dict], market_id: str = "unknown",
                       config: BacktestConfig = None) -> List[BacktestResult]:
    """
    Run all strategies against the same market data.

    Args:
        market_data: OHLCV candle data
        market_id: Market identifier
        config: Backtest configuration

    Returns:
        List of BacktestResult for each strategy
    """
    engine = BacktestEngine(config)
    results = []

    for strategy_class in ALL_STRATEGIES:
        strategy = strategy_class()
        result = engine.run(strategy, market_data, market_id)
        results.append(result)

    return results
