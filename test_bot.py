import json
import os
import pytest
from unittest.mock import patch, MagicMock, AsyncMock

# Set test environment
os.environ["TELEGRAM_BOT_TOKEN"] = "test_token"
os.environ["TELEGRAM_CHAT_ID"] = "123456"

import settings
from main import (
    fetch_rates,
    load_cached_rates,
    save_cached_rates,
    filter_rates,
    detect_changes,
    format_rates,
    send_telegram_message,
)


# ============== Sample Data ==============

SAMPLE_API_RESPONSE = {
    "success": True,
    "message": None,
    "data": {
        "cash": [
            {"buyCode": "USD", "sellCode": "KZT", "buyRate": "492.00", "sellRate": "499.00"},
            {"buyCode": "EUR", "sellCode": "KZT", "buyRate": "520.00", "sellRate": "530.00"},
            {"buyCode": "RUB", "sellCode": "KZT", "buyRate": "5.10", "sellRate": "5.30"},
        ],
        "non_cash": [
            {"buyCode": "USD", "sellCode": "KZT", "buyRate": "493.00", "sellRate": "498.00"},
            {"buyCode": "EUR", "sellCode": "KZT", "buyRate": "521.00", "sellRate": "529.00"},
        ],
        "mobile": [
            {"buyCode": "USD", "sellCode": "KZT", "buyRate": "491.00", "sellRate": "500.00"},
        ],
    },
    "status": 200,
}

SAMPLE_OLD_RATES = {
    "cash": [
        {"buyCode": "USD", "sellCode": "KZT", "buyRate": "490.00", "sellRate": "497.00"},
        {"buyCode": "EUR", "sellCode": "KZT", "buyRate": "520.00", "sellRate": "530.00"},
    ],
    "non_cash": [
        {"buyCode": "USD", "sellCode": "KZT", "buyRate": "491.00", "sellRate": "496.00"},
    ],
}


# ============== Test Settings ==============

class TestSettings:
    def setup_method(self):
        """Clean up settings file before each test."""
        if os.path.exists(settings.SETTINGS_FILE):
            os.remove(settings.SETTINGS_FILE)

    def teardown_method(self):
        """Clean up after tests."""
        if os.path.exists(settings.SETTINGS_FILE):
            os.remove(settings.SETTINGS_FILE)

    def test_load_default_settings(self):
        """Test loading default settings when no file exists."""
        result = settings.load_settings()
        assert result["tracked_currencies"] == ["USD", "EUR", "RUB"]
        assert result["alert_threshold"] == 1.0
        assert result["schedule_enabled"] == True

    def test_save_and_load_settings(self):
        """Test saving and loading settings."""
        test_settings = {
            "tracked_currencies": ["USD"],
            "alert_threshold": 2.0,
            "rate_types": ["cash"],
            "schedule_hours": [10],
            "schedule_enabled": False,
        }
        settings.save_settings(test_settings)

        result = settings.load_settings()
        assert result["tracked_currencies"] == ["USD"]
        assert result["alert_threshold"] == 2.0

    def test_get_setting(self):
        """Test getting individual setting."""
        result = settings.get_setting("alert_threshold")
        assert result == 1.0

    def test_update_setting(self):
        """Test updating individual setting."""
        settings.update_setting("alert_threshold", 3.0)
        result = settings.get_setting("alert_threshold")
        assert result == 3.0


# ============== Test API Functions ==============

class TestAPIFunctions:
    @patch("main.requests.get")
    def test_fetch_rates_success(self, mock_get):
        """Test successful API fetch."""
        mock_response = MagicMock()
        mock_response.json.return_value = SAMPLE_API_RESPONSE
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        result = fetch_rates()

        assert result["success"] == True
        assert "data" in result
        assert len(result["data"]["cash"]) == 3
        mock_get.assert_called_once()

    @patch("main.requests.get")
    def test_fetch_rates_timeout(self, mock_get):
        """Test API timeout handling."""
        mock_get.side_effect = Exception("Timeout")

        with pytest.raises(Exception):
            fetch_rates()


# ============== Test Cache Functions ==============

class TestCacheFunctions:
    def setup_method(self):
        """Set up test cache file path."""
        self.test_cache = "test_rates_cache.json"

    def teardown_method(self):
        """Clean up test cache file."""
        if os.path.exists(self.test_cache):
            os.remove(self.test_cache)

    @patch("main.RATES_CACHE_FILE", "test_rates_cache.json")
    def test_save_and_load_cached_rates(self):
        """Test saving and loading cached rates."""
        test_data = {"cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "500"}]}

        save_cached_rates(test_data)
        result = load_cached_rates()

        assert result == test_data

    @patch("main.RATES_CACHE_FILE", "nonexistent_cache.json")
    def test_load_empty_cache(self):
        """Test loading when cache doesn't exist."""
        result = load_cached_rates()
        assert result == {}


# ============== Test Filter Functions ==============

class TestFilterFunctions:
    def test_filter_rates_with_tracked(self):
        """Test filtering rates with tracked currencies."""
        rates = [
            {"buyCode": "USD", "sellCode": "KZT", "buyRate": "492"},
            {"buyCode": "EUR", "sellCode": "KZT", "buyRate": "520"},
            {"buyCode": "CNY", "sellCode": "KZT", "buyRate": "68"},
        ]

        with patch.object(settings, "get_setting", return_value=["USD", "EUR"]):
            result = filter_rates(rates)

        assert len(result) == 2
        assert result[0]["buyCode"] == "USD"
        assert result[1]["buyCode"] == "EUR"

    def test_filter_rates_empty_tracked(self):
        """Test filtering with empty tracked list returns all."""
        rates = [
            {"buyCode": "USD", "sellCode": "KZT"},
            {"buyCode": "EUR", "sellCode": "KZT"},
        ]

        with patch.object(settings, "get_setting", return_value=[]):
            result = filter_rates(rates)

        assert len(result) == 2


# ============== Test Change Detection ==============

class TestChangeDetection:
    def test_detect_no_changes(self):
        """Test when rates haven't changed."""
        old_rates = {
            "cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "492.00", "sellRate": "499.00"}]
        }
        new_rates = {
            "cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "492.00", "sellRate": "499.00"}]
        }

        with patch.object(settings, "get_setting", side_effect=lambda k: {
            "alert_threshold": 1.0,
            "rate_types": ["cash"],
            "tracked_currencies": ["USD"],
        }[k]):
            alerts = detect_changes(old_rates, new_rates)

        assert len(alerts) == 0

    def test_detect_significant_change(self):
        """Test detection of significant rate change."""
        old_rates = {
            "cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "490.00", "sellRate": "497.00"}]
        }
        new_rates = {
            "cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "500.00", "sellRate": "507.00"}]
        }

        with patch.object(settings, "get_setting", side_effect=lambda k: {
            "alert_threshold": 1.0,
            "rate_types": ["cash"],
            "tracked_currencies": ["USD"],
        }[k]):
            alerts = detect_changes(old_rates, new_rates)

        assert len(alerts) >= 1
        assert "USD/KZT" in alerts[0]

    def test_detect_small_change_ignored(self):
        """Test that small changes below threshold are ignored."""
        old_rates = {
            "cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "492.00", "sellRate": "499.00"}]
        }
        new_rates = {
            "cash": [{"buyCode": "USD", "sellCode": "KZT", "buyRate": "492.50", "sellRate": "499.50"}]
        }

        with patch.object(settings, "get_setting", side_effect=lambda k: {
            "alert_threshold": 1.0,  # 1% threshold
            "rate_types": ["cash"],
            "tracked_currencies": ["USD"],
        }[k]):
            alerts = detect_changes(old_rates, new_rates)

        assert len(alerts) == 0


# ============== Test Telegram Functions ==============

class TestTelegramFunctions:
    @patch("main.requests.post")
    @patch("main.TELEGRAM_BOT_TOKEN", "test_token")
    @patch("main.TELEGRAM_CHAT_ID", "123456")
    def test_send_telegram_message_success(self, mock_post):
        """Test successful Telegram message send."""
        mock_response = MagicMock()
        mock_response.json.return_value = {"ok": True, "result": {"message_id": 123}}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = send_telegram_message("Test message")

        assert result["ok"] == True
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[1]["json"]["text"] == "Test message"
        assert call_args[1]["json"]["parse_mode"] == "Markdown"

    @patch("main.TELEGRAM_BOT_TOKEN", None)
    @patch("main.TELEGRAM_CHAT_ID", "123456")
    def test_send_telegram_message_no_token(self):
        """Test error when token is missing."""
        with pytest.raises(ValueError, match="credentials"):
            send_telegram_message("Test")

    @patch("main.requests.post")
    @patch("main.TELEGRAM_BOT_TOKEN", "test_token")
    @patch("main.TELEGRAM_CHAT_ID", "123456")
    def test_send_telegram_message_api_error(self, mock_post):
        """Test handling of API errors."""
        mock_post.side_effect = Exception("API Error")

        with pytest.raises(Exception, match="API Error"):
            send_telegram_message("Test")


# ============== Test Formatting ==============

class TestFormatting:
    def test_format_rates(self):
        """Test rate formatting."""
        with patch.object(settings, "get_setting", side_effect=lambda k: {
            "rate_types": ["cash"],
            "tracked_currencies": ["USD", "EUR"],
        }[k]):
            result = format_rates(SAMPLE_API_RESPONSE)

        assert "Bank FFin Exchange Rates" in result
        assert "USD/KZT" in result
        assert "492.00" in result
        assert "Cash" in result

    def test_format_rates_empty_data(self):
        """Test formatting with empty data."""
        empty_response = {"data": {}}

        with patch.object(settings, "get_setting", side_effect=lambda k: {
            "rate_types": ["cash"],
            "tracked_currencies": ["USD"],
        }[k]):
            result = format_rates(empty_response)

        assert "Bank FFin Exchange Rates" in result


# ============== Test Bot Commands ==============

class TestBotCommands:
    @pytest.mark.asyncio
    async def test_cmd_start(self):
        """Test /start command."""
        from main import cmd_start

        update = MagicMock()
        update.message.reply_text = AsyncMock()
        context = MagicMock()

        await cmd_start(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Welcome" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_cmd_settings(self):
        """Test /settings command."""
        from main import cmd_settings

        update = MagicMock()
        update.message.reply_text = AsyncMock()
        context = MagicMock()

        with patch.object(settings, "load_settings", return_value={"tracked_currencies": ["USD"], "rate_types": ["cash"], "schedule_hours": [9], "alert_threshold": 1.0}):
            await cmd_settings(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Settings" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_cmd_rates(self):
        """Test /rates command."""
        from main import cmd_rates

        update = MagicMock()
        update.message.reply_text = AsyncMock()
        context = MagicMock()

        with patch("main.fetch_rates", return_value=SAMPLE_API_RESPONSE):
            with patch("main.save_cached_rates"):
                await cmd_rates(update, context)

        assert update.message.reply_text.call_count == 2  # "Fetching..." + rates

    @pytest.mark.asyncio
    async def test_settings_callback_currencies(self):
        """Test settings callback for currency toggle."""
        from main import settings_callback

        update = MagicMock()
        query = MagicMock()
        query.data = "toggle_curr_USD"
        query.answer = AsyncMock()
        query.message.edit_reply_markup = AsyncMock()
        update.callback_query = query
        context = MagicMock()

        with patch.object(settings, "get_setting", return_value=["EUR", "RUB"]):
            with patch.object(settings, "update_setting") as mock_update:
                await settings_callback(update, context)
                mock_update.assert_called_once()

    @pytest.mark.asyncio
    async def test_settings_callback_threshold(self):
        """Test settings callback for threshold selection."""
        from main import settings_callback

        update = MagicMock()
        query = MagicMock()
        query.data = "threshold_2"
        query.answer = AsyncMock()
        query.message.edit_text = AsyncMock()
        update.callback_query = query
        context = MagicMock()

        with patch.object(settings, "update_setting") as mock_update:
            with patch.object(settings, "get_setting", return_value=["USD"]):
                with patch.object(settings, "load_settings", return_value={"tracked_currencies": ["USD"], "rate_types": ["cash"], "schedule_hours": [9], "alert_threshold": 1.0}):
                    await settings_callback(update, context)
                    mock_update.assert_called_once_with("alert_threshold", 2.0)

    @pytest.mark.asyncio
    async def test_settings_callback_back(self):
        """Test settings callback for back button."""
        from main import settings_callback

        update = MagicMock()
        query = MagicMock()
        query.data = "back_to_settings"
        query.answer = AsyncMock()
        query.message.edit_text = AsyncMock()
        update.callback_query = query
        context = MagicMock()

        with patch.object(settings, "load_settings", return_value={"tracked_currencies": ["USD"], "rate_types": ["cash"], "schedule_hours": [9], "alert_threshold": 1.0}):
            await settings_callback(update, context)
            query.message.edit_text.assert_called_once()


# ============== Run Tests ==============

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
