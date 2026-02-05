import json
import os

# Use /app/data in Docker, current directory otherwise
DATA_DIR = os.environ.get("DATA_DIR", "/app/data" if os.path.exists("/app/data") else ".")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

DEFAULT_SETTINGS = {
    "tracked_currencies": ["USD", "EUR", "RUB"],
    "rate_types": ["cash", "non_cash"],
    "alert_threshold": 1.0,
    "schedule_times": ["09:00", "13:00", "18:00"],  # HH:MM format
    "schedule_enabled": True,
}


def load_settings():
    """Load settings from file or return defaults."""
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r") as f:
            saved = json.load(f)
            return {**DEFAULT_SETTINGS, **saved}
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    """Save settings to file."""
    settings_dir = os.path.dirname(SETTINGS_FILE)
    if settings_dir:
        os.makedirs(settings_dir, exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)


def get_setting(key):
    """Get a single setting value."""
    settings = load_settings()
    return settings.get(key, DEFAULT_SETTINGS.get(key))


def update_setting(key, value):
    """Update a single setting."""
    settings = load_settings()
    settings[key] = value
    save_settings(settings)
    return settings
