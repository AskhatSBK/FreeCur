import json
import os
import logging
import requests
from datetime import datetime
from dotenv import load_dotenv

from telegram import Update, BotCommand, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

import settings

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
API_URL = "https://bankffin.kz/api/exchange-rates/getRates"

# Conversation states
WAITING_TIME_INPUT = 1

# Available currencies from API
AVAILABLE_CURRENCIES = ["USD", "EUR", "RUB", "CNY", "AED", "TRY", "TJS", "UZS"]

# Use /app/data in Docker, current directory otherwise
DATA_DIR = os.environ.get("DATA_DIR", "/app/data" if os.path.exists("/app/data") else ".")
RATES_CACHE_FILE = os.path.join(DATA_DIR, "last_rates.json")


# ============== API Functions ==============

def fetch_rates():
    """Fetch exchange rates from Bank FFin API."""
    response = requests.get(API_URL, timeout=10)
    response.raise_for_status()
    return response.json()


def load_cached_rates():
    """Load previously cached rates."""
    if os.path.exists(RATES_CACHE_FILE):
        with open(RATES_CACHE_FILE, "r") as f:
            return json.load(f)
    return {}


def save_cached_rates(rates):
    """Save rates to cache."""
    cache_dir = os.path.dirname(RATES_CACHE_FILE)
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
    with open(RATES_CACHE_FILE, "w") as f:
        json.dump(rates, f)


def filter_rates(rates_list):
    """Filter rates to only include tracked currencies."""
    tracked = settings.get_setting("tracked_currencies")
    if not tracked:
        return rates_list
    return [r for r in rates_list if r.get("buyCode") in tracked]


def detect_changes(old_rates, new_rates):
    """Detect significant rate changes."""
    alerts = []
    threshold = settings.get_setting("alert_threshold")
    rate_types = settings.get_setting("rate_types")

    for rate_type in rate_types:
        old_type_rates = {f"{r['buyCode']}/{r['sellCode']}": r for r in old_rates.get(rate_type, [])}
        new_type_rates = new_rates.get(rate_type, [])

        for rate in filter_rates(new_type_rates):
            key = f"{rate['buyCode']}/{rate['sellCode']}"
            if key not in old_type_rates:
                continue

            old_rate = old_type_rates[key]

            try:
                old_buy = float(old_rate.get("buyRate", 0))
                new_buy = float(rate.get("buyRate", 0))
                if old_buy > 0:
                    change_pct = (new_buy - old_buy) / old_buy * 100
                    if abs(change_pct) >= threshold:
                        direction = "📈" if new_buy > old_buy else "📉"
                        alerts.append(f"{direction} *{key}* buy: {old_buy} → {new_buy} ({change_pct:+.2f}%)")
            except (ValueError, TypeError):
                pass

            try:
                old_sell = float(old_rate.get("sellRate", 0))
                new_sell = float(rate.get("sellRate", 0))
                if old_sell > 0:
                    change_pct = (new_sell - old_sell) / old_sell * 100
                    if abs(change_pct) >= threshold:
                        direction = "📈" if new_sell > old_sell else "📉"
                        alerts.append(f"{direction} *{key}* sell: {old_sell} → {new_sell} ({change_pct:+.2f}%)")
            except (ValueError, TypeError):
                pass

    return alerts


def format_rates(data):
    """Format exchange rates into a readable message."""
    rates = data.get("data", {})
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rate_types = settings.get_setting("rate_types")

    lines = ["💱 *Bank FFin Exchange Rates*", f"🕐 {now}\n"]

    type_labels = {"cash": "💵 Cash", "non_cash": "🏦 Non-Cash", "mobile": "📱 Mobile"}

    for rate_type in rate_types:
        rate_list = rates.get(rate_type, [])
        filtered = filter_rates(rate_list)

        if filtered:
            lines.append(f"*{type_labels.get(rate_type, rate_type)}:*")
            for rate in filtered:
                buy_code = rate.get("buyCode", "")
                sell_code = rate.get("sellCode", "")
                buy_rate = rate.get("buyRate", "")
                sell_rate = rate.get("sellRate", "")
                lines.append(f"  {buy_code}/{sell_code}: Buy {buy_rate} | Sell {sell_rate}")
            lines.append("")

    return "\n".join(lines)


def send_telegram_message(text):
    """Send message via Telegram bot (sync version for testing)."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise ValueError("Telegram credentials not set")

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "Markdown"
    }
    response = requests.post(url, json=payload, timeout=10)
    response.raise_for_status()
    return response.json()


# ============== Bot Commands ==============

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    keyboard = [
        [InlineKeyboardButton("📊 Get Rates", callback_data="get_rates")],
        [InlineKeyboardButton("⚙️ Settings", callback_data="open_settings")],
    ]

    await update.message.reply_text(
        "👋 *Welcome to Bank FFin Currency Bot!*\n\n"
        "I'll send you exchange rate updates and alerts.\n\n"
        "*Commands:*\n"
        "/rates - Get current rates\n"
        "/settings - Open settings menu\n"
        "/help - Show this message",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    await cmd_start(update, context)


async def cmd_rates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /rates command - fetch and send current rates."""
    await update.message.reply_text("⏳ Fetching rates...")

    try:
        data = fetch_rates()
        if not data.get("success"):
            await update.message.reply_text("❌ Failed to fetch rates")
            return

        message = format_rates(data)
        await update.message.reply_text(message, parse_mode="Markdown")

        # Update cache
        save_cached_rates(data.get("data", {}))
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


def get_settings_keyboard():
    """Generate settings menu keyboard."""
    s = settings.load_settings()

    currencies = ", ".join(s.get("tracked_currencies", []))
    rate_types = ", ".join(s.get("rate_types", []))
    times = s.get("schedule_times", [])
    times_str = ", ".join(times) if times else "Not set"
    threshold = s.get("alert_threshold", 1.0)

    keyboard = [
        [InlineKeyboardButton(f"💵 Currencies: {currencies}", callback_data="set_currencies")],
        [InlineKeyboardButton(f"📊 Rate Types: {rate_types}", callback_data="set_types")],
        [InlineKeyboardButton(f"⚡ Alert Threshold: {threshold}%", callback_data="set_threshold")],
        [InlineKeyboardButton(f"🕐 Schedule: {times_str}", callback_data="set_schedule")],
        [InlineKeyboardButton("❌ Close", callback_data="close_settings")],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_settings_text():
    """Generate settings message text."""
    return "⚙️ *Settings*\n\nTap a button to change:"


async def show_schedule_menu(query):
    """Show the schedule times menu."""
    current_times = settings.get_setting("schedule_times")

    text = "🕐 *Schedule Times*\n\n"

    if current_times:
        text += "*Current times:*\n"
        for t in sorted(current_times):
            text += f"  • {t}\n"
        text += "\nTap a time to remove it:"
    else:
        text += "_No scheduled times set_\n"

    keyboard = []

    # Show current times with delete buttons
    if current_times:
        row = []
        for t in sorted(current_times):
            row.append(InlineKeyboardButton(f"❌ {t}", callback_data=f"delete_time_{t}"))
            if len(row) == 3:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)

    # Add new time button
    keyboard.append([InlineKeyboardButton("➕ Add Time", callback_data="add_new_time")])

    # Clear all button (only if there are times)
    if current_times:
        keyboard.append([InlineKeyboardButton("🗑 Clear All", callback_data="clear_all_times")])

    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")])

    await query.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /settings command - show interactive settings menu."""
    await update.message.reply_text(
        get_settings_text(),
        reply_markup=get_settings_keyboard(),
        parse_mode="Markdown"
    )


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle settings menu button presses."""
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "get_rates":
        await query.message.edit_text("⏳ Fetching rates...")
        try:
            api_data = fetch_rates()
            if api_data.get("success"):
                message = format_rates(api_data)
                save_cached_rates(api_data.get("data", {}))
                await query.message.edit_text(message, parse_mode="Markdown")
            else:
                await query.message.edit_text("❌ Failed to fetch rates")
        except Exception as e:
            await query.message.edit_text(f"❌ Error: {e}")
        return

    elif data == "open_settings":
        await query.message.edit_text(
            get_settings_text(),
            reply_markup=get_settings_keyboard(),
            parse_mode="Markdown"
        )
        return

    elif data == "close_settings":
        await query.message.delete()
        return ConversationHandler.END

    elif data == "set_currencies":
        # Show currency selection
        current = settings.get_setting("tracked_currencies")
        keyboard = []
        row = []
        for curr in AVAILABLE_CURRENCIES:
            icon = "✅" if curr in current else "⬜"
            row.append(InlineKeyboardButton(f"{icon} {curr}", callback_data=f"toggle_curr_{curr}"))
            if len(row) == 4:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")])

        await query.message.edit_text(
            "💵 *Select Currencies*\n\nTap to toggle:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("toggle_curr_"):
        curr = data.replace("toggle_curr_", "")
        current = settings.get_setting("tracked_currencies")

        if curr in current:
            current.remove(curr)
        else:
            current.append(curr)

        settings.update_setting("tracked_currencies", current)

        # Refresh keyboard
        keyboard = []
        row = []
        for c in AVAILABLE_CURRENCIES:
            icon = "✅" if c in current else "⬜"
            row.append(InlineKeyboardButton(f"{icon} {c}", callback_data=f"toggle_curr_{c}"))
            if len(row) == 4:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")])

        await query.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "set_types":
        current = settings.get_setting("rate_types")
        types = [("cash", "💵 Cash"), ("non_cash", "🏦 Non-Cash"), ("mobile", "📱 Mobile")]

        keyboard = []
        for type_id, type_name in types:
            icon = "✅" if type_id in current else "⬜"
            keyboard.append([InlineKeyboardButton(f"{icon} {type_name}", callback_data=f"toggle_type_{type_id}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")])

        await query.message.edit_text(
            "📊 *Select Rate Types*\n\nTap to toggle:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("toggle_type_"):
        type_id = data.replace("toggle_type_", "")
        current = settings.get_setting("rate_types")

        if type_id in current:
            if len(current) > 1:  # Keep at least one type
                current.remove(type_id)
        else:
            current.append(type_id)

        settings.update_setting("rate_types", current)

        types = [("cash", "💵 Cash"), ("non_cash", "🏦 Non-Cash"), ("mobile", "📱 Mobile")]
        keyboard = []
        for tid, tname in types:
            icon = "✅" if tid in current else "⬜"
            keyboard.append([InlineKeyboardButton(f"{icon} {tname}", callback_data=f"toggle_type_{tid}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")])

        await query.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "set_threshold":
        keyboard = [
            [
                InlineKeyboardButton("0.5%", callback_data="threshold_0.5"),
                InlineKeyboardButton("1%", callback_data="threshold_1"),
                InlineKeyboardButton("2%", callback_data="threshold_2"),
            ],
            [
                InlineKeyboardButton("3%", callback_data="threshold_3"),
                InlineKeyboardButton("5%", callback_data="threshold_5"),
                InlineKeyboardButton("10%", callback_data="threshold_10"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")],
        ]

        current = settings.get_setting("alert_threshold")
        await query.message.edit_text(
            f"⚡ *Alert Threshold*\n\nCurrent: {current}%\nSelect new threshold:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("threshold_"):
        value = float(data.replace("threshold_", ""))
        settings.update_setting("alert_threshold", value)

        await query.message.edit_text(
            get_settings_text(),
            reply_markup=get_settings_keyboard(),
            parse_mode="Markdown"
        )

    elif data == "set_schedule":
        await show_schedule_menu(query)

    elif data.startswith("delete_time_"):
        time_to_delete = data.replace("delete_time_", "")
        current = settings.get_setting("schedule_times")

        if time_to_delete in current:
            current.remove(time_to_delete)
            settings.update_setting("schedule_times", current)

        await show_schedule_menu(query)

    elif data == "clear_all_times":
        settings.update_setting("schedule_times", [])
        await show_schedule_menu(query)

    elif data == "add_new_time":
        context.user_data["waiting_for_time"] = True
        context.user_data["schedule_message_id"] = query.message.message_id

        keyboard = [[InlineKeyboardButton("⬅️ Cancel", callback_data="cancel_time_input")]]

        await query.message.edit_text(
            "🕐 *Add Schedule Time*\n\n"
            "Enter time in HH:MM format\n"
            "Example: `13:52` or `09:30`",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
        return WAITING_TIME_INPUT

    elif data == "cancel_time_input":
        context.user_data.pop("waiting_for_time", None)
        context.user_data.pop("schedule_message_id", None)
        await show_schedule_menu(query)

    elif data == "back_to_settings":
        await query.message.edit_text(
            get_settings_text(),
            reply_markup=get_settings_keyboard(),
            parse_mode="Markdown"
        )




async def handle_time_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle time input from user."""
    if not context.user_data.get("waiting_for_time"):
        return

    text = update.message.text.strip()

    # Validate time format HH:MM
    import re
    if not re.match(r'^([01]?[0-9]|2[0-3]):([0-5][0-9])$', text):
        await update.message.reply_text(
            "❌ Invalid format. Please enter time as HH:MM\n"
            "Example: `13:52` or `09:30`",
            parse_mode="Markdown"
        )
        return

    # Normalize time format (e.g., 9:30 -> 09:30)
    hours, minutes = text.split(":")
    normalized_time = f"{int(hours):02d}:{minutes}"

    # Add time to schedule
    current_times = settings.get_setting("schedule_times")
    if normalized_time not in current_times:
        current_times.append(normalized_time)
        current_times.sort()
        settings.update_setting("schedule_times", current_times)

    # Clear waiting state
    context.user_data.pop("waiting_for_time", None)
    message_id = context.user_data.pop("schedule_message_id", None)

    # Delete user's message
    await update.message.delete()

    # Update the schedule menu
    if message_id:
        current_times = settings.get_setting("schedule_times")
        text = "🕐 *Schedule Times*\n\n"
        text += f"✅ Added: {normalized_time}\n\n"

        if current_times:
            text += "*Current times:*\n"
            for t in sorted(current_times):
                text += f"  • {t}\n"
            text += "\nTap a time to remove it:"

        keyboard = []
        if current_times:
            row = []
            for t in sorted(current_times):
                row.append(InlineKeyboardButton(f"❌ {t}", callback_data=f"delete_time_{t}"))
                if len(row) == 3:
                    keyboard.append(row)
                    row = []
            if row:
                keyboard.append(row)

        keyboard.append([InlineKeyboardButton("➕ Add Time", callback_data="add_new_time")])
        if current_times:
            keyboard.append([InlineKeyboardButton("🗑 Clear All", callback_data="clear_all_times")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back_to_settings")])

        await context.bot.edit_message_text(
            chat_id=update.effective_chat.id,
            message_id=message_id,
            text=text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )


# ============== Scheduled Jobs ==============

async def scheduled_update(context: ContextTypes.DEFAULT_TYPE):
    """Send scheduled rate update."""
    logger.info("Running scheduled update...")

    try:
        data = fetch_rates()
        if not data.get("success"):
            return

        new_rates = data.get("data", {})
        old_rates = load_cached_rates()

        # Check for alerts
        if old_rates:
            alerts = detect_changes(old_rates, new_rates)
            if alerts:
                now = datetime.now().strftime("%Y-%m-%d %H:%M")
                alert_text = f"🚨 *Rate Change Alert!*\n🕐 {now}\n\n" + "\n".join(alerts)
                await context.bot.send_message(
                    chat_id=TELEGRAM_CHAT_ID,
                    text=alert_text,
                    parse_mode="Markdown"
                )

        # Send full update
        message = format_rates(data)
        await context.bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=message,
            parse_mode="Markdown"
        )

        save_cached_rates(new_rates)
    except Exception as e:
        logger.error(f"Scheduled update error: {e}")


async def check_rate_changes(context: ContextTypes.DEFAULT_TYPE):
    """Check for rate changes and send alerts."""
    logger.info("Checking for rate changes...")

    try:
        data = fetch_rates()
        if not data.get("success"):
            return

        new_rates = data.get("data", {})
        old_rates = load_cached_rates()

        if old_rates:
            alerts = detect_changes(old_rates, new_rates)
            if alerts:
                now = datetime.now().strftime("%Y-%m-%d %H:%M")
                alert_text = f"🚨 *Rate Change Alert!*\n🕐 {now}\n\n" + "\n".join(alerts)
                await context.bot.send_message(
                    chat_id=TELEGRAM_CHAT_ID,
                    text=alert_text,
                    parse_mode="Markdown"
                )

        save_cached_rates(new_rates)
    except Exception as e:
        logger.error(f"Rate check error: {e}")


async def post_init(application: Application):
    """Set up bot commands menu."""
    commands = [
        BotCommand("start", "Start the bot"),
        BotCommand("rates", "Get current exchange rates"),
        BotCommand("settings", "Open settings menu"),
        BotCommand("help", "Show help message"),
    ]
    await application.bot.set_my_commands(commands)


def main():
    if not TELEGRAM_BOT_TOKEN:
        print("Error: Set TELEGRAM_BOT_TOKEN in .env file")
        return

    print("Starting Currency Rate Bot...")

    # Build application
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).post_init(post_init).build()

    # Add command handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("rates", cmd_rates))
    app.add_handler(CommandHandler("settings", cmd_settings))

    # Add callback handler for inline keyboard buttons
    app.add_handler(CallbackQueryHandler(settings_callback))

    # Add message handler for time input
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_time_input))

    # Set up scheduled jobs
    if settings.get_setting("schedule_enabled") and TELEGRAM_CHAT_ID:
        job_queue = app.job_queue

        # Schedule full updates at specified times
        schedule_times = settings.get_setting("schedule_times")
        for time_str in schedule_times:
            job_queue.run_daily(
                scheduled_update,
                time=datetime.strptime(time_str, "%H:%M").time(),
                name=f"daily_update_{time_str}"
            )
        print(f"Scheduled updates at: {schedule_times}")

        # Check for rate changes every 30 minutes
        job_queue.run_repeating(check_rate_changes, interval=1800, first=60)
        print("Rate change check every 30 minutes")

    print("Bot is running. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
