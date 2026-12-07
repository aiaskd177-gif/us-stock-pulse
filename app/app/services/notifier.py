from __future__ import annotations

from typing import Any

import httpx

from app.config import NotificationSettings

CATEGORY_META = {
    "news": ("📰 최신 뉴스", 0x3B82F6),
    "sns": ("💬 X·SNS 루머/여론", 0xA855F7),
    "analyst": ("📊 애널리스트 평가 변경", 0x10B981),
}


def _validate_channel_config(cfg: NotificationSettings) -> tuple[bool, str]:
    ch = (cfg.channel or "discord").lower()
    if ch == "discord":
        url = cfg.discord_webhook_url.strip()
        if not url.startswith(("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")):
            return False, "유효한 Discord Webhook URL을 입력해 주세요. (https://discord.com/api/webhooks/...)"
        return True, ""
    if ch == "telegram":
        if not cfg.telegram_bot_token.strip() or not cfg.telegram_chat_id.strip():
            return False, "Telegram Bot Token과 Chat ID를 모두 입력해 주세요."
        return True, ""
    if ch == "slack":
        url = cfg.slack_webhook_url.strip()
        if not url.startswith("https://hooks.slack.com/services/"):
            return False, "유효한 Slack Incoming Webhook URL을 입력해 주세요. (https://hooks.slack.com/services/...)"
        return True, ""
    return False, f"지원하지 않는 알림 채널입니다: {ch}"


async def _send_discord(webhook_url: str, title: str, description: str, fields: list[dict[str, Any]], color: int = 0x38BDF8) -> tuple[bool, str]:
    embed: dict[str, Any] = {
        "title": title[:250],
        "description": description[:3800],
        "color": color,
        "fields": fields[:8],
        "footer": {"text": "US Stock Pulse · 무료 미국주식 AI 요약 알리미"},
    }
    payload = {
        "username": "US Stock Pulse",
        "embeds": [embed],
    }
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(webhook_url.strip(), json=payload)
        if resp.status_code in (200, 204):
            return True, "Discord로 알림을 성공적으로 보냈습니다!"
        return False, f"Discord 전송 실패 (HTTP {resp.status_code}): {resp.text[:160]}"


async def _send_telegram(bot_token: str, chat_id: str, html_text: str) -> tuple[bool, str]:
    url = f"https://api.telegram.org/bot{bot_token.strip()}/sendMessage"
    payload = {
        "chat_id": chat_id.strip(),
        "text": html_text[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code == 200 and resp.json().get("ok"):
            return True, "Telegram으로 알림을 성공적으로 보냈습니다!"
        return False, f"Telegram 전송 실패 (HTTP {resp.status_code}): {resp.text[:160]}"


async def _send_slack(webhook_url: str, text_mrkdwn: str) -> tuple[bool, str]:
    payload = {"text": text_mrkdwn[:3900]}
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(webhook_url.strip(), json=payload)
        if resp.status_code == 200:
            return True, "Slack으로 알림을 성공적으로 보냈습니다!"
        return False, f"Slack 전송 실패 (HTTP {resp.status_code}): {resp.text[:160]}"


def _escape_tg_html(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


async def send_briefing_notification(
    cfg: NotificationSettings,
    bundle: dict[str, Any],
    is_test: bool = False,
) -> tuple[bool, str]:
    ok, err = _validate_channel_config(cfg)
    if not ok:
        return False, err

    quote = bundle["quote"]
    symbol = bundle["symbol"]
    price = quote.get("price")
    pct = quote.get("change_pct")
    price_line = f"${price:,.2f} ({pct:+.2f}%)" if price is not None and pct is not None else "시세 확인 중"
    briefing = bundle.get("ai_briefing", {})
    overall = briefing.get("overall_summary", "")

    pick_items: list[dict[str, Any]] = []
    if cfg.alert_analyst and bundle.get("analyst"):
        pick_items.extend(bundle["analyst"][:2])
    if cfg.alert_news and bundle.get("news"):
        pick_items.extend(bundle["news"][:2])
    if cfg.alert_sns and bundle.get("sns"):
        pick_items.extend(bundle["sns"][:2])
    if not pick_items:
        pick_items = (bundle.get("news") or [])[:2]

    prefix = "[테스트 알림] " if is_test else ""
    header_title = f"{prefix}📈 {symbol} ({quote.get('kr_name') or quote.get('name', symbol)}) · {price_line}"

    ch = cfg.channel.lower()
    if ch == "discord":
        fields = []
        for it in pick_items[:6]:
            cat_label, _ = CATEGORY_META.get(it.get("category", "news"), ("📌 소식", 0x38BDF8))
            ko_summary = (it.get("ko_summary") or it.get("ko_title") or "")[:240]
            url = it.get("url") or quote.get("yahoo_url")
            fields.append(
                {
                    "name": f"{cat_label} · {it.get('ko_title', '')[:90]}",
                    "value": f"{ko_summary}\n🔗 [원문 보기]({url})",
                    "inline": False,
                }
            )
        color = 0x10B981 if (pct or 0) >= 0 else 0xEF4444
        return await _send_discord(cfg.discord_webhook_url, header_title, overall, fields, color=color)

    if ch == "telegram":
        lines = [
            f"<b>{_escape_tg_html(header_title)}</b>",
            "",
            _escape_tg_html(overall),
            "",
        ]
        for it in pick_items[:6]:
            cat_label, _ = CATEGORY_META.get(it.get("category", "news"), ("📌 소식", 0x38BDF8))
            lines.append(f"<b>{cat_label}</b> · {_escape_tg_html(it.get('ko_title', ''))}")
            lines.append(_escape_tg_html((it.get("ko_summary") or "")[:220]))
            lines.append(f'🔗 <a href="{it.get("url") or quote.get("yahoo_url")}">원문 보기</a>')
            lines.append("")
        return await _send_telegram(cfg.telegram_bot_token, cfg.telegram_chat_id, "\n".join(lines))

    # Slack
    lines = [f"*{header_title}*", overall, ""]
    for it in pick_items[:6]:
        cat_label, _ = CATEGORY_META.get(it.get("category", "news"), ("📌 소식", 0x38BDF8))
        url = it.get("url") or quote.get("yahoo_url")
        lines.append(f"*{cat_label}* · {it.get('ko_title', '')}")
        lines.append(f"> {(it.get('ko_summary') or '')[:220]}")
        lines.append(f"🔗 <{url}|원문 보기>")
        lines.append("")
    return await _send_slack(cfg.slack_webhook_url, "\n".join(lines))


async def send_new_items_notification(
    cfg: NotificationSettings,
    symbol: str,
    quote: dict[str, Any],
    new_items: list[dict[str, Any]],
) -> tuple[bool, str]:
    ok, err = _validate_channel_config(cfg)
    if not ok or not new_items:
        return False, err

    price = quote.get("price")
    pct = quote.get("change_pct")
    price_line = f"${price:,.2f} ({pct:+.2f}%)" if price is not None and pct is not None else ""
    header_title = f"🔔 {symbol} 새 소식 {len(new_items)}건 · {price_line}"

    ch = cfg.channel.lower()
    if ch == "discord":
        fields = []
        for it in new_items[:6]:
            cat_label, _ = CATEGORY_META.get(it.get("category", "news"), ("📌 소식", 0x38BDF8))
            url = it.get("url") or quote.get("yahoo_url")
            fields.append(
                {
                    "name": f"{cat_label} · {it.get('ko_title', '')[:90]}",
                    "value": f"{(it.get('ko_summary') or '')[:240]}\n🔗 [원문 보기]({url})",
                    "inline": False,
                }
            )
        return await _send_discord(cfg.discord_webhook_url, header_title, f"{symbol}의 새로운 업데이트가 감지되었습니다.", fields)

    if ch == "telegram":
        lines = [f"<b>{_escape_tg_html(header_title)}</b>", ""]
        for it in new_items[:6]:
            cat_label, _ = CATEGORY_META.get(it.get("category", "news"), ("📌 소식", 0x38BDF8))
            lines.append(f"<b>{cat_label}</b> · {_escape_tg_html(it.get('ko_title', ''))}")
            lines.append(_escape_tg_html((it.get("ko_summary") or "")[:220]))
            lines.append(f'🔗 <a href="{it.get("url") or quote.get("yahoo_url")}">원문 보기</a>')
            lines.append("")
        return await _send_telegram(cfg.telegram_bot_token, cfg.telegram_chat_id, "\n".join(lines))

    lines = [f"*{header_title}*", ""]
    for it in new_items[:6]:
        cat_label, _ = CATEGORY_META.get(it.get("category", "news"), ("📌 소식", 0x38BDF8))
        url = it.get("url") or quote.get("yahoo_url")
        lines.append(f"*{cat_label}* · {it.get('ko_title', '')}")
        lines.append(f"> {(it.get('ko_summary') or '')[:220]}")
        lines.append(f"🔗 <{url}|원문 보기>")
        lines.append("")
    return await _send_slack(cfg.slack_webhook_url, "\n".join(lines))
