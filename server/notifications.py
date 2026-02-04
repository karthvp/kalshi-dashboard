"""
Notification module for sending alerts via Telegram.
"""
import os
import requests
from datetime import datetime
from typing import Optional


class TelegramNotifier:
    """Sends formatted alerts to Telegram."""

    def __init__(self):
        self.bot_token = os.environ.get('TELEGRAM_BOT_TOKEN', '')
        self.chat_id = os.environ.get('TELEGRAM_CHAT_ID', '')
        self.enabled = bool(self.bot_token and self.chat_id)

        if self.enabled:
            print("[Telegram] Notifier configured and ready")
        else:
            print("[Telegram] Not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)")

    def send_alert(self, alert: dict) -> bool:
        """
        Send formatted alert to Telegram.

        Args:
            alert: Dictionary containing alert details
                - type: 'BUY' or 'SELL'
                - title: Market title
                - strategy: Strategy name
                - price: Current price (0-1)
                - confidence: Signal confidence (0-1)
                - indicators: Indicator summary string
                - reason: Signal reason
                - time: Timestamp string

        Returns:
            True if sent successfully
        """
        if not self.enabled:
            print("[Telegram] Not configured, skipping alert")
            return False

        message = self._format_alert(alert)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"

        try:
            response = requests.post(url, json={
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': 'Markdown',
                'disable_web_page_preview': True
            }, timeout=10)

            if response.ok:
                print(f"[Telegram] Alert sent: {alert.get('type')} {alert.get('title', '')[:30]}")
                return True
            else:
                print(f"[Telegram] Failed: {response.status_code} - {response.text[:100]}")
                return False

        except Exception as e:
            print(f"[Telegram] Error sending alert: {e}")
            return False

    def _format_alert(self, alert: dict) -> str:
        """Format alert as Telegram message with markdown."""
        signal_type = alert.get('type', 'SIGNAL')
        emoji = "\U0001F7E2" if signal_type == 'BUY' else "\U0001F534"  # Green/Red circle

        confidence = alert.get('confidence', 0)
        confidence_pct = int(confidence * 100)
        bar_filled = int(confidence * 10)
        confidence_bar = "\u2588" * bar_filled + "\u2591" * (10 - bar_filled)

        price = alert.get('price', 0)
        price_display = f"{price:.0f}" if price > 1 else f"{price*100:.1f}"

        message = f"""
{emoji} *{signal_type} SIGNAL* {emoji}

*Market:* {alert.get('title', 'Unknown')}
*Strategy:* {alert.get('strategy', 'Unknown')}
*Price:* {price_display}\u00A2

*Confidence:* [{confidence_bar}] {confidence_pct}%

*Indicators:*
{alert.get('indicators', 'N/A')}

*Reason:* {alert.get('reason', 'N/A')}

_Scanned at {alert.get('time', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}_
"""
        return message.strip()

    def send_test(self) -> tuple:
        """
        Send a test message to verify configuration.

        Returns:
            (success: bool, message: str)
        """
        if not self.enabled:
            return False, "Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID environment variables."

        test_alert = {
            'type': 'BUY',
            'title': 'Test Market - Connection Verified',
            'strategy': 'System Test',
            'price': 0.50,
            'confidence': 0.85,
            'indicators': 'RSI: 28 (oversold)\nVolume: 2.1x average\nPrice: Near support',
            'reason': 'Test alert - your Telegram notifications are working!',
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }

        success = self.send_alert(test_alert)
        if success:
            return True, "Test alert sent successfully! Check your Telegram."
        else:
            return False, "Failed to send test alert. Check bot token and chat ID."

    def get_status(self) -> dict:
        """Get notifier status."""
        return {
            'enabled': self.enabled,
            'bot_configured': bool(self.bot_token),
            'chat_configured': bool(self.chat_id)
        }
