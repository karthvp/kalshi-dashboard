"""
Alert Manager - Processes signals and sends notifications with rate limiting.
Includes ensemble scoring and paper trade hooks.
"""
import time
import threading
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Callable

from .notifications import TelegramNotifier
from .signal_scorer import calculate_signal_strength, get_signal_grade
from .database import get_cursor, is_configured as db_configured
from .ensemble import EnsembleScorer
from psycopg2.extras import Json


class AlertManager:
    """Manages alert processing, rate limiting, and notification dispatch."""

    def __init__(self, notifier: TelegramNotifier, min_confidence: float = 0.7):
        """
        Initialize alert manager.

        Args:
            notifier: TelegramNotifier instance
            min_confidence: Minimum confidence threshold for alerts (0-1)
        """
        self.notifier = notifier
        self.min_confidence = min_confidence
        self.last_alert_time: Dict[str, float] = {}
        self.alert_cooldown = 3600  # 1 hour between alerts for same market
        self.cooldown_ttl = 7200  # 2 hours - clean up old entries
        self.alerts_sent: List[dict] = []
        self.alerts_skipped = 0
        self.lock = threading.Lock()
        self.paper_trader = None  # Set externally after init

    def _cleanup_old_cooldowns(self):
        """Remove cooldown entries older than TTL to prevent memory leaks."""
        now = time.time()
        cutoff = now - self.cooldown_ttl
        with self.lock:
            self.last_alert_time = {
                k: v for k, v in self.last_alert_time.items()
                if v > cutoff
            }

    def process_signal(
        self,
        market: dict,
        strategy_id: str,
        signal: dict,
        ohlcv: List[dict]
    ) -> bool:
        """
        Process a signal and send alert if criteria are met.

        Args:
            market: Market metadata
            strategy_id: Strategy that generated the signal
            signal: The signal (type, price, reason)
            ohlcv: Price history for confidence calculation

        Returns:
            True if alert was sent
        """
        market_id = market.get('id') or market.get('ticker', 'unknown')

        # Periodic cleanup of old cooldown entries (every 500 entries)
        if len(self.last_alert_time) > 500:
            self._cleanup_old_cooldowns()

        # Calculate confidence
        confidence, indicators = calculate_signal_strength(strategy_id, ohlcv, signal)

        # Check confidence threshold
        if confidence < self.min_confidence:
            return False

        # Check cooldown (avoid alert spam)
        now = time.time()
        with self.lock:
            last_time = self.last_alert_time.get(f"{market_id}:{strategy_id}", 0)
            if now - last_time < self.alert_cooldown:
                self.alerts_skipped += 1
                return False

        # Build alert
        alert = {
            'type': signal.get('type', 'SIGNAL'),
            'title': market.get('title', market_id),
            'ticker': market_id,
            'strategy': strategy_id,
            'price': signal.get('price', 0),
            'confidence': confidence,
            'grade': get_signal_grade(confidence),
            'indicators': indicators,
            'reason': signal.get('reason', ''),
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }

        # Send notification
        if self.notifier.send_alert(alert):
            with self.lock:
                self.last_alert_time[f"{market_id}:{strategy_id}"] = now
                self.alerts_sent.append(alert)

                # Keep only last 100 alerts in memory
                if len(self.alerts_sent) > 100:
                    self.alerts_sent = self.alerts_sent[-100:]

            # Store in database if configured
            self._store_signal(alert)

            # Paper trade hook
            if self.paper_trader:
                try:
                    self.paper_trader.on_signal(alert, market)
                except Exception as e:
                    print(f"[AlertManager] Paper trade error: {e}")

            return True

        return False

    def _store_signal(self, alert: dict):
        """Store signal in database for history."""
        if not db_configured():
            return

        try:
            with get_cursor() as cur:
                if cur is None:
                    return

                cur.execute("""
                    INSERT INTO signals (ticker, strategy_id, signal_type, price, confidence, indicators, reason, alert_sent)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    alert.get('ticker'),
                    alert.get('strategy'),
                    alert.get('type'),
                    alert.get('price'),
                    alert.get('confidence'),
                    Json(alert.get('indicators')) if alert.get('indicators') else None,
                    alert.get('reason'),
                    True
                ))
        except Exception as e:
            print(f"[AlertManager] Error storing signal: {e}")

    def get_recent_alerts(self, limit: int = 50) -> List[dict]:
        """Get recent alerts from memory."""
        with self.lock:
            return self.alerts_sent[-limit:]

    def get_status(self) -> dict:
        """Get alert manager status."""
        return {
            'min_confidence': self.min_confidence,
            'alert_cooldown_seconds': self.alert_cooldown,
            'alerts_sent_count': len(self.alerts_sent),
            'alerts_skipped_count': self.alerts_skipped,
            'notifier_enabled': self.notifier.enabled
        }

    def set_min_confidence(self, confidence: float):
        """Update minimum confidence threshold."""
        self.min_confidence = max(0.0, min(1.0, confidence))
        print(f"[AlertManager] Min confidence set to {self.min_confidence}")

    def set_cooldown(self, seconds: int):
        """Update alert cooldown period."""
        self.alert_cooldown = max(60, seconds)  # Minimum 1 minute
        print(f"[AlertManager] Cooldown set to {self.alert_cooldown}s")


class MarketScanner:
    """Background scanner that monitors markets for trading signals."""

    def __init__(
        self,
        alert_manager: AlertManager,
        get_markets_func: Callable,
        generate_signals_func: Callable,
        get_ohlcv_func: Callable,
        scan_interval: int = 300
    ):
        """
        Initialize the market scanner.

        Args:
            alert_manager: AlertManager instance
            get_markets_func: Function to fetch active markets
            generate_signals_func: Function to generate strategy signals
            get_ohlcv_func: Function to get OHLCV data for a market
            scan_interval: Seconds between scans (default 5 min)
        """
        self.alert_manager = alert_manager
        self.get_markets = get_markets_func
        self.generate_signals = generate_signals_func
        self.get_ohlcv = get_ohlcv_func
        self.scan_interval = scan_interval
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.last_scan: Optional[datetime] = None
        self.markets_scanned = 0
        self.signals_found = 0
        self.ensemble_scorer = EnsembleScorer()

        # Strategies to scan (traditional + binary market strategies)
        self.strategies = [
            'vwap-reversion',
            'rsi-divergence',
            'momentum-breakout',
            'volume-spike',
            'mean-reversion-bands',
            'scalping-spread',
            'breakout-consolidation',
            'pairs-arbitrage',
            'trend-following-ema',
            'probability-mispricing',
            'time-decay',
            'overreaction-reversion',
            'spread-liquidity',
        ]

    def start(self):
        """Start the scanner thread."""
        if self.running:
            print("[Scanner] Already running")
            return

        self.running = True
        self.thread = threading.Thread(target=self._scan_loop, daemon=True)
        self.thread.start()
        print(f"[Scanner] Started - scanning every {self.scan_interval}s")

    def stop(self):
        """Stop the scanner."""
        self.running = False
        print("[Scanner] Stopped")

    def _scan_loop(self):
        """Main scanning loop."""
        # Initial delay to let server start
        time.sleep(15)

        while self.running:
            try:
                self._scan_all_markets()
            except Exception as e:
                print(f"[Scanner] Error: {e}")

            time.sleep(self.scan_interval)

    def _scan_all_markets(self):
        """Scan all active markets with all strategies, using ensemble scoring."""
        markets = self.get_markets()

        if not markets:
            return

        self.last_scan = datetime.now()
        scan_signals = 0

        for market in markets:
            ticker = market.get('id') or market.get('ticker')
            if not ticker:
                continue

            # Get OHLCV data
            ohlcv = self.get_ohlcv(ticker)
            if not ohlcv or len(ohlcv) < 20:
                continue

            self.markets_scanned += 1

            # Collect all strategy results for this market
            strategy_results = {}
            for strategy_id in self.strategies:
                try:
                    result = self.generate_signals(strategy_id, ohlcv)
                    signals = result.get('signals', [])
                    if signals and signals[-1].get('type') in ('BUY', 'SELL'):
                        strategy_results[strategy_id] = result

                        # Still send individual high-confidence signals as supplementary
                        latest = signals[-1]
                        confidence = latest.get('confidence', 0)
                        if confidence > 0.85:
                            scan_signals += 1
                            self.signals_found += 1
                            self.alert_manager.process_signal(
                                market, strategy_id, latest, ohlcv
                            )
                except Exception as e:
                    print(f"[Scanner] Error processing {ticker}/{strategy_id}: {e}")

            # Ensemble consensus for this market
            if strategy_results:
                consensus = self.ensemble_scorer.score_market(ticker, strategy_results)
                if consensus['direction'] in ('BUY', 'SELL') and consensus['consensus_score'] > 0.5:
                    consensus_signal = {
                        'type': consensus['direction'],
                        'price': ohlcv[-1].get('close', 0),
                        'reason': f"Consensus ({len(consensus['agreeing_strategies'])} strategies agree, score: {consensus['consensus_score']:.2f})"
                    }
                    scan_signals += 1
                    self.signals_found += 1
                    self.alert_manager.process_signal(
                        market, 'ensemble-consensus', consensus_signal, ohlcv
                    )

        if scan_signals > 0:
            print(f"[Scanner] Found {scan_signals} signals in scan")

    def get_status(self) -> dict:
        """Get scanner status."""
        return {
            'running': self.running,
            'scan_interval': self.scan_interval,
            'last_scan': self.last_scan.isoformat() if self.last_scan else None,
            'markets_scanned': self.markets_scanned,
            'signals_found': self.signals_found,
            'strategies_enabled': self.strategies
        }

    def set_strategies(self, strategies: List[str]):
        """Update the list of strategies to scan."""
        self.strategies = strategies
        print(f"[Scanner] Strategies updated: {strategies}")
