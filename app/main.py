from __future__ import annotations

import asyncio
import contextlib
import socket
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import (
    NotificationSettings,
    load_seen_alerts,
    load_settings,
    save_seen_alerts,
    save_settings,
)
from app.services.ai_summarizer import (
    enrich_bundle_with_korean_ai,
    enrich_overview_with_focused_briefing,
)
from app.services.article_reader import fetch_and_translate_article
from app.services.notifier import send_briefing_notification, send_new_items_notification
from app.services.stock_fetcher import (
    fetch_live_quote,
    fetch_ohlcv_candles,
    fetch_stock_bundle,
    fetch_stock_overview,
    search_stocks,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class WatchlistUpdateRequest(BaseModel):
    symbol: str
    action: str = "add"  # add | remove


class AiSettingsRequest(BaseModel):
    gemini_api_key: str = ""


class TestNotificationRequest(BaseModel):
    symbol: str = "NVDA"
    settings: NotificationSettings


def _get_local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


async def _background_alert_loop() -> None:
    while True:
        settings = load_settings()
        interval_sec = max(5, settings.notifications.interval_minutes) * 60
        try:
            if settings.notifications.enabled and settings.notifications.subscribed_symbols:
                seen = load_seen_alerts()
                changed = False
                for sym in settings.notifications.subscribed_symbols[:10]:
                    try:
                        raw = await fetch_stock_bundle(sym, force_refresh=True)
                        enriched = await enrich_bundle_with_korean_ai(raw, settings.gemini_api_key)
                        candidates: list[dict[str, Any]] = []
                        if settings.notifications.alert_analyst:
                            candidates.extend(enriched["analyst"][:4])
                        if settings.notifications.alert_news:
                            candidates.extend(enriched["news"][:4])
                        if settings.notifications.alert_sns:
                            candidates.extend(enriched["sns"][:4])

                        prev_ids = set(seen.get(sym, []))
                        if not prev_ids:
                            # First baseline scan: record current items without spamming old ones
                            seen[sym] = [it["id"] for it in candidates]
                            changed = True
                            continue

                        new_items = [it for it in candidates if it["id"] not in prev_ids]
                        if new_items:
                            await send_new_items_notification(
                                settings.notifications,
                                sym,
                                enriched["quote"],
                                new_items,
                            )
                            seen[sym] = list(prev_ids | {it["id"] for it in new_items})
                            changed = True
                    except Exception:
                        continue
                if changed:
                    save_seen_alerts(seen)
        except Exception:
            pass
        await asyncio.sleep(interval_sec)


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_background_alert_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="US Stock Pulse", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.json")
async def manifest() -> FileResponse:
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/server-info")
async def server_info() -> dict[str, Any]:
    local_ip = _get_local_ip()
    return {
        "local_ip": local_ip,
        "mobile_url_hint": f"http://{local_ip}:8000",
    }


@app.get("/api/search")
async def api_search(q: str = Query(default="", max_length=60)) -> dict[str, Any]:
    results = await search_stocks(q)
    return {"results": results}


@app.get("/api/chart/{symbol}")
async def api_chart(symbol: str, tf: str = Query(default="1d")) -> dict[str, Any]:
    try:
        return await fetch_ohlcv_candles(symbol, tf=tf)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"차트 데이터를 불러오지 못했습니다: {exc}") from exc


@app.get("/api/quote/{symbol}")
async def api_live_quote(symbol: str) -> dict[str, Any]:
    try:
        return await fetch_live_quote(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"실시간 시세 조회 실패: {exc}") from exc


@app.get("/api/stock/{symbol}/overview")
async def api_stock_overview(symbol: str, refresh: bool = False) -> dict[str, Any]:
    settings = load_settings()
    try:
        overview = await fetch_stock_overview(symbol, force_refresh=refresh)
        return await enrich_overview_with_focused_briefing(overview, settings.gemini_api_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"종목 요약을 불러오지 못했습니다: {exc}") from exc


@app.get("/api/stock/{symbol}/feed")
async def api_stock_feed(symbol: str, refresh: bool = False) -> dict[str, Any]:
    settings = load_settings()
    try:
        raw = await fetch_stock_bundle(symbol, force_refresh=refresh)
        enriched = await enrich_bundle_with_korean_ai(raw, settings.gemini_api_key)
        return {
            "symbol": enriched["symbol"],
            "fetched_at": enriched["fetched_at"],
            "quote": enriched["quote"],
            "sources_status": enriched["sources_status"],
            "news": enriched["news"],
            "sns": enriched["sns"],
            "analyst": enriched["analyst"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"뉴스·루머 피드를 불러오지 못했습니다: {exc}") from exc


@app.get("/api/article")
async def api_read_article(
    url: str = Query(..., min_length=5),
    title: str = Query(default=""),
    source: str = Query(default=""),
    fallback_summary: str = Query(default=""),
) -> dict[str, Any]:
    settings = load_settings()
    try:
        return await fetch_and_translate_article(
            url=url,
            title=title,
            source=source,
            fallback_summary=fallback_summary,
            gemini_api_key=settings.gemini_api_key,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"기사를 불러오지 못했습니다: {exc}") from exc


@app.get("/api/stock/{symbol}")
async def api_stock(symbol: str, refresh: bool = False) -> dict[str, Any]:
    settings = load_settings()
    try:
        raw = await fetch_stock_bundle(symbol, force_refresh=refresh)
        enriched = await enrich_bundle_with_korean_ai(raw, settings.gemini_api_key)
        return enriched
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"데이터를 불러오지 못했습니다: {exc}") from exc


@app.get("/api/settings")
async def api_get_settings() -> dict[str, Any]:
    settings = load_settings()
    data = settings.model_dump()
    data["has_gemini_key"] = bool(settings.gemini_api_key.strip())
    # Mask raw key on GET for safety while showing status
    if settings.gemini_api_key.strip():
        k = settings.gemini_api_key.strip()
        data["gemini_api_key_masked"] = f"{k[:6]}...{k[-4:]}" if len(k) > 10 else "설정됨"
    else:
        data["gemini_api_key_masked"] = ""
    data.pop("gemini_api_key", None)
    return data


@app.post("/api/settings/watchlist")
async def api_update_watchlist(req: WatchlistUpdateRequest) -> dict[str, Any]:
    settings = load_settings()
    sym = req.symbol.upper().strip()
    if not sym:
        raise HTTPException(status_code=400, detail="티커 심볼이 필요합니다.")
    if req.action == "add":
        if sym not in settings.watchlist:
            settings.watchlist.insert(0, sym)
        if sym not in settings.notifications.subscribed_symbols:
            settings.notifications.subscribed_symbols.append(sym)
    elif req.action == "remove":
        settings.watchlist = [s for s in settings.watchlist if s != sym]
        settings.notifications.subscribed_symbols = [
            s for s in settings.notifications.subscribed_symbols if s != sym
        ]
    save_settings(settings)
    return {"watchlist": settings.watchlist, "subscribed_symbols": settings.notifications.subscribed_symbols}


@app.post("/api/settings/ai")
async def api_update_ai(req: AiSettingsRequest) -> dict[str, Any]:
    settings = load_settings()
    settings.gemini_api_key = req.gemini_api_key.strip()
    save_settings(settings)
    return {
        "ok": True,
        "has_gemini_key": bool(settings.gemini_api_key),
    }


@app.post("/api/settings/notifications")
async def api_update_notifications(req: NotificationSettings) -> dict[str, Any]:
    settings = load_settings()
    settings.notifications = req
    save_settings(settings)
    return {"ok": True, "notifications": settings.notifications.model_dump()}


@app.post("/api/notifications/test")
async def api_test_notification(req: TestNotificationRequest) -> dict[str, Any]:
    settings = load_settings()
    raw = await fetch_stock_bundle(req.symbol, force_refresh=False)
    enriched = await enrich_bundle_with_korean_ai(raw, settings.gemini_api_key)
    ok, msg = await send_briefing_notification(req.settings, enriched, is_test=True)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/notifications/send-briefing/{symbol}")
async def api_send_briefing(symbol: str) -> dict[str, Any]:
    settings = load_settings()
    raw = await fetch_stock_bundle(symbol, force_refresh=False)
    enriched = await enrich_bundle_with_korean_ai(raw, settings.gemini_api_key)
    ok, msg = await send_briefing_notification(settings.notifications, enriched, is_test=False)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}
