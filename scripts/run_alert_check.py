from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import NotificationSettings
from app.services.ai_summarizer import enrich_bundle_with_korean_ai
from app.services.notifier import send_briefing_notification
from app.services.stock_fetcher import fetch_stock_bundle


def build_notification_settings() -> NotificationSettings | None:
    discord_url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    slack_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()

    channel = os.getenv("ALERT_CHANNEL", "").strip().lower()
    if channel not in ("discord", "telegram", "slack"):
        if discord_url:
            channel = "discord"
        elif tg_token and tg_chat:
            channel = "telegram"
        elif slack_url:
            channel = "slack"
        else:
            return None

    return NotificationSettings(
        enabled=True,
        channel=channel,
        discord_webhook_url=discord_url,
        telegram_bot_token=tg_token,
        telegram_chat_id=tg_chat,
        slack_webhook_url=slack_url,
        alert_news=True,
        alert_sns=True,
        alert_analyst=True,
    )


async def main() -> None:
    cfg = build_notification_settings()
    if not cfg:
        print("알림 웹후크/토큰 Secret이 아직 설정되지 않아 알림 발송을 건너뜁니다.")
        print("GitHub 저장소 Settings > Secrets > Actions에서 DISCORD_WEBHOOK_URL 등을 추가해 주세요.")
        return

    raw_symbols = os.getenv("WATCHLIST", "NVDA,TSLA,AAPL").strip()
    symbols = [s.strip().upper() for s in raw_symbols.split(",") if s.strip()][:8]
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    print(f"알림 채널: {cfg.channel} / 대상 종목: {', '.join(symbols)}")
    for sym in symbols:
        try:
            raw = await fetch_stock_bundle(sym, force_refresh=True)
            enriched = await enrich_bundle_with_korean_ai(raw, gemini_key)
            ok, msg = await send_briefing_notification(cfg, enriched, is_test=False)
            print(f"[{sym}] {'OK' if ok else 'FAIL'}: {msg}")
        except Exception as exc:
            print(f"[{sym}] ERROR: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
