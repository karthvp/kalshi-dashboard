"""
Paper Trader - Virtual portfolio that auto-executes on signals.
Tracks entry/exit, P&L, and equity curve.
"""
import logging
import threading
from datetime import datetime
from typing import List, Optional

from .database import get_cursor, is_configured

logger = logging.getLogger(__name__)


class PaperTrader:
    """Virtual portfolio that executes paper trades from signals."""

    def __init__(self, position_size: float = 100.0, initial_cash: float = 10000.0):
        self.position_size = position_size
        self.initial_cash = initial_cash
        self.lock = threading.Lock()
        self._ensure_portfolio()

    def _ensure_portfolio(self):
        """Ensure paper_portfolio has at least one row."""
        if not is_configured():
            return
        try:
            with get_cursor(dict_cursor=True) as cur:
                if cur is None:
                    return
                cur.execute("SELECT COUNT(*) as cnt FROM paper_portfolio")
                if cur.fetchone()['cnt'] == 0:
                    cur.execute(
                        "INSERT INTO paper_portfolio (cash, total_value) VALUES (%s, %s)",
                        (self.initial_cash, self.initial_cash)
                    )
        except Exception as e:
            logger.error(f"[PaperTrader] Error ensuring portfolio: {e}")

    def on_signal(self, signal: dict, market: dict):
        """
        Process a signal - open on BUY, close matching on SELL.

        Args:
            signal: Alert dict with type, ticker, strategy, price, confidence
            market: Market metadata
        """
        if not is_configured():
            return

        signal_type = signal.get('type')
        ticker = signal.get('ticker')
        strategy_id = signal.get('strategy')
        price = signal.get('price')

        if not all([signal_type, ticker, price]):
            return

        with self.lock:
            if signal_type == 'BUY':
                self._open_position(ticker, strategy_id, price)
            elif signal_type == 'SELL':
                self._close_position(ticker, strategy_id, price, 'signal_exit')

    def _open_position(self, ticker: str, strategy_id: str, price: float):
        """Open a new paper position."""
        try:
            with get_cursor() as cur:
                if cur is None:
                    return

                # Check if we already have an open position for this ticker+strategy
                cur.execute("""
                    SELECT id FROM paper_trades
                    WHERE ticker = %s AND strategy_id = %s AND status = 'open'
                    LIMIT 1
                """, (ticker, strategy_id))
                if cur.fetchone():
                    return  # Already open

                # Check available cash
                cur.execute("SELECT cash FROM paper_portfolio ORDER BY id LIMIT 1")
                row = cur.fetchone()
                cash = float(row[0]) if row else self.initial_cash

                if cash < self.position_size:
                    return  # Insufficient funds

                # Open position
                cur.execute("""
                    INSERT INTO paper_trades (ticker, strategy_id, direction, entry_price, entry_time, quantity, status)
                    VALUES (%s, %s, 'long', %s, NOW(), %s, 'open')
                """, (ticker, strategy_id, price, self.position_size))

                # Deduct cash
                cur.execute("""
                    UPDATE paper_portfolio SET cash = cash - %s, updated_at = NOW()
                """, (self.position_size,))

                logger.info(f"[PaperTrader] Opened {ticker} @ {price} ({strategy_id})")
        except Exception as e:
            logger.error(f"[PaperTrader] Error opening position: {e}")

    def _close_position(self, ticker: str, strategy_id: str, price: float, exit_reason: str):
        """Close an open paper position."""
        try:
            with get_cursor(dict_cursor=True) as cur:
                if cur is None:
                    return

                # Find open position
                cur.execute("""
                    SELECT id, entry_price, quantity FROM paper_trades
                    WHERE ticker = %s AND strategy_id = %s AND status = 'open'
                    ORDER BY entry_time ASC LIMIT 1
                """, (ticker, strategy_id))
                row = cur.fetchone()
                if not row:
                    return

                entry_price = float(row['entry_price'])
                quantity = float(row['quantity'])
                # Binary market P&L: (exit - entry) * $100 per contract
                pnl = round((price - entry_price) * 100, 2)

                cur.execute("""
                    UPDATE paper_trades
                    SET exit_price = %s, exit_time = NOW(), pnl = %s, status = 'closed', exit_reason = %s
                    WHERE id = %s
                """, (price, pnl, exit_reason, row['id']))

                # Return cash + P&L
                cur.execute("""
                    UPDATE paper_portfolio SET cash = cash + %s + %s, updated_at = NOW()
                """, (quantity, pnl))

                logger.info(f"[PaperTrader] Closed {ticker} @ {price}, P&L: ${pnl}")
        except Exception as e:
            logger.error(f"[PaperTrader] Error closing position: {e}")

    def place_trade(self, ticker: str, direction: str, quantity: float = None) -> dict:
        """
        Manually place a paper trade.

        Args:
            ticker: Market ticker
            direction: 'yes' or 'no'
            quantity: Dollar amount to invest (defaults to position_size)

        Returns:
            Trade result dict
        """
        if not is_configured():
            return {'success': False, 'error': 'Database not configured'}

        qty = quantity or self.position_size
        direction = direction.lower()

        if direction not in ('yes', 'no'):
            return {'success': False, 'error': 'Direction must be yes or no'}

        with self.lock:
            try:
                with get_cursor(dict_cursor=True) as cur:
                    if cur is None:
                        return {'success': False, 'error': 'Database unavailable'}

                    # Check available cash
                    cur.execute("SELECT cash FROM paper_portfolio ORDER BY id LIMIT 1")
                    row = cur.fetchone()
                    cash = float(row['cash']) if row else self.initial_cash

                    if cash < qty:
                        return {'success': False, 'error': f'Insufficient funds: ${cash:.2f} available, ${qty:.2f} needed'}

                    # Get current market price
                    cur.execute("""
                        SELECT yes_price FROM price_history
                        WHERE ticker = %s AND yes_price IS NOT NULL
                        ORDER BY time DESC LIMIT 1
                    """, (ticker,))
                    price_row = cur.fetchone()
                    price = float(price_row['yes_price']) if price_row else 0.5

                    # For 'no' direction, entry price is 1 - yes_price
                    entry_price = price if direction == 'yes' else (1.0 - price)

                    # Open position
                    cur.execute("""
                        INSERT INTO paper_trades (ticker, strategy_id, direction, entry_price, entry_time, quantity, status)
                        VALUES (%s, %s, %s, %s, NOW(), %s, 'open')
                        RETURNING id
                    """, (ticker, 'manual', direction, entry_price, qty))
                    trade_id = cur.fetchone()['id']

                    # Deduct cash
                    cur.execute("""
                        UPDATE paper_portfolio SET cash = cash - %s, updated_at = NOW()
                    """, (qty,))

                    logger.info(f"[PaperTrader] Manual trade: {direction} {ticker} @ {entry_price} (${qty})")
                    return {
                        'success': True,
                        'trade_id': trade_id,
                        'ticker': ticker,
                        'direction': direction,
                        'entry_price': round(entry_price, 4),
                        'quantity': qty
                    }
            except Exception as e:
                logger.error(f"[PaperTrader] Error placing manual trade: {e}")
                return {'success': False, 'error': str(e)}

    def close_trade(self, trade_id: int) -> dict:
        """
        Manually close a paper trade by ID.

        Args:
            trade_id: ID of the trade to close

        Returns:
            Close result dict
        """
        if not is_configured():
            return {'success': False, 'error': 'Database not configured'}

        with self.lock:
            try:
                with get_cursor(dict_cursor=True) as cur:
                    if cur is None:
                        return {'success': False, 'error': 'Database unavailable'}

                    # Find open trade
                    cur.execute("""
                        SELECT id, ticker, direction, entry_price, quantity FROM paper_trades
                        WHERE id = %s AND status = 'open'
                    """, (trade_id,))
                    trade = cur.fetchone()
                    if not trade:
                        return {'success': False, 'error': 'Trade not found or already closed'}

                    ticker = trade['ticker']
                    entry_price = float(trade['entry_price'])
                    quantity = float(trade['quantity'])
                    direction = trade['direction']

                    # Get current price
                    cur.execute("""
                        SELECT yes_price FROM price_history
                        WHERE ticker = %s AND yes_price IS NOT NULL
                        ORDER BY time DESC LIMIT 1
                    """, (ticker,))
                    price_row = cur.fetchone()
                    if not price_row:
                        return {'success': False, 'error': 'No current price available'}

                    yes_price = float(price_row['yes_price'])
                    exit_price = yes_price if direction == 'yes' else (1.0 - yes_price)

                    # P&L: (exit - entry) * 100
                    pnl = round((exit_price - entry_price) * 100, 2)

                    cur.execute("""
                        UPDATE paper_trades
                        SET exit_price = %s, exit_time = NOW(), pnl = %s, status = 'closed', exit_reason = 'manual_close'
                        WHERE id = %s
                    """, (exit_price, pnl, trade_id))

                    # Return cash + P&L
                    cur.execute("""
                        UPDATE paper_portfolio SET cash = cash + %s + %s, updated_at = NOW()
                    """, (quantity, pnl))

                    logger.info(f"[PaperTrader] Closed trade {trade_id}: {ticker} @ {exit_price}, P&L: ${pnl}")
                    return {
                        'success': True,
                        'trade_id': trade_id,
                        'exit_price': round(exit_price, 4),
                        'pnl': pnl
                    }
            except Exception as e:
                logger.error(f"[PaperTrader] Error closing trade: {e}")
                return {'success': False, 'error': str(e)}

    def update_portfolio(self):
        """Mark open positions to market and update total_value."""
        if not is_configured():
            return
        try:
            with get_cursor(dict_cursor=True) as cur:
                if cur is None:
                    return

                # Get all open positions
                cur.execute("""
                    SELECT ticker, entry_price, quantity FROM paper_trades WHERE status = 'open'
                """)
                open_positions = cur.fetchall()

                if not open_positions:
                    cur.execute("""
                        UPDATE paper_portfolio SET total_value = cash, updated_at = NOW()
                    """)
                    return

                # Get latest prices
                tickers = [p['ticker'] for p in open_positions]
                cur.execute("""
                    SELECT DISTINCT ON (ticker) ticker, yes_price
                    FROM price_history WHERE ticker = ANY(%s)
                    ORDER BY ticker, time DESC
                """, (tickers,))

                prices = {}
                for row in cur.fetchall():
                    if row['yes_price'] is not None:
                        prices[row['ticker']] = float(row['yes_price'])

                # Calculate unrealized value
                unrealized = 0.0
                for pos in open_positions:
                    entry = float(pos['entry_price'])
                    qty = float(pos['quantity'])
                    current = prices.get(pos['ticker'])
                    if current is not None:
                        unrealized += qty + (current - entry) * 100  # invested + P&L
                    else:
                        unrealized += qty  # no current price, count invested amount only

                cur.execute("""
                    UPDATE paper_portfolio
                    SET total_value = cash + %s, updated_at = NOW()
                """, (unrealized,))
        except Exception as e:
            logger.error(f"[PaperTrader] Error updating portfolio: {e}")

    def get_open_positions(self) -> List[dict]:
        """Get all open paper positions."""
        with get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return []
            cur.execute("""
                SELECT id, ticker, strategy_id, direction, entry_price, entry_time, quantity
                FROM paper_trades WHERE status = 'open'
                ORDER BY entry_time DESC
            """)
            return [dict(row) for row in cur.fetchall()]

    def get_closed_trades(self, limit: int = 50) -> List[dict]:
        """Get closed paper trades."""
        with get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return []
            cur.execute("""
                SELECT id, ticker, strategy_id, direction, entry_price, entry_time,
                       exit_price, exit_time, quantity, pnl, exit_reason
                FROM paper_trades WHERE status = 'closed'
                ORDER BY exit_time DESC LIMIT %s
            """, (limit,))
            return [dict(row) for row in cur.fetchall()]

    def get_portfolio_summary(self) -> dict:
        """Get paper portfolio summary."""
        with get_cursor(dict_cursor=True) as cur:
            if cur is None:
                return {'cash': self.initial_cash, 'total_value': self.initial_cash,
                        'open_positions': 0, 'closed_trades': 0, 'total_pnl': 0}

            cur.execute("SELECT cash, total_value, updated_at FROM paper_portfolio ORDER BY id LIMIT 1")
            portfolio = cur.fetchone()

            cur.execute("SELECT COUNT(*) as cnt FROM paper_trades WHERE status = 'open'")
            open_count = cur.fetchone()['cnt']

            cur.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(pnl), 0) as total_pnl FROM paper_trades WHERE status = 'closed'")
            closed = cur.fetchone()

            # Get equity curve data (portfolio value over time from closed trades)
            cur.execute("""
                SELECT exit_time as time, SUM(pnl) OVER (ORDER BY exit_time) as cumulative_pnl
                FROM paper_trades WHERE status = 'closed' AND exit_time IS NOT NULL
                ORDER BY exit_time
            """)
            equity_points = []
            for row in cur.fetchall():
                equity_points.append({
                    'time': row['time'].isoformat() if row['time'] else None,
                    'value': round(self.initial_cash + float(row['cumulative_pnl']), 2)
                })

            return {
                'cash': float(portfolio['cash']) if portfolio else self.initial_cash,
                'total_value': float(portfolio['total_value']) if portfolio else self.initial_cash,
                'initial_cash': self.initial_cash,
                'open_positions': open_count,
                'closed_trades': closed['cnt'],
                'total_pnl': round(float(closed['total_pnl']), 2),
                'return_pct': round((float(closed['total_pnl']) / self.initial_cash) * 100, 2) if self.initial_cash > 0 else 0,
                'equity_curve': equity_points,
                'updated_at': portfolio['updated_at'].isoformat() if portfolio and portfolio['updated_at'] else None
            }

    def reset(self):
        """Reset paper portfolio to initial state."""
        with get_cursor() as cur:
            if cur is None:
                return False
            cur.execute("DELETE FROM paper_trades")
            cur.execute("DELETE FROM paper_portfolio")
            cur.execute(
                "INSERT INTO paper_portfolio (cash, total_value) VALUES (%s, %s)",
                (self.initial_cash, self.initial_cash)
            )
            logger.info("[PaperTrader] Portfolio reset")
            return True
