# FreeCur - Bank FFin Currency Bot

Telegram bot that fetches exchange rates from Bank FFin and sends updates with rate change alerts.

## Features

- Real-time exchange rates (USD, EUR, RUB, etc.)
- Scheduled updates at configurable times
- Rate change alerts when threshold exceeded
- All settings configurable via Telegram commands
- Docker support with auto-restart

## Quick Start

### 1. Get Telegram Bot Token

1. Open [@BotFather](https://t.me/BotFather) in Telegram
2. Send `/newbot` and follow instructions
3. Copy the bot token

### 2. Get Your Chat ID

1. Send any message to your new bot
2. Open: `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
3. Find `"chat":{"id":123456789}` - that's your chat ID

### 3. Configure

Edit `.env` file:

```env
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_chat_id_here
```

### 4. Run

**With Docker (recommended):**

```bash
docker compose up -d --build
```

**Without Docker:**

```bash
pip install -r requirements.txt
python main.py
```

## Telegram Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome menu with quick actions |
| `/rates` | Get current exchange rates |
| `/settings` | Open interactive settings menu |
| `/help` | Show help |

## Settings Menu

The `/settings` command opens an interactive menu where you can:

- **💵 Currencies** - Toggle which currencies to track (tap to select/deselect)
- **📊 Rate Types** - Choose between Cash, Non-Cash, Mobile rates
- **⚡ Alert Threshold** - Set alert percentage (0.5% to 10%)
- **🕐 Schedule Hours** - Select hours for daily updates

All changes are saved instantly - no need to type commands!

## Docker Commands

```bash
# Start
docker compose up -d --build

# View logs
docker compose logs -f

# Stop
docker compose down

# Restart
docker compose restart
```

## Configuration

Default settings (changeable via Telegram):

| Setting | Default | Description |
|---------|---------|-------------|
| Currencies | USD, EUR, RUB | Tracked currencies |
| Rate types | cash, non_cash | Rate categories |
| Threshold | 1.0% | Alert on rate change |
| Hours | 9, 13, 18 | Scheduled update times |

## Project Structure

```
FreeCur/
├── .env                 # Credentials (edit this)
├── docker-compose.yml   # Docker config
├── Dockerfile
├── main.py              # Bot logic
├── settings.py          # Settings manager
├── requirements.txt
└── data/                # Persistent data
    ├── settings.json
    └── last_rates.json
```

## Timezone

Default timezone is `Asia/Almaty`. Change in `docker-compose.yml`:

```yaml
environment:
  - TZ=Your/Timezone
```
