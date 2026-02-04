"""
Database module for TimescaleDB connection and schema management.
Stores historical market data for analysis and backtesting.
"""
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager

# Database URL from environment
DATABASE_URL = os.environ.get('DATABASE_URL', '')


def get_connection():
    """Get database connection."""
    if not DATABASE_URL:
        return None
    return psycopg2.connect(DATABASE_URL)


@contextmanager
def get_cursor(dict_cursor=False):
    """Context manager for database cursor."""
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
        conn.close()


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
