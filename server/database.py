"""
Database module for TimescaleDB connection and schema management.
Stores historical market data for analysis and backtesting.
"""
import os
import logging
import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager

logger = logging.getLogger(__name__)

# Database URL from environment
DATABASE_URL = os.environ.get('DATABASE_URL', '')

# Connection pool (singleton)
_connection_pool = None


def _get_pool():
    """Get or create connection pool."""
    global _connection_pool
    if _connection_pool is None and DATABASE_URL:
        try:
            _connection_pool = pool.ThreadedConnectionPool(
                minconn=2,
                maxconn=10,
                dsn=DATABASE_URL
            )
            logger.info("[Database] Connection pool created (min=2, max=10)")
        except Exception as e:
            logger.error(f"[Database] Failed to create connection pool: {e}")
            return None
    return _connection_pool


def get_connection():
    """Get database connection from pool."""
    if not DATABASE_URL:
        return None
    p = _get_pool()
    if p:
        try:
            return p.getconn()
        except Exception as e:
            logger.error(f"[Database] Failed to get connection from pool: {e}")
            return None
    return None


def _return_connection(conn):
    """Return connection to pool."""
    p = _get_pool()
    if p and conn:
        try:
            p.putconn(conn)
        except Exception as e:
            logger.error(f"[Database] Failed to return connection to pool: {e}")


@contextmanager
def get_cursor(dict_cursor=False):
    """Context manager for database cursor with connection pooling."""
    conn = get_connection()
    if not conn:
        yield None
        return

    try:
        cursor_factory = RealDictCursor if dict_cursor else None
        with conn.cursor(cursor_factory=cursor_factory) as cur:
            yield cur
            conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        _return_connection(conn)


def init_schema():
    """Initialize database schema."""
    if not DATABASE_URL:
        print("[Database] No DATABASE_URL configured, skipping schema init")
        return False

    schema_sql = """
    -- Markets table
    CREATE TABLE IF NOT EXISTS markets (
        id SERIAL PRIMARY KEY,
        ticker VARCHAR(100) UNIQUE NOT NULL,
        title TEXT,
        category VARCHAR(50),
        event_ticker VARCHAR(100),
        market_type VARCHAR(20) DEFAULT 'binary',
        expiration_time TIMESTAMPTZ,
        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW()
    );

    -- Price history table
    CREATE TABLE IF NOT EXISTS price_history (
        time TIMESTAMPTZ NOT NULL,
        ticker VARCHAR(100) NOT NULL,
        yes_price DECIMAL(6,4),
        no_price DECIMAL(6,4),
        volume INTEGER,
        open_interest INTEGER
    );

    -- Create index on ticker and time for fast queries
    CREATE INDEX IF NOT EXISTS idx_price_history_ticker_time
    ON price_history (ticker, time DESC);

    -- Signals/alerts history table
    CREATE TABLE IF NOT EXISTS signals (
        id SERIAL PRIMARY KEY,
        time TIMESTAMPTZ DEFAULT NOW(),
        ticker VARCHAR(100),
        strategy_id VARCHAR(50),
        signal_type VARCHAR(10),
        price DECIMAL(6,4),
        confidence DECIMAL(4,3),
        indicators JSONB,
        reason TEXT,
        alert_sent BOOLEAN DEFAULT FALSE
    );

    -- Create index on signals for recent lookups
    CREATE INDEX IF NOT EXISTS idx_signals_time ON signals (time DESC);
    CREATE INDEX IF NOT EXISTS idx_signals_ticker ON signals (ticker);

    -- Add settlement tracking columns to markets (if not exists)
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'markets' AND column_name = 'settlement_result') THEN
            ALTER TABLE markets ADD COLUMN settlement_result VARCHAR(10);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'markets' AND column_name = 'settled_at') THEN
            ALTER TABLE markets ADD COLUMN settled_at TIMESTAMPTZ;
        END IF;
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'markets' AND column_name = 'market_status') THEN
            ALTER TABLE markets ADD COLUMN market_status VARCHAR(20) DEFAULT 'open';
        END IF;
    EXCEPTION WHEN OTHERS THEN
        NULL;
    END $$;

    -- Paper trades table (Enhancement #2)
    CREATE TABLE IF NOT EXISTS paper_trades (
        id SERIAL PRIMARY KEY,
        signal_id INTEGER REFERENCES signals(id),
        ticker VARCHAR(100) NOT NULL,
        strategy_id VARCHAR(50),
        direction VARCHAR(10) NOT NULL,
        entry_price DECIMAL(10,4),
        entry_time TIMESTAMPTZ DEFAULT NOW(),
        exit_price DECIMAL(10,4),
        exit_time TIMESTAMPTZ,
        quantity DECIMAL(10,2) DEFAULT 100,
        pnl DECIMAL(10,2),
        status VARCHAR(20) DEFAULT 'open',
        exit_reason TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_paper_trades_status ON paper_trades (status);
    CREATE INDEX IF NOT EXISTS idx_paper_trades_ticker ON paper_trades (ticker);

    -- Paper portfolio table (Enhancement #2)
    CREATE TABLE IF NOT EXISTS paper_portfolio (
        id SERIAL PRIMARY KEY,
        cash DECIMAL(12,2) DEFAULT 10000,
        total_value DECIMAL(12,2) DEFAULT 10000,
        updated_at TIMESTAMPTZ DEFAULT NOW()
    );

    -- Optimized params table (Enhancement #3)
    CREATE TABLE IF NOT EXISTS optimized_params (
        id SERIAL PRIMARY KEY,
        strategy_id VARCHAR(50) NOT NULL,
        params JSONB,
        sharpe_ratio DECIMAL(8,4),
        win_rate DECIMAL(6,4),
        total_return DECIMAL(10,4),
        optimized_at TIMESTAMPTZ DEFAULT NOW(),
        market_data_range TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_optimized_params_strategy ON optimized_params (strategy_id, optimized_at DESC);

    -- Backtest results table (Enhancement #7)
    CREATE TABLE IF NOT EXISTS backtest_results (
        id SERIAL PRIMARY KEY,
        strategy_id VARCHAR(50) NOT NULL,
        market_id VARCHAR(100),
        config JSONB,
        total_trades INTEGER,
        win_rate DECIMAL(6,4),
        total_return DECIMAL(10,4),
        sharpe_ratio DECIMAL(8,4),
        profit_factor DECIMAL(8,4),
        max_drawdown DECIMAL(8,4),
        equity_curve JSONB,
        trades JSONB,
        ran_at TIMESTAMPTZ DEFAULT NOW()
    );
    CREATE INDEX IF NOT EXISTS idx_backtest_results_strategy ON backtest_results (strategy_id, ran_at DESC);

    -- Signals archive table (Enhancement #5)
    CREATE TABLE IF NOT EXISTS signals_archive (
        id INTEGER,
        time TIMESTAMPTZ,
        ticker VARCHAR(100),
        strategy_id VARCHAR(50),
        signal_type VARCHAR(10),
        price DECIMAL(6,4),
        confidence DECIMAL(4,3),
        indicators JSONB,
        reason TEXT,
        alert_sent BOOLEAN,
        archived_at TIMESTAMPTZ DEFAULT NOW()
    );

    -- User preferences table (Enhancement #8)
    CREATE TABLE IF NOT EXISTS user_preferences (
        id SERIAL PRIMARY KEY,
        user_id VARCHAR(50) DEFAULT 'default' UNIQUE,
        min_confidence DECIMAL(4,3) DEFAULT 0.7,
        enabled_strategies TEXT[],
        enabled_categories TEXT[],
        watchlist TEXT[],
        alert_channels TEXT[],
        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW()
    );

    -- Community strategies table (AI-parsed user submissions)
    CREATE TABLE IF NOT EXISTS community_strategies (
        id SERIAL PRIMARY KEY,
        strategy_id VARCHAR(100) UNIQUE NOT NULL,
        name VARCHAR(200) NOT NULL,
        type VARCHAR(50) NOT NULL,
        description TEXT NOT NULL,
        preferred_categories TEXT[],
        optimal_timeframes TEXT[],
        submitted_by VARCHAR(100) DEFAULT 'anonymous',
        original_input TEXT NOT NULL,
        status VARCHAR(20) DEFAULT 'active',
        created_at TIMESTAMPTZ DEFAULT NOW()
    );
    CREATE INDEX IF NOT EXISTS idx_community_strategies_status ON community_strategies (status, created_at DESC);
    """

    # TimescaleDB hypertable creation (optional - only if TimescaleDB extension exists)
    timescale_sql = """
    -- Try to create hypertable (fails gracefully if not TimescaleDB)
    DO $$
    BEGIN
        -- Check if timescaledb extension exists
        IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
            -- Convert to hypertable if not already
            PERFORM create_hypertable('price_history', 'time', if_not_exists => TRUE);

            -- Add compression policy (compress data older than 7 days)
            PERFORM add_compression_policy('price_history', INTERVAL '7 days', if_not_exists => TRUE);

            -- Add default 90-day retention policy (Enhancement #5)
            PERFORM add_retention_policy('price_history', INTERVAL '90 days', if_not_exists => TRUE);
        END IF;
    EXCEPTION WHEN OTHERS THEN
        -- Ignore errors (table might already be a hypertable)
        NULL;
    END $$;
    """

    try:
        conn = get_connection()
        if not conn:
            return False

        with conn.cursor() as cur:
            # Create base schema
            cur.execute(schema_sql)
            conn.commit()
            print("[Database] Base schema created successfully")

            # Try TimescaleDB-specific features
            try:
                cur.execute(timescale_sql)
                conn.commit()
                print("[Database] TimescaleDB features enabled")
            except Exception as e:
                print(f"[Database] TimescaleDB features not available: {e}")

        conn.close()
        return True

    except Exception as e:
        print(f"[Database] Schema init failed: {e}")
        return False


def is_configured():
    """Check if database is configured."""
    return bool(DATABASE_URL)


def test_connection():
    """Test database connection."""
    if not DATABASE_URL:
        return False, "DATABASE_URL not configured"

    try:
        conn = get_connection()
        if conn:
            conn.close()
            return True, "Connected successfully"
        return False, "Connection returned None"
    except Exception as e:
        return False, str(e)


def configure_retention(days: int):
    """Configure retention policy for price_history (TimescaleDB)."""
    with get_cursor() as cur:
        if cur is None:
            return False
        try:
            cur.execute("""
                DO $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
                        PERFORM add_retention_policy('price_history', INTERVAL '%s days', if_not_exists => TRUE);
                    END IF;
                END $$;
            """, (days,))
            return True
        except Exception:
            return False


def get_database_size():
    """Get per-table sizes and row counts."""
    with get_cursor(dict_cursor=True) as cur:
        if cur is None:
            return {}
        tables = ['markets', 'price_history', 'signals', 'signals_archive',
                  'paper_trades', 'paper_portfolio', 'optimized_params',
                  'backtest_results', 'user_preferences', 'community_strategies']
        result = {}
        for table in tables:
            try:
                cur.execute(f"SELECT COUNT(*) as row_count FROM {table}")
                row_count = cur.fetchone()['row_count']
                cur.execute(f"SELECT pg_total_relation_size('{table}') as size_bytes")
                size_bytes = cur.fetchone()['size_bytes']
                result[table] = {
                    'row_count': row_count,
                    'size_bytes': size_bytes,
                    'size_human': _format_bytes(size_bytes)
                }
            except Exception:
                result[table] = {'row_count': 0, 'size_bytes': 0, 'size_human': '0 B'}
        return result


def archive_old_signals(days: int = 90):
    """Move signals older than N days to signals_archive table."""
    with get_cursor() as cur:
        if cur is None:
            return 0
        cur.execute("""
            WITH moved AS (
                DELETE FROM signals
                WHERE time < NOW() - INTERVAL '%s days'
                RETURNING *
            )
            INSERT INTO signals_archive (id, time, ticker, strategy_id, signal_type, price, confidence, indicators, reason, alert_sent)
            SELECT id, time, ticker, strategy_id, signal_type, price, confidence, indicators, reason, alert_sent FROM moved
        """, (days,))
        return cur.rowcount


def _format_bytes(size_bytes):
    """Format bytes into human-readable string."""
    if size_bytes == 0:
        return '0 B'
    units = ['B', 'KB', 'MB', 'GB']
    i = 0
    size = float(size_bytes)
    while size >= 1024 and i < len(units) - 1:
        size /= 1024
        i += 1
    return f"{size:.1f} {units[i]}"
