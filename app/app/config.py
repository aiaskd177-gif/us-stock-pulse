from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = DATA_DIR / "settings.json"
SEEN_ALERTS_FILE = DATA_DIR / "seen_alerts.json"

load_dotenv(BASE_DIR / ".env")


class NotificationSettings(BaseModel):
    enabled: bool = False
    channel: str = "discord"  # discord | telegram | slack
    discord_webhook_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    slack_webhook_url: str = ""
    alert_news: bool = True
    alert_sns: bool = True
    alert_analyst: bool = True
    interval_minutes: int = 30
    subscribed_symbols: list[str] = Field(default_factory=lambda: ["NVDA", "TSLA", "AAPL"])


class AppSettings(BaseModel):
    watchlist: list[str] = Field(default_factory=lambda: ["NVDA", "TSLA", "AAPL", "MSFT", "PLTR"])
    gemini_api_key: str = ""
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)


def _parse_csv_env(name: str) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return []
    return [s.strip().upper() for s in raw.split(",") if s.strip()]


def load_settings() -> AppSettings:
    if SETTINGS_FILE.exists():
        try:
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            settings = AppSettings.model_validate(raw)
        except Exception:
            settings = AppSettings()
    else:
        settings = AppSettings()
        env_watchlist = _parse_csv_env("WATCHLIST")
        if env_watchlist:
            settings.watchlist = env_watchlist
            settings.notifications.subscribed_symbols = env_watchlist

    # Allow .env / Cloud environment variables (e.g., Render) to supply defaults safely
    if not settings.gemini_api_key and os.getenv("GEMINI_API_KEY"):
        settings.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()

    notif = settings.notifications
    if not notif.discord_webhook_url and os.getenv("DISCORD_WEBHOOK_URL"):
        notif.discord_webhook_url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if not notif.telegram_bot_token and os.getenv("TELEGRAM_BOT_TOKEN"):
        notif.telegram_bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not notif.telegram_chat_id and os.getenv("TELEGRAM_CHAT_ID"):
        notif.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not notif.slack_webhook_url and os.getenv("SLACK_WEBHOOK_URL"):
        notif.slack_webhook_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()

    env_channel = os.getenv("ALERT_CHANNEL", "").strip().lower()
    if env_channel in ("discord", "telegram", "slack") and not SETTINGS_FILE.exists():
        notif.channel = env_channel
    elif not SETTINGS_FILE.exists():
        if notif.discord_webhook_url:
            notif.channel = "discord"
        elif notif.telegram_bot_token and notif.telegram_chat_id:
            notif.channel = "telegram"
        elif notif.slack_webhook_url:
            notif.channel = "slack"

    if not SETTINGS_FILE.exists() and os.getenv("ALERT_ENABLED", "").strip().lower() in ("1", "true", "yes"):
        notif.enabled = True

    return settings


def save_settings(settings: AppSettings) -> AppSettings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(settings.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return settings


def load_seen_alerts() -> dict[str, list[str]]:
    if SEEN_ALERTS_FILE.exists():
        try:
            data: Any = json.loads(SEEN_ALERTS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_seen_alerts(seen: dict[str, list[str]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # Keep at most 200 seen IDs per symbol so file never grows unbounded
    trimmed = {sym: ids[-200:] for sym, ids in seen.items()}
    SEEN_ALERTS_FILE.write_text(
        json.dumps(trimmed, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
