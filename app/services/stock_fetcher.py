from __future__ import annotations

import asyncio
import hashlib
import html
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import feedparser
import httpx
import yfinance as yf
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

POPULAR_STOCKS: list[dict[str, str]] = [
    {"symbol": "NVDA", "name": "NVIDIA Corporation", "kr": "엔비디아", "exchange": "NASDAQ"},
    {"symbol": "TSLA", "name": "Tesla, Inc.", "kr": "테슬라", "exchange": "NASDAQ"},
    {"symbol": "AAPL", "name": "Apple Inc.", "kr": "애플", "exchange": "NASDAQ"},
    {"symbol": "MSFT", "name": "Microsoft Corporation", "kr": "마이크로소프트 마소", "exchange": "NASDAQ"},
    {"symbol": "AMZN", "name": "Amazon.com, Inc.", "kr": "아마존", "exchange": "NASDAQ"},
    {"symbol": "GOOGL", "name": "Alphabet Inc.", "kr": "구글 알파벳", "exchange": "NASDAQ"},
    {"symbol": "META", "name": "Meta Platforms, Inc.", "kr": "메타 페이스북", "exchange": "NASDAQ"},
    {"symbol": "PLTR", "name": "Palantir Technologies Inc.", "kr": "팔란티어", "exchange": "NASDAQ"},
    {"symbol": "AMD", "name": "Advanced Micro Devices, Inc.", "kr": "AMD 에이엠디", "exchange": "NASDAQ"},
    {"symbol": "AVGO", "name": "Broadcom Inc.", "kr": "브로드컴", "exchange": "NASDAQ"},
    {"symbol": "NFLX", "name": "Netflix, Inc.", "kr": "넷플릭스", "exchange": "NASDAQ"},
    {"symbol": "COIN", "name": "Coinbase Global, Inc.", "kr": "코인베이스", "exchange": "NASDAQ"},
    {"symbol": "IONQ", "name": "IonQ, Inc.", "kr": "아이온큐 양자", "exchange": "NYSE"},
    {"symbol": "SOFI", "name": "SoFi Technologies, Inc.", "kr": "소파이", "exchange": "NASDAQ"},
    {"symbol": "MSTR", "name": "Strategy Inc.", "kr": "마이크로스트래티지 스트래티지", "exchange": "NASDAQ"},
    {"symbol": "TSM", "name": "Taiwan Semiconductor Manufacturing", "kr": "TSMC 대만반도체", "exchange": "NYSE"},
    {"symbol": "LLY", "name": "Eli Lilly and Company", "kr": "일라이릴리 릴리", "exchange": "NYSE"},
    {"symbol": "COST", "name": "Costco Wholesale Corporation", "kr": "코스트코", "exchange": "NASDAQ"},
    {"symbol": "INTC", "name": "Intel Corporation", "kr": "인텔", "exchange": "NASDAQ"},
    {"symbol": "QCOM", "name": "QUALCOMM Incorporated", "kr": "퀄컴", "exchange": "NASDAQ"},
    {"symbol": "RKLB", "name": "Rocket Lab USA, Inc.", "kr": "로켓랩 우주", "exchange": "NASDAQ"},
    {"symbol": "HOOD", "name": "Robinhood Markets, Inc.", "kr": "로빈후드", "exchange": "NASDAQ"},
    {"symbol": "UBER", "name": "Uber Technologies, Inc.", "kr": "우버", "exchange": "NYSE"},
    {"symbol": "ARM", "name": "Arm Holdings plc", "kr": "암 ARM", "exchange": "NASDAQ"},
    {"symbol": "ORCL", "name": "Oracle Corporation", "kr": "오라클", "exchange": "NYSE"},
    {"symbol": "SPY", "name": "SPDR S&P 500 ETF Trust", "kr": "S&P500 에스앤피", "exchange": "NYSEARCA"},
    {"symbol": "QQQ", "name": "Invesco QQQ Trust", "kr": "나스닥100 큐큐큐", "exchange": "NASDAQ"},
]

_KR_NAME_BY_SYMBOL = {item["symbol"]: item["kr"].split()[0] for item in POPULAR_STOCKS}

_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 180


def _make_id(prefix: str, key: str) -> str:
    digest = hashlib.sha1(key.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    if "<" in text and ">" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str) and value.strip():
        s = value.strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
        try:
            dt = parsedate_to_datetime(s)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


def format_relative_kr(dt: datetime) -> str:
    now = datetime.now(timezone.utc)
    diff = max(0, int((now - dt.astimezone(timezone.utc)).total_seconds()))
    if diff < 60:
        return "방금 전"
    if diff < 3600:
        return f"{diff // 60}분 전"
    if diff < 86400:
        return f"{diff // 3600}시간 전"
    days = diff // 86400
    if days == 1:
        return "어제"
    if days < 7:
        return f"{days}일 전"
    local_dt = dt.astimezone()
    return f"{local_dt.month}월 {local_dt.day}일"


def _safe_float(val: Any) -> float | None:
    try:
        if val is None:
            return None
        f = float(val)
        if f != f:  # NaN check
            return None
        return f
    except Exception:
        return None


def _guess_sentiment(text: str, default: str = "neutral") -> str:
    low = text.lower()
    bull_words = (
        "upgrade", "outperform", "overweight", "buy", "raises target", "raise price target",
        "beats", "surge", "rally", "bullish", "record", "breakout", "growth", "soars", "strong",
        "partnership", "contract", "approval", "moon", "calls",
    )
    bear_words = (
        "downgrade", "underperform", "underweight", "sell", "cuts target", "cut price target",
        "lower price target", "miss", "plunge", "drop", "bearish", "lawsuit", "probe", "warning",
        "recall", "delay", "slump", "crash", "short", "puts", "investigation", "tariff",
    )
    rumor_words = (
        "rumor", "rumour", "leak", "speculation", "reportedly", "chatter", "unconfirmed",
        "whisper", "sources say", "buzz", "viral",
    )
    if any(w in low for w in rumor_words) and default == "sns":
        return "rumor"
    b_score = sum(1 for w in bull_words if w in low)
    s_score = sum(1 for w in bear_words if w in low)
    if b_score > s_score:
        return "bullish"
    if s_score > b_score:
        return "bearish"
    return "rumor" if default == "sns" else "neutral"


def _fetch_yfinance_sync(symbol: str) -> dict[str, Any]:
    ticker = yf.Ticker(symbol)
    info: dict[str, Any] = {}
    try:
        info = ticker.info or {}
    except Exception:
        info = {}

    # Fallback fast_info
    fast: dict[str, Any] = {}
    try:
        fi = ticker.fast_info
        if fi is not None:
            fast = {
                "last_price": _safe_float(getattr(fi, "last_price", None)),
                "previous_close": _safe_float(getattr(fi, "previous_close", None)),
                "market_cap": _safe_float(getattr(fi, "market_cap", None)),
                "year_high": _safe_float(getattr(fi, "year_high", None)),
                "year_low": _safe_float(getattr(fi, "year_low", None)),
                "currency": getattr(fi, "currency", "USD"),
            }
    except Exception:
        pass

    price = (
        _safe_float(info.get("currentPrice"))
        or _safe_float(info.get("regularMarketPrice"))
        or fast.get("last_price")
    )
    prev_close = (
        _safe_float(info.get("previousClose"))
        or _safe_float(info.get("regularMarketPreviousClose"))
        or fast.get("previous_close")
    )

    change = None
    change_pct = None
    if price is not None and prev_close and prev_close > 0:
        change = round(price - prev_close, 2)
        change_pct = round(((price - prev_close) / prev_close) * 100, 2)

    # Mini chart history (1 month daily closes)
    sparkline: list[dict[str, Any]] = []
    try:
        hist = ticker.history(period="1mo", interval="1d")
        if hist is not None and not hist.empty:
            for idx, row in hist.tail(22).iterrows():
                c = _safe_float(row.get("Close"))
                if c is not None:
                    sparkline.append(
                        {
                            "date": idx.strftime("%m/%d"),
                            "close": round(c, 2),
                        }
                    )
            if price is None and sparkline:
                price = sparkline[-1]["close"]
                if len(sparkline) >= 2:
                    prev_close = sparkline[-2]["close"]
                    change = round(price - prev_close, 2)
                    change_pct = round(((price - prev_close) / prev_close) * 100, 2)
    except Exception:
        pass

    # Quote object
    company_name = (
        info.get("shortName")
        or info.get("longName")
        or next((s["name"] for s in POPULAR_STOCKS if s["symbol"] == symbol), symbol)
    )
    quote = {
        "symbol": symbol,
        "name": company_name,
        "kr_name": _KR_NAME_BY_SYMBOL.get(symbol, ""),
        "price": round(price, 2) if price is not None else None,
        "previous_close": round(prev_close, 2) if prev_close is not None else None,
        "change": change,
        "change_pct": change_pct,
        "currency": info.get("currency") or fast.get("currency") or "USD",
        "market_cap": _safe_float(info.get("marketCap")) or fast.get("market_cap"),
        "day_high": _safe_float(info.get("dayHigh")),
        "day_low": _safe_float(info.get("dayLow")),
        "week52_high": _safe_float(info.get("fiftyTwoWeekHigh")) or fast.get("year_high"),
        "week52_low": _safe_float(info.get("fiftyTwoWeekLow")) or fast.get("year_low"),
        "sector": info.get("sector") or "",
        "industry": info.get("industry") or "",
        "target_mean": _safe_float(info.get("targetMeanPrice")),
        "target_high": _safe_float(info.get("targetHighPrice")),
        "target_low": _safe_float(info.get("targetLowPrice")),
        "recommendation_key": info.get("recommendationKey") or "",
        "analyst_count": info.get("numberOfAnalystOpinions") or 0,
        "sparkline": sparkline,
        "yahoo_url": f"https://finance.yahoo.com/quote/{symbol}/",
    }

    # Yahoo Finance News
    yf_news: list[dict[str, Any]] = []
    try:
        raw_news = ticker.news or []
        for entry in raw_news[:12]:
            content = entry.get("content") if isinstance(entry, dict) else None
            if isinstance(content, dict):
                title = _clean_html(content.get("title") or "")
                summary = _clean_html(content.get("summary") or content.get("description") or "")
                canonical = content.get("canonicalUrl") or {}
                click_url = content.get("clickThroughUrl") or {}
                url = canonical.get("url") or click_url.get("url") or f"https://finance.yahoo.com/quote/{symbol}/news/"
                provider = (content.get("provider") or {}).get("displayName") or "Yahoo Finance"
                dt = _parse_datetime(content.get("pubDate") or content.get("displayTime"))
            elif isinstance(entry, dict):
                title = _clean_html(entry.get("title") or "")
                summary = ""
                url = entry.get("link") or f"https://finance.yahoo.com/quote/{symbol}/news/"
                provider = entry.get("publisher") or "Yahoo Finance"
                dt = _parse_datetime(entry.get("providerPublishTime"))
            else:
                continue

            if not title:
                continue
            yf_news.append(
                {
                    "id": _make_id("yfn", f"{symbol}:{title}:{url}"),
                    "category": "news",
                    "source": provider,
                    "source_badge": "뉴스",
                    "title": title,
                    "snippet": summary[:280],
                    "url": url,
                    "published_at": dt.isoformat(),
                    "published_label": format_relative_kr(dt),
                    "sentiment": _guess_sentiment(f"{title} {summary}", "news"),
                }
            )
    except Exception:
        pass

    # Analyst Upgrades / Downgrades
    analyst_items: list[dict[str, Any]] = []
    try:
        ud = ticker.upgrades_downgrades
        if ud is not None and not ud.empty:
            ud_sorted = ud.sort_index(ascending=False).head(12)
            for idx, row in ud_sorted.iterrows():
                dt = _parse_datetime(idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else idx)
                firm = str(row.get("Firm") or "").strip()
                to_grade = str(row.get("ToGrade") or "").strip()
                from_grade = str(row.get("FromGrade") or "").strip()
                action = str(row.get("Action") or "").strip().lower()
                curr_pt = _safe_float(row.get("currentPriceTarget"))
                prior_pt = _safe_float(row.get("priorPriceTarget"))
                curr_pt = curr_pt if (curr_pt is not None and curr_pt > 0) else None
                prior_pt = prior_pt if (prior_pt is not None and prior_pt > 0) else None
                if not firm:
                    continue

                action_label_en = {
                    "up": "Upgrades",
                    "down": "Downgrades",
                    "main": "Maintains",
                    "reit": "Reiterates",
                    "init": "Initiates",
                }.get(action, "Updates")

                title_parts = [f"{firm} {action_label_en} {symbol}"]
                if to_grade:
                    if from_grade and from_grade != to_grade:
                        title_parts.append(f"from {from_grade} to {to_grade}")
                    else:
                        title_parts.append(f"at {to_grade}")
                if curr_pt:
                    if prior_pt and prior_pt != curr_pt:
                        title_parts.append(f"(PT ${prior_pt:g} -> ${curr_pt:g})")
                    else:
                        title_parts.append(f"(PT ${curr_pt:g})")
                title = " ".join(title_parts)

                sentiment = "neutral"
                if action == "up" or (curr_pt and prior_pt and curr_pt > prior_pt):
                    sentiment = "bullish"
                elif action == "down" or (curr_pt and prior_pt and curr_pt < prior_pt):
                    sentiment = "bearish"
                elif to_grade.lower() in ("buy", "strong buy", "overweight", "outperform"):
                    sentiment = "bullish"
                elif to_grade.lower() in ("sell", "underweight", "underperform"):
                    sentiment = "bearish"

                search_link = (
                    f"https://news.google.com/search?q={quote_plus(f'{symbol} {firm} analyst rating')}"
                    "&hl=en-US&gl=US&ceid=US:en"
                )
                analyst_items.append(
                    {
                        "id": _make_id("anl", f"{symbol}:{dt.date()}:{firm}:{to_grade}:{curr_pt}"),
                        "category": "analyst",
                        "source": firm,
                        "source_badge": "애널리스트",
                        "title": title,
                        "snippet": "",
                        "url": search_link,
                        "analysis_url": f"https://finance.yahoo.com/quote/{symbol}/analysis/",
                        "published_at": dt.isoformat(),
                        "published_label": format_relative_kr(dt),
                        "sentiment": sentiment,
                        "firm": firm,
                        "action": action,
                        "from_grade": from_grade,
                        "to_grade": to_grade,
                        "price_target": curr_pt,
                        "prior_price_target": prior_pt,
                    }
                )
    except Exception:
        pass

    return {
        "quote": quote,
        "yf_news": yf_news,
        "analyst_items": analyst_items,
    }


async def _fetch_google_news_rss(
    client: httpx.AsyncClient,
    query: str,
    category: str,
    badge: str,
    limit: int = 8,
) -> list[dict[str, Any]]:
    url = (
        f"https://news.google.com/rss/search?q={quote_plus(query)}"
        "&hl=en-US&gl=US&ceid=US:en"
    )
    try:
        resp = await client.get(url, timeout=8.0)
        if resp.status_code != 200:
            return []
        parsed = feedparser.parse(resp.text)
        items: list[dict[str, Any]] = []
        for entry in parsed.entries[:limit]:
            raw_title = _clean_html(entry.get("title") or "")
            if not raw_title:
                continue
            source = "Google News"
            title = raw_title
            if " - " in raw_title:
                parts = raw_title.rsplit(" - ", 1)
                if len(parts) == 2 and len(parts[1]) <= 40:
                    title, source = parts[0].strip(), parts[1].strip()
            link = entry.get("link") or ""
            summary = _clean_html(entry.get("summary") or "")
            if summary.lower().startswith(title.lower()[:30]):
                summary = ""
            dt = _parse_datetime(entry.get("published") or entry.get("updated"))
            items.append(
                {
                    "id": _make_id(f"gn_{category}", f"{title}:{source}"),
                    "category": category,
                    "source": source,
                    "source_badge": badge,
                    "title": title,
                    "snippet": summary[:260],
                    "url": link,
                    "published_at": dt.isoformat(),
                    "published_label": format_relative_kr(dt),
                    "sentiment": _guess_sentiment(f"{title} {summary}", category),
                }
            )
        return items
    except Exception:
        return []


async def _fetch_stocktwits(client: httpx.AsyncClient, symbol: str) -> list[dict[str, Any]]:
    url = f"https://api.stocktwits.com/api/2/streams/symbol/{quote_plus(symbol)}.json"
    try:
        resp = await client.get(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
            timeout=5.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            messages = data.get("messages") or []
            items: list[dict[str, Any]] = []
            for msg in messages[:8]:
                body = _clean_html(msg.get("body") or "")
                if len(body) < 15:
                    continue
                user = (msg.get("user") or {}).get("username") or "trader"
                msg_id = msg.get("id")
                dt = _parse_datetime(msg.get("created_at"))
                st_sent = (
                    ((msg.get("entities") or {}).get("sentiment") or {}).get("basic") or ""
                ).lower()
                sentiment = (
                    "bullish"
                    if st_sent == "bullish"
                    else "bearish"
                    if st_sent == "bearish"
                    else _guess_sentiment(body, "sns")
                )
                link = f"https://stocktwits.com/{user}/message/{msg_id}" if msg_id else f"https://stocktwits.com/symbol/{symbol}"
                items.append(
                    {
                        "id": _make_id("st", f"{symbol}:{msg_id or body[:40]}"),
                        "category": "sns",
                        "source": f"Stocktwits (@{user})",
                        "source_badge": "Stocktwits",
                        "title": body[:140] + ("..." if len(body) > 140 else ""),
                        "snippet": body[:300],
                        "url": link,
                        "published_at": dt.isoformat(),
                        "published_label": format_relative_kr(dt),
                        "sentiment": sentiment,
                    }
                )
            if items:
                return items
    except Exception:
        pass

    # Reliable free fallback: Stocktwits retail-sentiment news articles via Google News RSS
    return await _fetch_google_news_rss(
        client,
        f'site:stocktwits.com/news-articles "{symbol}" when:14d',
        category="sns",
        badge="Stocktwits",
        limit=6,
    )


async def _fetch_reddit(client: httpx.AsyncClient, symbol: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    # 1. Reliable free public Reddit search via PullPush API (query wallstreetbets & stocks in parallel)
    async def fetch_pullpush_sub(sub_name: str) -> list[dict[str, Any]]:
        url = (
            f"https://api.pullpush.io/reddit/search/submission/"
            f"?q={quote_plus(symbol)}&subreddit={sub_name}&size=6&sort=desc&sort_type=created_utc"
        )
        try:
            resp = await client.get(url, headers={"User-Agent": USER_AGENT}, timeout=7.0)
            if resp.status_code == 200:
                return resp.json().get("data") or []
        except Exception:
            pass
        return []

    try:
        wsb_posts, stocks_posts = await asyncio.gather(
            fetch_pullpush_sub("wallstreetbets"),
            fetch_pullpush_sub("stocks"),
        )
        for post in wsb_posts + stocks_posts:
            title = _clean_html(post.get("title") or "")
            selftext = _clean_html(post.get("selftext") or "")
            if selftext in ("[removed]", "[deleted]"):
                selftext = ""
            if not title:
                continue
            sub = post.get("subreddit") or "stocks"
            permalink = post.get("permalink") or ""
            url = (
                f"https://www.reddit.com{permalink}"
                if permalink
                else post.get("full_link") or f"https://www.reddit.com/search/?q={quote_plus(symbol)}"
            )
            dt = _parse_datetime(post.get("created_utc"))
            score = post.get("score") or 0
            num_comments = post.get("num_comments") or 0
            items.append(
                {
                    "id": _make_id("rdpp", f"{symbol}:{post.get('id') or title}"),
                    "category": "sns",
                    "source": f"Reddit r/{sub} (👍{score} · 💬{num_comments})",
                    "source_badge": "Reddit",
                    "title": title,
                    "snippet": selftext[:280],
                    "url": url,
                    "published_at": dt.isoformat(),
                    "published_label": format_relative_kr(dt),
                    "sentiment": _guess_sentiment(f"{title} {selftext}", "sns"),
                }
            )
        if items:
            return items[:8]
    except Exception:
        pass

    # 2. Fallback: direct public Reddit JSON
    sub_query = f"https://www.reddit.com/r/stocks+wallstreetbets+investing+StockMarket/search.json?q={quote_plus(symbol)}&restrict_sr=1&sort=new&t=week&limit=10"
    try:
        resp = await client.get(
            sub_query,
            headers={"User-Agent": "python:us-stock-pulse:v1.0"},
            timeout=6.0,
        )
        if resp.status_code == 200:
            children = (resp.json().get("data") or {}).get("children") or []
            for child in children:
                post = child.get("data") or {}
                title = _clean_html(post.get("title") or "")
                selftext = _clean_html(post.get("selftext") or "")
                if not title:
                    continue
                sub = post.get("subreddit") or "stocks"
                permalink = post.get("permalink") or ""
                url = f"https://www.reddit.com{permalink}" if permalink else f"https://www.reddit.com/search/?q={quote_plus(symbol)}"
                dt = _parse_datetime(post.get("created_utc"))
                score = post.get("score") or 0
                num_comments = post.get("num_comments") or 0
                items.append(
                    {
                        "id": _make_id("rd", f"{symbol}:{post.get('id') or title}"),
                        "category": "sns",
                        "source": f"Reddit r/{sub} (👍{score} · 💬{num_comments})",
                        "source_badge": "Reddit",
                        "title": title,
                        "snippet": selftext[:280],
                        "url": url,
                        "published_at": dt.isoformat(),
                        "published_label": format_relative_kr(dt),
                        "sentiment": _guess_sentiment(f"{title} {selftext}", "sns"),
                    }
                )
            if items:
                return items[:8]
    except Exception:
        pass
    return items


def _dedupe_items(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    seen_titles: set[str] = set()
    result: list[dict[str, Any]] = []
    # Sort newest first
    sorted_items = sorted(items, key=lambda x: x.get("published_at", ""), reverse=True)
    for item in sorted_items:
        norm = re.sub(r"[^a-z0-9]", "", (item.get("title") or "").lower())[:48]
        if not norm or norm in seen_titles:
            continue
        seen_titles.add(norm)
        result.append(item)
        if len(result) >= limit:
            break
    return result


async def fetch_stock_bundle(symbol: str, force_refresh: bool = False) -> dict[str, Any]:
    sym = re.sub(r"[^A-Za-z0-9.\-]", "", symbol.upper().strip())[:10]
    if not sym:
        raise ValueError("유효한 티커 심볼을 입력해 주세요.")

    now = time.time()
    if not force_refresh and sym in _CACHE:
        cached_at, payload = _CACHE[sym]
        if now - cached_at < CACHE_TTL_SECONDS:
            return payload

    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    ) as client:
        yf_task = asyncio.to_thread(_fetch_yfinance_sync, sym)
        news_rss_task = _fetch_google_news_rss(
            client,
            f"{sym} stock when:7d",
            category="news",
            badge="최신 뉴스",
            limit=8,
        )
        sns_rumor_rss_task = _fetch_google_news_rss(
            client,
            f'"{sym}" (rumor OR leak OR speculation OR reddit OR twitter OR "X.com" OR "social media" OR buzz) -ETF when:14d',
            category="sns",
            badge="X·SNS 루머",
            limit=6,
        )
        analyst_rss_task = _fetch_google_news_rss(
            client,
            f'"{sym}" (analyst OR upgrade OR downgrade OR "price target" OR overweight OR outperform) when:14d',
            category="analyst",
            badge="애널리스트 뉴스",
            limit=6,
        )
        stocktwits_task = _fetch_stocktwits(client, sym)
        reddit_task = _fetch_reddit(client, sym)

        yf_data, news_rss, sns_rumor_rss, analyst_rss, st_items, rd_items = await asyncio.gather(
            yf_task,
            news_rss_task,
            sns_rumor_rss_task,
            analyst_rss_task,
            stocktwits_task,
            reddit_task,
            return_exceptions=False,
        )

    news_items = _dedupe_items(yf_data["yf_news"] + news_rss, limit=10)
    sns_items = _dedupe_items(st_items + rd_items + sns_rumor_rss, limit=12)
    # Keep structured analyst rating changes first, then analyst news articles
    analyst_structured = yf_data["analyst_items"][:8]
    analyst_news = _dedupe_items(analyst_rss, limit=5)
    analyst_items = analyst_structured + analyst_news

    payload = {
        "symbol": sym,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "quote": yf_data["quote"],
        "news": news_items,
        "sns": sns_items,
        "analyst": analyst_items,
        "sources_status": {
            "yahoo_finance": bool(yf_data["quote"].get("price") or yf_data["yf_news"]),
            "google_news": bool(news_rss or sns_rumor_rss or analyst_rss),
            "stocktwits": bool(st_items),
            "reddit": bool(rd_items),
        },
    }
    _CACHE[sym] = (now, payload)
    return payload


async def search_stocks(query: str) -> list[dict[str, str]]:
    q = query.strip()
    if not q:
        return [
            {
                "symbol": s["symbol"],
                "name": s["name"],
                "kr": s["kr"].split()[0],
                "exchange": s["exchange"],
            }
            for s in POPULAR_STOCKS[:10]
        ]

    q_low = q.lower()
    local_matches: list[dict[str, str]] = []
    seen: set[str] = set()
    for s in POPULAR_STOCKS:
        if (
            q_low in s["symbol"].lower()
            or q_low in s["name"].lower()
            or q_low in s["kr"].lower()
        ):
            local_matches.append(
                {
                    "symbol": s["symbol"],
                    "name": s["name"],
                    "kr": s["kr"].split()[0],
                    "exchange": s["exchange"],
                }
            )
            seen.add(s["symbol"])

    # Also query Yahoo Finance live autocomplete for English queries
    if re.search(r"[A-Za-z0-9]", q):
        try:
            async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=5.0) as client:
                url = f"https://query2.finance.yahoo.com/v1/finance/search?q={quote_plus(q)}&quotesCount=10&newsCount=0"
                resp = await client.get(url)
                if resp.status_code == 200:
                    for item in resp.json().get("quotes") or []:
                        sym = (item.get("symbol") or "").upper()
                        qtype = (item.get("quoteType") or "").upper()
                        exch = item.get("exchDisp") or item.get("exchange") or ""
                        if not sym or sym in seen:
                            continue
                        if qtype not in ("EQUITY", "ETF"):
                            continue
                        # Skip non-US symbols with foreign exchange suffixes like .KS, .T, .L
                        if "." in sym and not sym.endswith((".A", ".B")):
                            continue
                        local_matches.append(
                            {
                                "symbol": sym,
                                "name": item.get("shortname") or item.get("longname") or sym,
                                "kr": _KR_NAME_BY_SYMBOL.get(sym, ""),
                                "exchange": exch,
                            }
                        )
                        seen.add(sym)
        except Exception:
            pass

    return local_matches[:10]
