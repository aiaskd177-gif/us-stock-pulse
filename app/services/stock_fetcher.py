from __future__ import annotations

import asyncio
import hashlib
import html
import re
import time
from datetime import datetime, timedelta, timezone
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
    # 빅테크 · 반도체 · AI · 소프트웨어
    {"symbol": "NVDA", "name": "NVIDIA Corporation", "kr": "엔비디아", "exchange": "NASDAQ"},
    {"symbol": "AAPL", "name": "Apple Inc.", "kr": "애플", "exchange": "NASDAQ"},
    {"symbol": "MSFT", "name": "Microsoft Corporation", "kr": "마이크로소프트 마소", "exchange": "NASDAQ"},
    {"symbol": "AMZN", "name": "Amazon.com, Inc.", "kr": "아마존", "exchange": "NASDAQ"},
    {"symbol": "GOOGL", "name": "Alphabet Inc.", "kr": "구글 알파벳", "exchange": "NASDAQ"},
    {"symbol": "META", "name": "Meta Platforms, Inc.", "kr": "메타 페이스북 페북", "exchange": "NASDAQ"},
    {"symbol": "TSLA", "name": "Tesla, Inc.", "kr": "테슬라", "exchange": "NASDAQ"},
    {"symbol": "AVGO", "name": "Broadcom Inc.", "kr": "브로드컴", "exchange": "NASDAQ"},
    {"symbol": "AMD", "name": "Advanced Micro Devices, Inc.", "kr": "AMD 에이엠디 암드", "exchange": "NASDAQ"},
    {"symbol": "PLTR", "name": "Palantir Technologies Inc.", "kr": "팔란티어", "exchange": "NASDAQ"},
    {"symbol": "ORCL", "name": "Oracle Corporation", "kr": "오라클", "exchange": "NYSE"},
    {"symbol": "NFLX", "name": "Netflix, Inc.", "kr": "넷플릭스", "exchange": "NASDAQ"},
    {"symbol": "CRM", "name": "Salesforce, Inc.", "kr": "세일즈포스", "exchange": "NYSE"},
    {"symbol": "ADBE", "name": "Adobe Inc.", "kr": "어도비", "exchange": "NASDAQ"},
    {"symbol": "CSCO", "name": "Cisco Systems, Inc.", "kr": "시스코", "exchange": "NASDAQ"},
    {"symbol": "IBM", "name": "International Business Machines", "kr": "IBM 아이비엠", "exchange": "NYSE"},
    {"symbol": "INTC", "name": "Intel Corporation", "kr": "인텔", "exchange": "NASDAQ"},
    {"symbol": "QCOM", "name": "QUALCOMM Incorporated", "kr": "퀄컴", "exchange": "NASDAQ"},
    {"symbol": "TXN", "name": "Texas Instruments Incorporated", "kr": "텍사스인스트루먼트 텍사스인스트루먼츠", "exchange": "NASDAQ"},
    {"symbol": "MU", "name": "Micron Technology, Inc.", "kr": "마이크론", "exchange": "NASDAQ"},
    {"symbol": "AMAT", "name": "Applied Materials, Inc.", "kr": "어플라이드머티어리얼즈 어플라이드머티리얼즈", "exchange": "NASDAQ"},
    {"symbol": "LRCX", "name": "Lam Research Corporation", "kr": "램리서치", "exchange": "NASDAQ"},
    {"symbol": "KLAC", "name": "KLA Corporation", "kr": "KLA 케이엘에이", "exchange": "NASDAQ"},
    {"symbol": "ADI", "name": "Analog Devices, Inc.", "kr": "아날로그디바이스", "exchange": "NASDAQ"},
    {"symbol": "SNPS", "name": "Synopsys, Inc.", "kr": "시놉시스", "exchange": "NASDAQ"},
    {"symbol": "CDNS", "name": "Cadence Design Systems, Inc.", "kr": "케이던스", "exchange": "NASDAQ"},
    {"symbol": "INTU", "name": "Intuit Inc.", "kr": "인튜이트", "exchange": "NASDAQ"},
    {"symbol": "NOW", "name": "ServiceNow, Inc.", "kr": "서비스나우", "exchange": "NYSE"},
    {"symbol": "PANW", "name": "Palo Alto Networks, Inc.", "kr": "팔로알토 팔로알토네트웍스", "exchange": "NASDAQ"},
    {"symbol": "CRWD", "name": "CrowdStrike Holdings, Inc.", "kr": "크라우드스트라이크", "exchange": "NASDAQ"},
    {"symbol": "FTNT", "name": "Fortinet, Inc.", "kr": "포티넷", "exchange": "NASDAQ"},
    {"symbol": "ANET", "name": "Arista Networks, Inc.", "kr": "아리스타 아리스타네트웍스", "exchange": "NYSE"},
    {"symbol": "SNOW", "name": "Snowflake Inc.", "kr": "스노우플레이크", "exchange": "NYSE"},
    {"symbol": "APP", "name": "AppLovin Corporation", "kr": "앱러빈", "exchange": "NASDAQ"},
    {"symbol": "ARM", "name": "Arm Holdings plc", "kr": "암 ARM", "exchange": "NASDAQ"},
    {"symbol": "TSM", "name": "Taiwan Semiconductor Manufacturing", "kr": "TSMC 티에스엠씨 대만반도체", "exchange": "NYSE"},
    {"symbol": "ASML", "name": "ASML Holding N.V.", "kr": "ASML 에이에스엠엘", "exchange": "NASDAQ"},
    {"symbol": "ACN", "name": "Accenture plc", "kr": "액센츄어 엑센츄어", "exchange": "NYSE"},
    {"symbol": "UBER", "name": "Uber Technologies, Inc.", "kr": "우버", "exchange": "NYSE"},
    {"symbol": "ABNB", "name": "Airbnb, Inc.", "kr": "에어비앤비", "exchange": "NASDAQ"},
    {"symbol": "BKNG", "name": "Booking Holdings Inc.", "kr": "부킹홀딩스 부킹닷컴", "exchange": "NASDAQ"},
    {"symbol": "SPOT", "name": "Spotify Technology S.A.", "kr": "스포티파이", "exchange": "NYSE"},
    {"symbol": "SHOP", "name": "Shopify Inc.", "kr": "쇼피파이", "exchange": "NASDAQ"},
    # 금융 · 결제 · 카드
    {"symbol": "BRK-B", "name": "Berkshire Hathaway Inc.", "kr": "버크셔해서웨이 버크셔 워렌버핏", "exchange": "NYSE"},
    {"symbol": "JPM", "name": "JPMorgan Chase & Co.", "kr": "JP모건 제이피모건 제이피모간", "exchange": "NYSE"},
    {"symbol": "V", "name": "Visa Inc.", "kr": "비자 비자카드", "exchange": "NYSE"},
    {"symbol": "MA", "name": "Mastercard Incorporated", "kr": "마스터카드 마스터", "exchange": "NYSE"},
    {"symbol": "AXP", "name": "American Express Company", "kr": "아메리칸익스프레스 아멕스", "exchange": "NYSE"},
    {"symbol": "BAC", "name": "Bank of America Corporation", "kr": "뱅크오브아메리카 보아 BOA", "exchange": "NYSE"},
    {"symbol": "WFC", "name": "Wells Fargo & Company", "kr": "웰스파고", "exchange": "NYSE"},
    {"symbol": "GS", "name": "The Goldman Sachs Group, Inc.", "kr": "골드만삭스 골드만", "exchange": "NYSE"},
    {"symbol": "MS", "name": "Morgan Stanley", "kr": "모건스탠리 모간스탠리", "exchange": "NYSE"},
    {"symbol": "C", "name": "Citigroup Inc.", "kr": "씨티그룹 시티그룹 씨티은행", "exchange": "NYSE"},
    {"symbol": "BLK", "name": "BlackRock, Inc.", "kr": "블랙록", "exchange": "NYSE"},
    {"symbol": "SCHW", "name": "The Charles Schwab Corporation", "kr": "찰스슈왑 슈왑", "exchange": "NYSE"},
    {"symbol": "SPGI", "name": "S&P Global Inc.", "kr": "에스앤피글로벌 S&P글로벌", "exchange": "NYSE"},
    {"symbol": "PYPL", "name": "PayPal Holdings, Inc.", "kr": "페이팔", "exchange": "NASDAQ"},
    {"symbol": "COIN", "name": "Coinbase Global, Inc.", "kr": "코인베이스", "exchange": "NASDAQ"},
    {"symbol": "HOOD", "name": "Robinhood Markets, Inc.", "kr": "로빈후드", "exchange": "NASDAQ"},
    {"symbol": "SOFI", "name": "SoFi Technologies, Inc.", "kr": "소파이", "exchange": "NASDAQ"},
    {"symbol": "MSTR", "name": "Strategy Inc.", "kr": "마이크로스트래티지 스트래티지", "exchange": "NASDAQ"},
    # 필수소비재 · 임의소비재 · 유통 · 미디어
    {"symbol": "KO", "name": "The Coca-Cola Company", "kr": "코카콜라 코크", "exchange": "NYSE"},
    {"symbol": "PEP", "name": "PepsiCo, Inc.", "kr": "펩시코 펩시", "exchange": "NASDAQ"},
    {"symbol": "PG", "name": "The Procter & Gamble Company", "kr": "프록터앤겜블 프록터앤갬블 피앤지 P&G", "exchange": "NYSE"},
    {"symbol": "WMT", "name": "Walmart Inc.", "kr": "월마트", "exchange": "NYSE"},
    {"symbol": "COST", "name": "Costco Wholesale Corporation", "kr": "코스트코", "exchange": "NASDAQ"},
    {"symbol": "HD", "name": "The Home Depot, Inc.", "kr": "홈디포", "exchange": "NYSE"},
    {"symbol": "LOW", "name": "Lowe's Companies, Inc.", "kr": "로우스 로우즈", "exchange": "NYSE"},
    {"symbol": "TGT", "name": "Target Corporation", "kr": "타겟 타깃", "exchange": "NYSE"},
    {"symbol": "MCD", "name": "McDonald's Corporation", "kr": "맥도날드 맥날", "exchange": "NYSE"},
    {"symbol": "SBUX", "name": "Starbucks Corporation", "kr": "스타벅스 스벅", "exchange": "NASDAQ"},
    {"symbol": "NKE", "name": "NIKE, Inc.", "kr": "나이키", "exchange": "NYSE"},
    {"symbol": "DIS", "name": "The Walt Disney Company", "kr": "디즈니 월트디즈니", "exchange": "NYSE"},
    {"symbol": "CMG", "name": "Chipotle Mexican Grill, Inc.", "kr": "치폴레 치포틀레", "exchange": "NYSE"},
    {"symbol": "CL", "name": "Colgate-Palmolive Company", "kr": "콜게이트 콜게이트팜올리브", "exchange": "NYSE"},
    {"symbol": "MDLZ", "name": "Mondelez International, Inc.", "kr": "몬델리즈", "exchange": "NASDAQ"},
    {"symbol": "PM", "name": "Philip Morris International Inc.", "kr": "필립모리스", "exchange": "NYSE"},
    {"symbol": "MO", "name": "Altria Group, Inc.", "kr": "알트리아", "exchange": "NYSE"},
    {"symbol": "F", "name": "Ford Motor Company", "kr": "포드", "exchange": "NYSE"},
    {"symbol": "GM", "name": "General Motors Company", "kr": "제너럴모터스 지엠 GM", "exchange": "NYSE"},
    {"symbol": "MAR", "name": "Marriott International, Inc.", "kr": "메리어트", "exchange": "NASDAQ"},
    {"symbol": "HLT", "name": "Hilton Worldwide Holdings Inc.", "kr": "힐튼", "exchange": "NYSE"},
    {"symbol": "DAL", "name": "Delta Air Lines, Inc.", "kr": "델타항공 델타", "exchange": "NYSE"},
    # 헬스케어 · 제약 · 바이오
    {"symbol": "LLY", "name": "Eli Lilly and Company", "kr": "일라이릴리 릴리", "exchange": "NYSE"},
    {"symbol": "UNH", "name": "UnitedHealth Group Incorporated", "kr": "유나이티드헬스 유나이티드헬스그룹", "exchange": "NYSE"},
    {"symbol": "JNJ", "name": "Johnson & Johnson", "kr": "존슨앤존슨 존슨앤드존슨 J&J", "exchange": "NYSE"},
    {"symbol": "ABBV", "name": "AbbVie Inc.", "kr": "애브비", "exchange": "NYSE"},
    {"symbol": "MRK", "name": "Merck & Co., Inc.", "kr": "머크", "exchange": "NYSE"},
    {"symbol": "PFE", "name": "Pfizer Inc.", "kr": "화이자", "exchange": "NYSE"},
    {"symbol": "TMO", "name": "Thermo Fisher Scientific Inc.", "kr": "서모피셔 써모피셔", "exchange": "NYSE"},
    {"symbol": "ABT", "name": "Abbott Laboratories", "kr": "애보트 애벗", "exchange": "NYSE"},
    {"symbol": "DHR", "name": "Danaher Corporation", "kr": "다나허", "exchange": "NYSE"},
    {"symbol": "ISRG", "name": "Intuitive Surgical, Inc.", "kr": "인튜이티브서지컬 인튜이티브", "exchange": "NASDAQ"},
    {"symbol": "AMGN", "name": "Amgen Inc.", "kr": "암젠", "exchange": "NASDAQ"},
    {"symbol": "GILD", "name": "Gilead Sciences, Inc.", "kr": "길리어드 길리어드사이언스", "exchange": "NASDAQ"},
    {"symbol": "BMY", "name": "Bristol-Myers Squibb Company", "kr": "브리스톨마이어스 BMS", "exchange": "NYSE"},
    {"symbol": "MRNA", "name": "Moderna, Inc.", "kr": "모더나", "exchange": "NASDAQ"},
    # 산업재 · 방산 · 우주 · 에너지 · 통신 · 리츠
    {"symbol": "XOM", "name": "Exxon Mobil Corporation", "kr": "엑슨모빌 엑손", "exchange": "NYSE"},
    {"symbol": "CVX", "name": "Chevron Corporation", "kr": "셰브론 쉐브론", "exchange": "NYSE"},
    {"symbol": "COP", "name": "ConocoPhillips", "kr": "코노코필립스", "exchange": "NYSE"},
    {"symbol": "GE", "name": "GE Aerospace", "kr": "GE 지이 제너럴일렉트릭 GE에어로스페이스", "exchange": "NYSE"},
    {"symbol": "GEV", "name": "GE Vernova Inc.", "kr": "GE버노바 버노바", "exchange": "NYSE"},
    {"symbol": "CAT", "name": "Caterpillar Inc.", "kr": "캐터필러 캐터필라", "exchange": "NYSE"},
    {"symbol": "BA", "name": "The Boeing Company", "kr": "보잉", "exchange": "NYSE"},
    {"symbol": "LMT", "name": "Lockheed Martin Corporation", "kr": "록히드마틴 록히드", "exchange": "NYSE"},
    {"symbol": "RTX", "name": "RTX Corporation", "kr": "RTX 레이시온 레이션", "exchange": "NYSE"},
    {"symbol": "NOC", "name": "Northrop Grumman Corporation", "kr": "노스롭그루먼 노스럽그루먼", "exchange": "NYSE"},
    {"symbol": "HON", "name": "Honeywell International Inc.", "kr": "허니웰", "exchange": "NASDAQ"},
    {"symbol": "DE", "name": "Deere & Company", "kr": "디어 존디어", "exchange": "NYSE"},
    {"symbol": "UPS", "name": "United Parcel Service, Inc.", "kr": "UPS 유피에스", "exchange": "NYSE"},
    {"symbol": "FDX", "name": "FedEx Corporation", "kr": "페덱스", "exchange": "NYSE"},
    {"symbol": "MMM", "name": "3M Company", "kr": "3M 쓰리엠", "exchange": "NYSE"},
    {"symbol": "UNP", "name": "Union Pacific Corporation", "kr": "유니온퍼시픽", "exchange": "NYSE"},
    {"symbol": "NEE", "name": "NextEra Energy, Inc.", "kr": "넥스트에라 넥스트에라에너지", "exchange": "NYSE"},
    {"symbol": "CEG", "name": "Constellation Energy Corporation", "kr": "콘스텔레이션에너지 콘스텔레이션", "exchange": "NASDAQ"},
    {"symbol": "VST", "name": "Vistra Corp.", "kr": "비스트라 비스트라에너지", "exchange": "NYSE"},
    {"symbol": "T", "name": "AT&T Inc.", "kr": "AT&T 에이티앤티", "exchange": "NYSE"},
    {"symbol": "VZ", "name": "Verizon Communications Inc.", "kr": "버라이즌", "exchange": "NYSE"},
    {"symbol": "TMUS", "name": "T-Mobile US, Inc.", "kr": "티모바일 T모바일", "exchange": "NASDAQ"},
    {"symbol": "O", "name": "Realty Income Corporation", "kr": "리얼티인컴", "exchange": "NYSE"},
    {"symbol": "AMT", "name": "American Tower Corporation", "kr": "아메리칸타워", "exchange": "NYSE"},
    {"symbol": "IONQ", "name": "IonQ, Inc.", "kr": "아이온큐 양자", "exchange": "NYSE"},
    {"symbol": "RKLB", "name": "Rocket Lab USA, Inc.", "kr": "로켓랩 우주", "exchange": "NASDAQ"},
    # 대표 ETF
    {"symbol": "SPY", "name": "SPDR S&P 500 ETF Trust", "kr": "S&P500 에스앤피 스파이", "exchange": "NYSEARCA"},
    {"symbol": "VOO", "name": "Vanguard S&P 500 ETF", "kr": "VOO 뱅가드S&P500 부", "exchange": "NYSEARCA"},
    {"symbol": "QQQ", "name": "Invesco QQQ Trust", "kr": "나스닥100 큐큐큐", "exchange": "NASDAQ"},
    {"symbol": "SCHD", "name": "Schwab U.S. Dividend Equity ETF", "kr": "슈드 SCHD 미국배당", "exchange": "NYSEARCA"},
    {"symbol": "TQQQ", "name": "ProShares UltraPro QQQ", "kr": "티큐큐큐 티큐 나스닥3배", "exchange": "NASDAQ"},
    {"symbol": "SOXL", "name": "Direxion Daily Semiconductor Bull 3X", "kr": "속슬 반도체3배", "exchange": "NYSEARCA"},
    {"symbol": "JEPI", "name": "JPMorgan Equity Premium Income ETF", "kr": "제피 JEPI", "exchange": "NYSEARCA"},
]

_KR_NAME_BY_SYMBOL = {item["symbol"]: item["kr"].split()[0] for item in POPULAR_STOCKS}

_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 180

_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}
SEARCH_CACHE_TTL_SECONDS = 600

_APEWISDOM_CACHE: tuple[float, dict[str, dict[str, Any]]] = (0.0, {})
APEWISDOM_TTL_SECONDS = 600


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
        for fmt in ("%b %d, %Y", "%b-%d-%y", "%Y-%m-%d", "%Y%m%d"):
            try:
                return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            except Exception:
                pass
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
        if isinstance(val, str):
            cleaned = val.replace(",", "").replace("$", "").replace("%", "").strip()
            if not cleaned or cleaned in ("-", "N/A"):
                return None
            val = cleaned
        f = float(val)
        if f != f:  # NaN
            return None
        return f
    except Exception:
        return None


def _parse_market_cap_str(val: str | None) -> float | None:
    if not val:
        return None
    s = val.strip().upper().replace(",", "").replace("$", "")
    mult = 1.0
    if s.endswith("T"):
        mult = 1e12
        s = s[:-1]
    elif s.endswith("B"):
        mult = 1e9
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1e6
        s = s[:-1]
    num = _safe_float(s)
    return num * mult if num is not None else None


def _recom_score_to_key(score: float | None) -> str:
    if score is None:
        return ""
    if score <= 1.5:
        return "strong_buy"
    if score <= 2.3:
        return "buy"
    if score <= 3.3:
        return "hold"
    if score <= 4.2:
        return "underperform"
    return "sell"


def _guess_sentiment(text: str, default: str = "neutral") -> str:
    low = text.lower()
    bull_words = (
        "upgrade", "outperform", "overweight", "buy", "raises target", "raise price target",
        "beats", "surge", "rally", "bullish", "record", "breakout", "growth", "soars", "strong",
        "partnership", "contract", "approval", "moon", "calls", "상향", "급등", "호실적", "매수",
    )
    bear_words = (
        "downgrade", "underperform", "underweight", "sell", "cuts target", "cut price target",
        "lower price target", "miss", "plunge", "drop", "bearish", "lawsuit", "probe", "warning",
        "recall", "delay", "slump", "crash", "short", "puts", "investigation", "tariff", "하향", "급락", "리스크", "매도",
    )
    rumor_words = (
        "rumor", "rumour", "leak", "speculation", "reportedly", "chatter", "unconfirmed",
        "whisper", "sources say", "buzz", "viral", "루머", "소문",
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

    sparkline: list[dict[str, Any]] = []
    try:
        hist = ticker.history(period="1mo", interval="1d")
        if hist is not None and not hist.empty:
            for idx, row in hist.tail(22).iterrows():
                c = _safe_float(row.get("Close"))
                if c is not None:
                    sparkline.append({"date": idx.strftime("%m/%d"), "close": round(c, 2)})
            if price is None and sparkline:
                price = sparkline[-1]["close"]
                if len(sparkline) >= 2:
                    prev_close = sparkline[-2]["close"]
                    change = round(price - prev_close, 2)
                    change_pct = round(((price - prev_close) / prev_close) * 100, 2)
    except Exception:
        pass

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

                analyst_items.append(
                    _build_analyst_item(
                        symbol=symbol,
                        dt=dt,
                        firm=firm,
                        action=action,
                        from_grade=from_grade,
                        to_grade=to_grade,
                        curr_pt=curr_pt,
                        prior_pt=prior_pt,
                        prefix="anl",
                    )
                )
    except Exception:
        pass

    return {
        "quote": quote,
        "yf_news": yf_news,
        "analyst_items": analyst_items,
    }


def _build_analyst_item(
    symbol: str,
    dt: datetime,
    firm: str,
    action: str,
    from_grade: str,
    to_grade: str,
    curr_pt: float | None,
    prior_pt: float | None,
    prefix: str = "anl",
) -> dict[str, Any]:
    action_norm = action.lower()
    if "up" in action_norm:
        action_norm = "up"
    elif "down" in action_norm:
        action_norm = "down"
    elif "init" in action_norm:
        action_norm = "init"
    elif "reit" in action_norm:
        action_norm = "reit"
    elif "main" in action_norm:
        action_norm = "main"

    action_label_en = {
        "up": "Upgrades",
        "down": "Downgrades",
        "main": "Maintains",
        "reit": "Reiterates",
        "init": "Initiates",
    }.get(action_norm, "Updates")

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
    if action_norm == "up" or (curr_pt and prior_pt and curr_pt > prior_pt):
        sentiment = "bullish"
    elif action_norm == "down" or (curr_pt and prior_pt and curr_pt < prior_pt):
        sentiment = "bearish"
    elif to_grade.lower() in ("buy", "strong buy", "overweight", "outperform"):
        sentiment = "bullish"
    elif to_grade.lower() in ("sell", "underweight", "underperform"):
        sentiment = "bearish"

    search_link = (
        f"https://news.google.com/search?q={quote_plus(f'{symbol} {firm} analyst rating')}"
        "&hl=en-US&gl=US&ceid=US:en"
    )
    return {
        "id": _make_id(prefix, f"{symbol}:{dt.date()}:{firm}:{to_grade}:{curr_pt}"),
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
        "action": action_norm,
        "from_grade": from_grade,
        "to_grade": to_grade,
        "price_target": curr_pt,
        "prior_price_target": prior_pt,
    }


async def _fetch_naver_stock(client: httpx.AsyncClient, symbol: str) -> dict[str, Any]:
    """Cloud-proof free US stock quote, Korean name, and 1-month chart via Naver Stock API."""
    # Try NASDAQ (.O), NYSE (.N), AMEX (.A)
    reuters_code = ""
    basic: dict[str, Any] = {}
    candidates = [f"{symbol}.O", f"{symbol}.N", f"{symbol}.A", symbol]
    if "-" in symbol:
        u = symbol.replace("-", "_")
        candidates = [f"{u}.N", f"{u}.O", f"{symbol}.N"] + candidates
    for code in candidates:
        try:
            resp = await client.get(f"https://api.stock.naver.com/stock/{quote_plus(code)}/basic", timeout=6.0)
            if resp.status_code == 200:
                data = resp.json()
                if data and data.get("closePrice"):
                    basic = data
                    reuters_code = data.get("reutersCode") or code
                    break
        except Exception:
            continue

    if not basic:
        return {}

    price = _safe_float(basic.get("closePrice"))
    change = _safe_float(basic.get("compareToPreviousClosePrice"))
    change_pct = _safe_float(basic.get("fluctuationsRatio"))
    # Naver compareCode: 4 or 5 means down (negative)
    cmp_code = str((basic.get("compareToPreviousPrice") or {}).get("code") or "")
    if cmp_code in ("4", "5"):
        if change is not None and change > 0:
            change = -change
        if change_pct is not None and change_pct > 0:
            change_pct = -change_pct

    prev_close = round(price - change, 2) if (price is not None and change is not None) else None
    market_status = str(basic.get("marketStatus") or "").upper()  # OPEN | CLOSE

    # Parse extended hours (Pre-market / After-market)
    extended: dict[str, Any] | None = None
    over = basic.get("overMarketPriceInfo")
    if isinstance(over, dict) and over.get("overPrice"):
        over_price = _safe_float(over.get("overPriceRaw") or over.get("overPrice"))
        over_chg = _safe_float(over.get("compareToPreviousClosePriceRaw") or over.get("compareToPreviousClosePrice"))
        over_pct = _safe_float(over.get("fluctuationsRatioRaw") or over.get("fluctuationsRatio"))
        over_cmp = str((over.get("compareToPreviousPrice") or {}).get("code") or "")
        if over_cmp in ("4", "5"):
            if over_chg is not None and over_chg > 0:
                over_chg = -over_chg
            if over_pct is not None and over_pct > 0:
                over_pct = -over_pct
        if over_price is not None:
            extended = {
                "session": str(over.get("tradingSessionType") or "").upper(),  # PRE_MARKET | AFTER_MARKET
                "status": str(over.get("overMarketStatus") or "").upper(),     # OPEN | CLOSE
                "price": round(over_price, 2),
                "change": round(over_chg, 2) if over_chg is not None else None,
                "change_pct": round(over_pct, 2) if over_pct is not None else None,
                "traded_at": over.get("localTradedAt") or "",
            }

    sparkline: list[dict[str, Any]] = []
    if reuters_code:
        try:
            end_dt = datetime.now(timezone.utc) + timedelta(days=1)
            start_dt = end_dt - timedelta(days=40)
            chart_url = (
                f"https://api.stock.naver.com/chart/foreign/item/{quote_plus(reuters_code)}/day"
                f"?startDateTime={start_dt.strftime('%Y%m%d')}0000&endDateTime={end_dt.strftime('%Y%m%d')}0000"
            )
            c_resp = await client.get(chart_url, timeout=6.0)
            if c_resp.status_code == 200:
                rows = c_resp.json()
                if isinstance(rows, list):
                    for row in rows[-22:]:
                        c = _safe_float(row.get("closePrice"))
                        ld = str(row.get("localDate") or "")
                        if c is not None:
                            date_lbl = f"{ld[4:6]}/{ld[6:8]}" if len(ld) == 8 else ld
                            sparkline.append({"date": date_lbl, "close": round(c, 2)})
        except Exception:
            pass

    return {
        "reuters_code": reuters_code,
        "price": round(price, 2) if price is not None else None,
        "previous_close": prev_close,
        "change": round(change, 2) if change is not None else None,
        "change_pct": round(change_pct, 2) if change_pct is not None else None,
        "market_status": market_status,
        "extended": extended,
        "traded_at": basic.get("localTradedAt") or "",
        "kr_name": basic.get("stockName") or "",
        "name": basic.get("stockNameEng") or "",
        "sparkline": sparkline,
    }


def _parse_naver_dt(dt_str: str) -> datetime:
    s = re.sub(r"[^0-9]", "", str(dt_str or ""))
    kst = timezone(timedelta(hours=9))
    try:
        if len(s) >= 14:
            return datetime.strptime(s[:14], "%Y%m%d%H%M%S").replace(tzinfo=kst).astimezone(timezone.utc)
        if len(s) >= 12:
            return datetime.strptime(s[:12], "%Y%m%d%H%M").replace(tzinfo=kst).astimezone(timezone.utc)
    except Exception:
        pass
    return datetime.now(timezone.utc)


async def _fetch_naver_korean_news(
    client: httpx.AsyncClient,
    reuters_code: str,
    symbol: str,
    kr_name: str = "",
    en_name: str = "",
) -> list[dict[str, Any]]:
    """Fetch professionally written/translated Korean financial news WITH real article body summaries."""
    if not reuters_code:
        return []

    keywords = [k.lower() for k in [symbol, kr_name, (en_name.split()[0] if en_name else "")] if k and len(k) >= 2]

    def relevance_score(title: str, body: str) -> int:
        blob = f"{title} {body}".lower()
        score = 0
        for kw in keywords:
            if kw in title.lower():
                score += 3
            elif kw in blob:
                score += 1
        return score

    async def get_world() -> list[dict[str, Any]]:
        try:
            url = f"https://api.stock.naver.com/news/worldStock/{quote_plus(reuters_code)}?pageSize=12&page=1"
            resp = await client.get(url, timeout=6.0)
            if resp.status_code != 200:
                return []
            rows = resp.json()
            if not isinstance(rows, list):
                return []
            out: list[dict[str, Any]] = []
            for x in rows:
                title = _clean_html(x.get("tit") or "")
                body = _clean_html(x.get("subcontent") or "")
                if not title or len(body) < 25:
                    continue
                oid = str(x.get("oid") or "fnGuide")
                aid = str(x.get("aid") or "")
                office = (x.get("ohnm") or "해외 외신").strip()
                dt = _parse_naver_dt(x.get("dt") or "")
                link = (
                    f"https://m.stock.naver.com/worldstock/stock/{quote_plus(reuters_code)}/news/worldnews/{aid}/{oid}"
                    if aid
                    else f"https://m.stock.naver.com/worldstock/stock/{quote_plus(reuters_code)}/news"
                )
                out.append(
                    {
                        "id": _make_id("nvw", f"{symbol}:{aid}:{title}"),
                        "category": "news",
                        "source": f"{office} (외신 전문번역)",
                        "source_badge": "외신 번역",
                        "title": title,
                        "snippet": body[:320],
                        "url": link,
                        "published_at": dt.isoformat(),
                        "published_label": format_relative_kr(dt),
                        "sentiment": _guess_sentiment(f"{title} {body}", "news"),
                        "_rel": relevance_score(title, body),
                    }
                )
            return out
        except Exception:
            return []

    async def get_domestic() -> list[dict[str, Any]]:
        try:
            url = f"https://m.stock.naver.com/api/news/stock/{quote_plus(reuters_code)}?pageSize=12&page=1"
            resp = await client.get(url, timeout=6.0)
            if resp.status_code != 200:
                return []
            groups = resp.json()
            if not isinstance(groups, list):
                return []
            out: list[dict[str, Any]] = []
            for grp in groups:
                for x in grp.get("items") or []:
                    title = _clean_html(x.get("titleFull") or x.get("title") or "")
                    body = _clean_html(x.get("body") or "")
                    if not title or len(body) < 25:
                        continue
                    office = (x.get("officeName") or "국내 언론").strip()
                    oid = str(x.get("officeId") or "")
                    aid = str(x.get("articleId") or "")
                    dt = _parse_naver_dt(x.get("datetime") or "")
                    link = (
                        f"https://n.news.naver.com/mnews/article/{oid}/{aid}"
                        if (oid and aid)
                        else f"https://m.stock.naver.com/worldstock/stock/{quote_plus(reuters_code)}/news"
                    )
                    out.append(
                        {
                            "id": _make_id("nvm", f"{symbol}:{oid}:{aid}"),
                            "category": "news",
                            "source": office,
                            "source_badge": "국내 보도",
                            "title": title,
                            "snippet": body[:320],
                            "url": link,
                            "published_at": dt.isoformat(),
                            "published_label": format_relative_kr(dt),
                            "sentiment": _guess_sentiment(f"{title} {body}", "news"),
                            "_rel": relevance_score(title, body),
                        }
                    )
            return out
        except Exception:
            return []

    world_items, dom_items = await asyncio.gather(get_world(), get_domestic())
    combined = world_items + dom_items
    # Prefer stock-relevant items first, then newest
    relevant = [it for it in combined if it.get("_rel", 0) > 0]
    chosen = relevant if len(relevant) >= 4 else combined
    chosen.sort(key=lambda x: (x.get("_rel", 0) > 0, x.get("published_at", "")), reverse=True)
    for it in chosen:
        it.pop("_rel", None)
    return chosen[:8]


async def _enrich_missing_snippets(client: httpx.AsyncClient, items: list[dict[str, Any]], max_fetch: int = 8) -> None:
    """Fetch real og:description / meta description / lead paragraph for English articles missing a body snippet."""
    targets = [
        it
        for it in items
        if not (it.get("snippet") or "").strip()
        and (it.get("url") or "").startswith("http")
        and "news.google.com/rss/articles" not in (it.get("url") or "")
        and "news.google.com/search" not in (it.get("url") or "")
    ][:max_fetch]
    if not targets:
        return

    sem = asyncio.Semaphore(5)

    async def fetch_one(it: dict[str, Any]) -> None:
        async with sem:
            try:
                resp = await client.get(it["url"], timeout=3.0)
                if resp.status_code != 200 or "text/html" not in (resp.headers.get("content-type") or ""):
                    return
                soup = BeautifulSoup(resp.text[:80000], "html.parser")
                desc = ""
                for sel in (
                    'meta[property="og:description"]',
                    'meta[name="description"]',
                    'meta[name="twitter:description"]',
                ):
                    tag = soup.select_one(sel)
                    if tag and tag.get("content"):
                        cand = _clean_html(tag.get("content"))
                        if len(cand) >= 40 and cand.lower()[:30] != (it.get("title") or "").lower()[:30]:
                            desc = cand
                            break
                if not desc:
                    for p in soup.select("article p, main p, p")[:6]:
                        txt = _clean_html(p.get_text(" ", strip=True))
                        if len(txt) >= 65 and not any(
                            bad in txt.lower() for bad in ("cookie", "subscribe", "sign in", "javascript")
                        ):
                            desc = txt
                            break
                if desc:
                    it["snippet"] = desc[:300]
            except Exception:
                pass

    await asyncio.gather(*(fetch_one(it) for it in targets))


def _compute_session_state(market_status: str, extended: dict[str, Any] | None) -> str:
    if market_status == "OPEN":
        return "regular"
    if extended and extended.get("status") == "OPEN":
        sess = extended.get("session", "")
        if "PRE" in sess:
            return "pre"
        if "AFTER" in sess or "POST" in sess:
            return "after"
    return "closed"


async def _fetch_yahoo_live_prepost(client: httpx.AsyncClient, symbol: str) -> dict[str, Any]:
    """Fallback live regular + pre/after-hours quote from Yahoo v8 chart (includePrePost=true)."""
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{quote_plus(symbol)}?range=1d&interval=1m&includePrePost=true"
        try:
            resp = await client.get(url, timeout=5.0)
            if resp.status_code != 200:
                continue
            res = ((resp.json().get("chart") or {}).get("result") or [None])[0]
            if not res:
                continue
            meta = res.get("meta") or {}
            reg_price = _safe_float(meta.get("regularMarketPrice"))
            prev_close = _safe_float(meta.get("chartPreviousClose") or meta.get("previousClose"))
            change = round(reg_price - prev_close, 2) if (reg_price is not None and prev_close) else None
            change_pct = round(((reg_price - prev_close) / prev_close) * 100, 2) if (reg_price is not None and prev_close) else None

            periods = meta.get("currentTradingPeriod") or {}
            now_ts = time.time()
            pre_p = periods.get("pre") or {}
            reg_p = periods.get("regular") or {}
            post_p = periods.get("post") or {}

            in_pre = pre_p.get("start", 0) <= now_ts <= pre_p.get("end", 0)
            in_reg = reg_p.get("start", 0) <= now_ts <= reg_p.get("end", 0)
            in_post = post_p.get("start", 0) <= now_ts <= post_p.get("end", 0)

            closes = (((res.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
            timestamps = res.get("timestamp") or []
            last_ext_price = None
            last_ext_ts = None
            for t, c in reversed(list(zip(timestamps, closes))):
                fc = _safe_float(c)
                if fc is not None:
                    last_ext_price = round(fc, 2)
                    last_ext_ts = t
                    break

            market_status = "OPEN" if in_reg else "CLOSE"
            extended = None
            if not in_reg and last_ext_price is not None and reg_price is not None:
                sess = "PRE_MARKET" if in_pre else "AFTER_MARKET"
                ext_status = "OPEN" if (in_pre or in_post) else "CLOSE"
                ext_chg = round(last_ext_price - reg_price, 2)
                ext_pct = round((ext_chg / reg_price) * 100, 2) if reg_price else None
                extended = {
                    "session": sess,
                    "status": ext_status,
                    "price": last_ext_price,
                    "change": ext_chg,
                    "change_pct": ext_pct,
                    "traded_at": datetime.fromtimestamp(last_ext_ts, tz=timezone.utc).isoformat() if last_ext_ts else "",
                }

            return {
                "price": round(reg_price, 2) if reg_price is not None else None,
                "previous_close": round(prev_close, 2) if prev_close is not None else None,
                "change": change,
                "change_pct": change_pct,
                "market_status": market_status,
                "extended": extended,
                "session_state": _compute_session_state(market_status, extended),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            continue
    return {}


_CHART_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

_TF_CONFIG: dict[str, tuple[str, str, bool]] = {
    "5m": ("5d", "5m", True),
    "15m": ("10d", "15m", True),
    "60m": ("1mo", "60m", True),
    "1d": ("2y", "1d", False),
    "1wk": ("5y", "1wk", False),
    "1mo": ("max", "1mo", False),
    "1y": ("max", "1mo", False),  # Aggregated from monthly bars into yearly candles
}


def _aggregate_yearly_candles(monthly: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_year: dict[str, dict[str, Any]] = {}
    for c in monthly:
        yr = str(c["time"])[:4]
        if yr not in by_year:
            by_year[yr] = {
                "time": f"{yr}-01-01",
                "open": c["open"],
                "high": c["high"],
                "low": c["low"],
                "close": c["close"],
                "volume": c["volume"],
            }
        else:
            b = by_year[yr]
            b["high"] = max(b["high"], c["high"])
            b["low"] = min(b["low"], c["low"])
            b["close"] = c["close"]
            b["volume"] += c["volume"]
    return [by_year[y] for y in sorted(by_year.keys())]


async def _fetch_naver_daily_ohlcv_fallback(client: httpx.AsyncClient, symbol: str, tf: str) -> list[dict[str, Any]]:
    """Fallback OHLCV candles from Naver Foreign Stock API if Yahoo v8 is temporarily unavailable."""
    if tf in ("5m", "15m", "60m"):
        return []
    reuters_code = ""
    candidates = [f"{symbol}.O", f"{symbol}.N", f"{symbol}.A"]
    if "-" in symbol:
        u = symbol.replace("-", "_")
        candidates = [f"{u}.N", f"{u}.O"] + candidates
    for code in candidates:
        try:
            r = await client.get(f"https://api.stock.naver.com/stock/{quote_plus(code)}/basic", timeout=4.5)
            if r.status_code == 200 and r.json().get("closePrice"):
                reuters_code = r.json().get("reutersCode") or code
                break
        except Exception:
            continue
    if not reuters_code:
        return []

    period_type = "day" if tf == "1d" else "week" if tf == "1wk" else "month"
    days_back = 730 if tf == "1d" else 1825 if tf == "1wk" else 7300
    end_dt = datetime.now(timezone.utc) + timedelta(days=1)
    start_dt = end_dt - timedelta(days=days_back)
    url = (
        f"https://api.stock.naver.com/chart/foreign/item/{quote_plus(reuters_code)}/{period_type}"
        f"?startDateTime={start_dt.strftime('%Y%m%d')}0000&endDateTime={end_dt.strftime('%Y%m%d')}0000"
    )
    try:
        resp = await client.get(url, timeout=7.0)
        if resp.status_code != 200:
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
        candles: list[dict[str, Any]] = []
        seen_t: set[str] = set()
        for row in rows:
            ld = str(row.get("localDate") or "")
            if len(ld) != 8:
                continue
            t_str = f"{ld[:4]}-{ld[4:6]}-{ld[6:8]}"
            if t_str in seen_t:
                continue
            o = _safe_float(row.get("openPrice"))
            h = _safe_float(row.get("highPrice"))
            l = _safe_float(row.get("lowPrice"))
            c = _safe_float(row.get("closePrice"))
            v = _safe_float(row.get("accumulatedTradingVolume")) or 0.0
            if None in (o, h, l, c):
                continue
            seen_t.add(t_str)
            candles.append(
                {
                    "time": t_str,
                    "open": round(o, 2),
                    "high": round(h, 2),
                    "low": round(l, 2),
                    "close": round(c, 2),
                    "volume": int(v),
                }
            )
        candles.sort(key=lambda x: x["time"])
        return _aggregate_yearly_candles(candles) if tf == "1y" else candles
    except Exception:
        return []


async def fetch_ohlcv_candles(symbol: str, tf: str = "1d") -> dict[str, Any]:
    """Fetch OHLCV candlestick series for intraday (5m/15m/60m), daily, weekly, monthly, and yearly charts."""
    sym = re.sub(r"[^A-Za-z0-9.\-]", "", symbol.upper().strip())[:10]
    if not sym:
        raise ValueError("유효한 티커 심볼이 필요합니다.")
    tf_key = tf if tf in _TF_CONFIG else "1d"
    rng, iv, is_intraday = _TF_CONFIG[tf_key]

    cache_key = f"{sym}:{tf_key}"
    ttl = 45 if is_intraday else 300
    now = time.time()
    if cache_key in _CHART_CACHE:
        cached_at, payload = _CHART_CACHE[cache_key]
        if now - cached_at < ttl:
            return payload

    candles: list[dict[str, Any]] = []
    source = "Yahoo Finance"
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
            url = (
                f"https://{host}/v8/finance/chart/{quote_plus(sym)}"
                f"?range={rng}&interval={iv}&includePrePost={'true' if is_intraday else 'false'}"
            )
            try:
                resp = await client.get(url, timeout=7.0)
                if resp.status_code != 200:
                    continue
                res = ((resp.json().get("chart") or {}).get("result") or [None])[0]
                if not res:
                    continue
                timestamps = res.get("timestamp") or []
                q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
                opens = q.get("open") or []
                highs = q.get("high") or []
                lows = q.get("low") or []
                closes = q.get("close") or []
                vols = q.get("volume") or []

                seen_keys: set[Any] = set()
                for t, o, h, l, c, v in zip(timestamps, opens, highs, lows, closes, vols):
                    fo, fh, fl, fc = _safe_float(o), _safe_float(h), _safe_float(l), _safe_float(c)
                    if None in (fo, fh, fl, fc) or t is None:
                        continue
                    fv = int(_safe_float(v) or 0)
                    if is_intraday:
                        # Shift to KST (+9h) so Lightweight Charts X-axis labels match Korean user's clock
                        t_key: Any = int(t) + 9 * 3600
                    else:
                        dt = datetime.fromtimestamp(int(t), tz=timezone.utc)
                        t_key = dt.strftime("%Y-%m-%d")
                    if t_key in seen_keys:
                        continue
                    seen_keys.add(t_key)
                    candles.append(
                        {
                            "time": t_key,
                            "open": round(fo, 2),
                            "high": round(fh, 2),
                            "low": round(fl, 2),
                            "close": round(fc, 2),
                            "volume": fv,
                        }
                    )
                if candles:
                    break
            except Exception:
                continue

        if candles and tf_key == "1y":
            candles = _aggregate_yearly_candles(candles)

        if not candles:
            candles = await _fetch_naver_daily_ohlcv_fallback(client, sym, tf_key)
            source = "Naver Stock"

    payload = {
        "symbol": sym,
        "tf": tf_key,
        "intraday": is_intraday,
        "source": source,
        "candles": candles,
    }
    if candles:
        _CHART_CACHE[cache_key] = (now, payload)
    return payload


async def fetch_live_quote(symbol: str) -> dict[str, Any]:
    """Ultra-fast live quote fetcher (regular + pre-market + after-hours) without heavy news/AI work."""
    sym = re.sub(r"[^A-Za-z0-9.\-]", "", symbol.upper().strip())[:10]
    if not sym:
        raise ValueError("유효한 티커 심볼이 필요합니다.")

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        # Try Naver Foreign Stock basic (skip chart for maximum speed)
        reuters_candidates = [f"{sym}.O", f"{sym}.N", f"{sym}.A"]
        if "-" in sym:
            u = sym.replace("-", "_")
            reuters_candidates = [f"{u}.N", f"{u}.O", f"{sym}.N"] + reuters_candidates

        naver_quote: dict[str, Any] = {}
        for code in reuters_candidates:
            try:
                resp = await client.get(f"https://api.stock.naver.com/stock/{quote_plus(code)}/basic", timeout=4.5)
                if resp.status_code == 200:
                    basic = resp.json()
                    if basic and basic.get("closePrice"):
                        price = _safe_float(basic.get("closePrice"))
                        change = _safe_float(basic.get("compareToPreviousClosePrice"))
                        change_pct = _safe_float(basic.get("fluctuationsRatio"))
                        cmp_code = str((basic.get("compareToPreviousPrice") or {}).get("code") or "")
                        if cmp_code in ("4", "5"):
                            if change is not None and change > 0:
                                change = -change
                            if change_pct is not None and change_pct > 0:
                                change_pct = -change_pct
                        market_status = str(basic.get("marketStatus") or "").upper()
                        extended = None
                        over = basic.get("overMarketPriceInfo")
                        if isinstance(over, dict) and over.get("overPrice"):
                            over_price = _safe_float(over.get("overPriceRaw") or over.get("overPrice"))
                            over_chg = _safe_float(over.get("compareToPreviousClosePriceRaw") or over.get("compareToPreviousClosePrice"))
                            over_pct = _safe_float(over.get("fluctuationsRatioRaw") or over.get("fluctuationsRatio"))
                            over_cmp = str((over.get("compareToPreviousPrice") or {}).get("code") or "")
                            if over_cmp in ("4", "5"):
                                if over_chg is not None and over_chg > 0:
                                    over_chg = -over_chg
                                if over_pct is not None and over_pct > 0:
                                    over_pct = -over_pct
                            if over_price is not None:
                                extended = {
                                    "session": str(over.get("tradingSessionType") or "").upper(),
                                    "status": str(over.get("overMarketStatus") or "").upper(),
                                    "price": round(over_price, 2),
                                    "change": round(over_chg, 2) if over_chg is not None else None,
                                    "change_pct": round(over_pct, 2) if over_pct is not None else None,
                                    "traded_at": over.get("localTradedAt") or "",
                                }
                        naver_quote = {
                            "symbol": sym,
                            "price": round(price, 2) if price is not None else None,
                            "previous_close": round(price - change, 2) if (price is not None and change is not None) else None,
                            "change": round(change, 2) if change is not None else None,
                            "change_pct": round(change_pct, 2) if change_pct is not None else None,
                            "market_status": market_status,
                            "extended": extended,
                            "session_state": _compute_session_state(market_status, extended),
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                        }
                        break
            except Exception:
                continue

        if naver_quote:
            return naver_quote

        # Fallback: Yahoo v8 live pre/post chart
        yf_live = await _fetch_yahoo_live_prepost(client, sym)
        if yf_live:
            yf_live["symbol"] = sym
            return yf_live

    return {"symbol": sym, "price": None, "session_state": "closed", "updated_at": datetime.now(timezone.utc).isoformat()}


async def _fetch_yahoo_chart_v8(client: httpx.AsyncClient, symbol: str) -> dict[str, Any]:
    """Lightweight Yahoo v8 chart endpoint fallback for price, 52W range, and 1mo sparkline."""
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{quote_plus(symbol)}?range=1mo&interval=1d"
        try:
            resp = await client.get(url, timeout=6.0)
            if resp.status_code != 200:
                continue
            res = ((resp.json().get("chart") or {}).get("result") or [None])[0]
            if not res:
                continue
            meta = res.get("meta") or {}
            ts = res.get("timestamp") or []
            closes = (((res.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
            sparkline: list[dict[str, Any]] = []
            for t, c in zip(ts, closes):
                fc = _safe_float(c)
                if fc is not None:
                    dt = datetime.fromtimestamp(t, tz=timezone.utc)
                    sparkline.append({"date": dt.strftime("%m/%d"), "close": round(fc, 2)})
            price = _safe_float(meta.get("regularMarketPrice"))
            prev_close = _safe_float(meta.get("chartPreviousClose") or meta.get("previousClose"))
            if price is None and sparkline:
                price = sparkline[-1]["close"]
            if len(sparkline) >= 2 and (prev_close is None or prev_close == price):
                prev_close = sparkline[-2]["close"]
            change = round(price - prev_close, 2) if (price is not None and prev_close) else None
            change_pct = round(((price - prev_close) / prev_close) * 100, 2) if (price is not None and prev_close) else None
            return {
                "price": round(price, 2) if price is not None else None,
                "previous_close": round(prev_close, 2) if prev_close is not None else None,
                "change": change,
                "change_pct": change_pct,
                "week52_high": _safe_float(meta.get("fiftyTwoWeekHigh")),
                "week52_low": _safe_float(meta.get("fiftyTwoWeekLow")),
                "sparkline": sparkline[-22:],
            }
        except Exception:
            continue
    return {}


async def _fetch_finviz(client: httpx.AsyncClient, symbol: str) -> dict[str, Any]:
    """Cloud-proof Finviz parser for price, market cap, Wall Street target price, consensus & analyst ratings."""
    url = f"https://finviz.com/quote.ashx?t={quote_plus(symbol)}"
    try:
        resp = await client.get(url, timeout=8.0)
        if resp.status_code != 200 or "snapshot-table2" not in resp.text:
            return {}
        soup = BeautifulSoup(resp.text, "html.parser")
        kv: dict[str, str] = {}
        tds = soup.select("table.snapshot-table2 td")
        for i in range(0, len(tds) - 1, 2):
            k = tds[i].get_text(strip=True)
            v = tds[i + 1].get_text(strip=True)
            if k:
                kv[k] = v

        price = _safe_float(kv.get("Price"))
        prev_close = _safe_float(kv.get("Prev Close"))
        change = round(price - prev_close, 2) if (price is not None and prev_close) else None
        change_pct = round(((price - prev_close) / prev_close) * 100, 2) if (price is not None and prev_close) else None
        target_mean = _safe_float(kv.get("Target Price"))
        recom_score = _safe_float(kv.get("Recom"))
        market_cap = _parse_market_cap_str(kv.get("Market Cap"))

        # Parse 52W High/Low if present
        w52_high = None
        w52_low = None
        w52_range = kv.get("52W Range") or ""
        if "-" in w52_range:
            parts = w52_range.split("-")
            if len(parts) == 2:
                w52_low = _safe_float(parts[0])
                w52_high = _safe_float(parts[1])

        # Sector from breadcrumb links
        sector = ""
        sec_links = soup.select("a.tab-link[href*='f=sec_']")
        if sec_links:
            sector = sec_links[0].get_text(strip=True)

        # Parse recent analyst ratings table (tr.styled-row)
        analyst_items: list[dict[str, Any]] = []
        for tr in soup.select("tr.styled-row")[:10]:
            cols = tr.select("td")
            if len(cols) < 4:
                continue
            date_txt = cols[0].get_text(strip=True)
            action_txt = cols[1].get_text(strip=True)
            # Clean firm name (strip single-letter avatar span if present)
            firm_td = cols[2]
            firm_link = firm_td.find("a")
            if firm_link:
                firm = firm_link.get_text(strip=True)
            else:
                raw_firm = firm_td.get_text(strip=True)
                # Strip duplicated leading initial from Finviz avatar badge (e.g. "SStoneX" -> "StoneX")
                if len(raw_firm) >= 3 and raw_firm[0].isupper() and raw_firm[1].isupper() and raw_firm[0] == raw_firm[1]:
                    firm = raw_firm[1:]
                else:
                    firm = raw_firm
            grade_txt = cols[3].get_text(" ", strip=True)
            pt_txt = cols[4].get_text(" ", strip=True) if len(cols) >= 5 else ""

            if not firm or not date_txt:
                continue

            from_grade = ""
            to_grade = grade_txt
            if "→" in grade_txt:
                gp = [g.strip() for g in grade_txt.split("→", 1)]
                from_grade, to_grade = gp[0], gp[1]
            elif "->" in grade_txt:
                gp = [g.strip() for g in grade_txt.split("->", 1)]
                from_grade, to_grade = gp[0], gp[1]

            prior_pt = None
            curr_pt = None
            pt_nums = re.findall(r"\$?(\d+(?:\.\d+)?)", pt_txt)
            if len(pt_nums) >= 2:
                prior_pt = _safe_float(pt_nums[0])
                curr_pt = _safe_float(pt_nums[1])
            elif len(pt_nums) == 1:
                curr_pt = _safe_float(pt_nums[0])
            curr_pt = curr_pt if (curr_pt and curr_pt > 0) else None
            prior_pt = prior_pt if (prior_pt and prior_pt > 0) else None

            dt = _parse_datetime(date_txt)
            analyst_items.append(
                _build_analyst_item(
                    symbol=symbol,
                    dt=dt,
                    firm=firm,
                    action=action_txt,
                    from_grade=from_grade,
                    to_grade=to_grade,
                    curr_pt=curr_pt,
                    prior_pt=prior_pt,
                    prefix="fv",
                )
            )

        return {
            "price": round(price, 2) if price is not None else None,
            "previous_close": round(prev_close, 2) if prev_close is not None else None,
            "change": change,
            "change_pct": change_pct,
            "market_cap": market_cap,
            "target_mean": target_mean,
            "recommendation_key": _recom_score_to_key(recom_score),
            "week52_high": w52_high,
            "week52_low": w52_low,
            "sector": sector,
            "analyst_items": analyst_items,
        }
    except Exception:
        return {}


async def _fetch_google_news_rss(
    client: httpx.AsyncClient,
    query: str,
    category: str,
    badge: str,
    limit: int = 8,
    lang: str = "en",
) -> list[dict[str, Any]]:
    if lang == "ko":
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=ko&gl=KR&ceid=KR:ko"
    else:
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"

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
            # Google News RSS summary usually repeats "<title> <source>"; discard if redundant
            norm_t = re.sub(r"[^a-z0-9가-힣]", "", title.lower())
            norm_s = re.sub(r"[^a-z0-9가-힣]", "", summary.lower())
            if not norm_s or norm_s.startswith(norm_t[:24]) or len(norm_s) <= len(norm_t) + 20:
                summary = ""
            dt = _parse_datetime(entry.get("published") or entry.get("updated"))
            items.append(
                {
                    "id": _make_id(f"gn_{lang}_{category}", f"{title}:{source}"),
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
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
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

    return await _fetch_google_news_rss(
        client,
        f'site:stocktwits.com/news-articles "{symbol}" when:14d',
        category="sns",
        badge="Stocktwits",
        limit=6,
    )


async def _get_apewisdom_map(client: httpx.AsyncClient) -> dict[str, dict[str, Any]]:
    global _APEWISDOM_CACHE
    now = time.time()
    cached_at, mapping = _APEWISDOM_CACHE
    if mapping and (now - cached_at) < APEWISDOM_TTL_SECONDS:
        return mapping

    result: dict[str, dict[str, Any]] = {}
    try:
        responses = await asyncio.gather(
            client.get("https://apewisdom.io/api/v1.0/filter/all-stocks/page/1", timeout=6.0),
            client.get("https://apewisdom.io/api/v1.0/filter/all-stocks/page/2", timeout=6.0),
            return_exceptions=True,
        )
        for resp in responses:
            if isinstance(resp, httpx.Response) and resp.status_code == 200:
                for row in resp.json().get("results") or []:
                    tk = (row.get("ticker") or "").upper()
                    if tk and tk not in result:
                        result[tk] = row
        if result:
            _APEWISDOM_CACHE = (now, result)
    except Exception:
        pass
    return result


async def _fetch_reddit(client: httpx.AsyncClient, symbol: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    # 1. Cloud-proof Reddit mention tracker via ApeWisdom (r/wallstreetbets, r/stocks, r/investing)
    ape_map = await _get_apewisdom_map(client)
    ape_row = ape_map.get(symbol)
    if ape_row:
        rank = ape_row.get("rank")
        rank_24h = ape_row.get("rank_24h_ago")
        mentions = ape_row.get("mentions") or 0
        mentions_24h = ape_row.get("mentions_24h_ago") or 0
        upvotes = ape_row.get("upvotes") or 0
        rank_diff = (rank_24h - rank) if (rank and rank_24h) else 0
        trend_txt = (
            f"전일 대비 {rank_diff}계단 급상승" if rank_diff > 0
            else f"전일 대비 {abs(rank_diff)}계단 하락" if rank_diff < 0
            else "전일과 유사한 관심도 유지"
        )
        ko_title = f"Reddit 투자 커뮤니티 화제도 전체 {rank}위 · 24시간 언급 {mentions}회"
        ko_summary = (
            f"r/wallstreetbets·r/stocks 등 미국 주식 레딧 커뮤니티에서 최근 24시간 동안 "
            f"{symbol}가 {mentions}회 언급(추천수 {upvotes:,})되며 인기 {rank}위({trend_txt})를 기록 중입니다."
        )
        sentiment = "bullish" if (mentions > mentions_24h and rank_diff >= 0) else "rumor"
        items.append(
            {
                "id": _make_id("rdape", f"{symbol}:{rank}:{mentions}"),
                "category": "sns",
                "source": f"Reddit 트렌드 (👍{upvotes:,} · 💬{mentions})",
                "source_badge": "Reddit",
                "title": ko_title,
                "snippet": ko_summary,
                "url": f"https://www.reddit.com/search/?q={quote_plus(f'{symbol} stock')}&sort=new&t=week",
                "published_at": datetime.now(timezone.utc).isoformat(),
                "published_label": "실시간 집계",
                "sentiment": sentiment,
            }
        )

    # 2. Try PullPush Reddit submission search
    async def fetch_pullpush_sub(sub_name: str) -> list[dict[str, Any]]:
        url = (
            f"https://api.pullpush.io/reddit/search/submission/"
            f"?q={quote_plus(symbol)}&subreddit={sub_name}&size=4&sort=desc&sort_type=created_utc"
        )
        try:
            resp = await client.get(url, headers={"User-Agent": USER_AGENT}, timeout=6.0)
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
    except Exception:
        pass

    # 3. Cloud fallback: Google News RSS articles covering Reddit discussions of this stock
    if len(items) < 2:
        rd_news = await _fetch_google_news_rss(
            client,
            f'"{symbol}" (reddit OR wallstreetbets) stock when:30d',
            category="sns",
            badge="Reddit",
            limit=4,
        )
        items.extend(rd_news)

    return items[:8]


def _dedupe_items(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    seen_titles: set[str] = set()
    result: list[dict[str, Any]] = []
    sorted_items = sorted(items, key=lambda x: x.get("published_at", ""), reverse=True)
    for item in sorted_items:
        norm = re.sub(r"[^a-z0-9가-힣]", "", (item.get("title") or "").lower())[:42]
        if not norm or norm in seen_titles:
            continue
        seen_titles.add(norm)
        result.append(item)
        if len(result) >= limit:
            break
    return result


_OVERVIEW_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_GENERIC_MACRO_WORDS = ("유럽 증시", "인도 루피", "주간증시전망", "뉴욕증시", "아시아 증시", "코스피", "코스닥", "환율")


def _pick_company_focused_candidates(
    items: list[dict[str, Any]],
    symbol: str,
    kr_name: str,
    en_name: str,
) -> list[dict[str, Any]]:
    """Rank articles strictly by how directly they are about THIS company."""
    en_first = ""
    for tok in re.split(r"[\s,.\-]+", en_name or ""):
        if len(tok) >= 3 and tok.lower() not in ("the", "inc", "corp", "corporation", "company", "holdings", "group"):
            en_first = tok.lower()
            break
    sym_low = symbol.lower()
    kr_low = (kr_name or "").strip().lower()
    # Common Korean CEO / brand aliases for mega-caps
    extra_aliases = {
        "NVDA": ["엔비디아", "젠슨 황", "nvidia"],
        "TSLA": ["테슬라", "일론 머스크", "머스크", "tesla"],
        "AAPL": ["애플", "아이폰", "팀 쿡", "apple"],
        "MSFT": ["마이크로소프트", "마소", "microsoft"],
        "AMZN": ["아마존", "aws", "amazon"],
        "GOOGL": ["구글", "알파벳", "제미나이", "alphabet", "google"],
        "META": ["메타", "저커버그", "meta"],
        "KO": ["코카콜라", "coca-cola", "coca cola"],
        "PG": ["프록터", "p&g", "procter"],
        "MA": ["마스터카드", "mastercard"],
        "V": ["비자", "visa"],
    }.get(symbol, [])

    kws = [k for k in dict.fromkeys([kr_low, en_first, *extra_aliases]) if k and len(k) >= 2]

    scored: list[tuple[int, str, dict[str, Any]]] = []
    for it in items:
        title = (it.get("title") or "").strip()
        snip = (it.get("snippet") or "").strip()
        t_low = title.lower()
        b_low = f"{title} {snip}".lower()

        score = 0
        # Exact ticker word match in title
        if len(sym_low) >= 2 and re.search(rf"\b{re.escape(sym_low)}\b", t_low):
            score += 12
        for kw in kws:
            if kw in t_low:
                score += 12
                break
            elif kw in b_low:
                score += 4

        if len(snip) >= 45:
            score += 8
        if len(re.findall(r"[가-힣]", title)) >= 4:
            score += 3
        if any(m in title for m in _GENERIC_MACRO_WORDS) and score < 12:
            score -= 6

        scored.append((score, it.get("published_at") or "", it))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [x[2] for x in scored[:5]]


async def fetch_stock_overview(symbol: str, force_refresh: bool = False) -> dict[str, Any]:
    """Ultra-fast overview fetcher (price, pre/after-hours, chart, consensus, TP, and #1 company issue)."""
    sym = re.sub(r"[^A-Za-z0-9.\-]", "", symbol.upper().strip())[:10]
    if not sym:
        raise ValueError("유효한 티커 심볼을 입력해 주세요.")

    now = time.time()
    if not force_refresh and sym in _OVERVIEW_CACHE:
        cached_at, payload = _OVERVIEW_CACHE[sym]
        if now - cached_at < CACHE_TTL_SECONDS:
            return payload

    kr_alias = _KR_NAME_BY_SYMBOL.get(sym, "")
    pop = next((s for s in POPULAR_STOCKS if s["symbol"] == sym), None)
    default_name = pop["name"] if pop else sym
    en_query = f'"{sym}" "{default_name.split()[0]}" when:7d' if default_name != sym else f'"{sym}" stock when:7d'

    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    ) as client:
        naver_task = _fetch_naver_stock(client, sym)
        finviz_task = _fetch_finviz(client, sym)
        yf_chart_task = _fetch_yahoo_chart_v8(client, sym)
        en_news_task = _fetch_google_news_rss(
            client, en_query, category="news", badge="최신 뉴스", limit=5, lang="en"
        )
        naver_data, finviz_data, yf_chart, en_news = await asyncio.gather(
            naver_task, finviz_task, yf_chart_task, en_news_task
        )

        # Fetch Naver Korean/Reuters news (fast ~0.4s) using resolved reuters_code
        reuters_code = naver_data.get("reuters_code") or f"{sym}.O"
        kr_name = naver_data.get("kr_name") or kr_alias
        en_name = naver_data.get("name") or default_name
        naver_news = await _fetch_naver_korean_news(
            client, reuters_code, sym, kr_name=kr_name, en_name=en_name
        )

    quote: dict[str, Any] = {
        "symbol": sym,
        "name": en_name,
        "kr_name": kr_name,
        "price": None,
        "previous_close": None,
        "change": None,
        "change_pct": None,
        "currency": "USD",
        "market_cap": None,
        "day_high": None,
        "day_low": None,
        "week52_high": None,
        "week52_low": None,
        "sector": "",
        "industry": "",
        "target_mean": None,
        "target_high": None,
        "target_low": None,
        "recommendation_key": "",
        "analyst_count": 0,
        "sparkline": [],
        "market_status": "",
        "extended": None,
        "yahoo_url": f"https://finance.yahoo.com/quote/{sym}/",
    }

    for src in (naver_data, finviz_data, yf_chart):
        if not src:
            continue
        if quote["price"] is None and src.get("price") is not None:
            quote["price"] = src["price"]
            quote["previous_close"] = src.get("previous_close")
            quote["change"] = src.get("change")
            quote["change_pct"] = src.get("change_pct")
        if not quote["sparkline"] and src.get("sparkline"):
            quote["sparkline"] = src["sparkline"]
        if quote["market_cap"] is None and src.get("market_cap") is not None:
            quote["market_cap"] = src["market_cap"]
        if quote["target_mean"] is None and src.get("target_mean") is not None:
            quote["target_mean"] = src["target_mean"]
        if not quote["recommendation_key"] and src.get("recommendation_key"):
            quote["recommendation_key"] = src["recommendation_key"]
        if quote["week52_high"] is None and src.get("week52_high") is not None:
            quote["week52_high"] = src["week52_high"]
        if quote["week52_low"] is None and src.get("week52_low") is not None:
            quote["week52_low"] = src["week52_low"]
        if not quote["sector"] and src.get("sector"):
            quote["sector"] = src["sector"]
        if not quote["market_status"] and src.get("market_status"):
            quote["market_status"] = src["market_status"]
        if not quote["extended"] and src.get("extended"):
            quote["extended"] = src["extended"]

    quote["session_state"] = _compute_session_state(
        quote.get("market_status") or "",
        quote.get("extended"),
    )

    candidates = _pick_company_focused_candidates(
        naver_news + en_news, sym, quote["kr_name"], quote["name"]
    )

    payload = {
        "symbol": sym,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "quote": quote,
        "top_candidates": candidates,
        "sources_status": {
            "yahoo_finance": bool(quote.get("price") is not None),
            "google_news": bool(naver_news or en_news),
            "stocktwits": False,
            "reddit": False,
        },
    }
    _OVERVIEW_CACHE[sym] = (now, payload)
    return payload


async def fetch_stock_bundle(symbol: str, force_refresh: bool = False) -> dict[str, Any]:
    sym = re.sub(r"[^A-Za-z0-9.\-]", "", symbol.upper().strip())[:10]
    if not sym:
        raise ValueError("유효한 티커 심볼을 입력해 주세요.")

    now = time.time()
    if not force_refresh and sym in _CACHE:
        cached_at, payload = _CACHE[sym]
        if now - cached_at < CACHE_TTL_SECONDS:
            return payload

    kr_alias = _KR_NAME_BY_SYMBOL.get(sym, "")
    kr_news_query = f'"{sym}" OR "{kr_alias}" 주가 when:7d' if kr_alias else f'"{sym}" 미국주식 when:14d'

    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    ) as client:
        yf_task = asyncio.to_thread(_fetch_yfinance_sync, sym)
        naver_task = _fetch_naver_stock(client, sym)
        yf_chart_task = _fetch_yahoo_chart_v8(client, sym)
        finviz_task = _fetch_finviz(client, sym)
        news_rss_task = _fetch_google_news_rss(
            client, f"{sym} stock when:7d", category="news", badge="최신 뉴스", limit=6, lang="en"
        )
        kr_news_rss_task = _fetch_google_news_rss(
            client, kr_news_query, category="news", badge="국내 보도", limit=5, lang="ko"
        )
        sns_rumor_rss_task = _fetch_google_news_rss(
            client,
            f'"{sym}" (rumor OR leak OR speculation OR reddit OR twitter OR "X.com" OR "social media" OR buzz) -ETF when:14d',
            category="sns",
            badge="X·SNS 루머",
            limit=5,
            lang="en",
        )
        analyst_rss_task = _fetch_google_news_rss(
            client,
            f'"{sym}" (analyst OR upgrade OR downgrade OR "price target" OR overweight OR outperform) when:14d',
            category="analyst",
            badge="애널리스트 뉴스",
            limit=5,
            lang="en",
        )
        stocktwits_task = _fetch_stocktwits(client, sym)
        reddit_task = _fetch_reddit(client, sym)

        (
            yf_data,
            naver_data,
            yf_chart,
            finviz_data,
            news_rss,
            kr_news_rss,
            sns_rumor_rss,
            analyst_rss,
            st_items,
            rd_items,
        ) = await asyncio.gather(
            yf_task,
            naver_task,
            yf_chart_task,
            finviz_task,
            news_rss_task,
            kr_news_rss_task,
            sns_rumor_rss_task,
            analyst_rss_task,
            stocktwits_task,
            reddit_task,
        )

        # Fetch rich Naver Korean/Reuters news (with real article bodies!) using resolved reuters_code
        naver_news = await _fetch_naver_korean_news(
            client,
            naver_data.get("reuters_code") or f"{sym}.O",
            sym,
            kr_name=naver_data.get("kr_name") or kr_alias,
            en_name=naver_data.get("name") or "",
        )
        # Fetch real article meta descriptions for English Yahoo/Stocktwits articles missing snippets
        await _enrich_missing_snippets(client, yf_data["yf_news"][:6] + st_items[:4], max_fetch=8)

    # Merge quote cleanly: Yahoo Finance -> Naver Foreign Stock -> Finviz -> Yahoo Chart v8
    quote = dict(yf_data["quote"])
    for fallback in (naver_data, finviz_data, yf_chart):
        if not fallback:
            continue
        if quote.get("price") is None and fallback.get("price") is not None:
            quote["price"] = fallback["price"]
            quote["previous_close"] = fallback.get("previous_close")
            quote["change"] = fallback.get("change")
            quote["change_pct"] = fallback.get("change_pct")
        if not quote.get("sparkline") and fallback.get("sparkline"):
            quote["sparkline"] = fallback["sparkline"]
        if not quote.get("kr_name") and fallback.get("kr_name"):
            quote["kr_name"] = fallback["kr_name"]
        if (not quote.get("name") or quote.get("name") == sym) and fallback.get("name"):
            quote["name"] = fallback["name"]
        if quote.get("market_cap") is None and fallback.get("market_cap") is not None:
            quote["market_cap"] = fallback["market_cap"]
        if quote.get("target_mean") is None and fallback.get("target_mean") is not None:
            quote["target_mean"] = fallback["target_mean"]
        if not quote.get("recommendation_key") and fallback.get("recommendation_key"):
            quote["recommendation_key"] = fallback["recommendation_key"]
        if quote.get("week52_high") is None and fallback.get("week52_high") is not None:
            quote["week52_high"] = fallback["week52_high"]
        if quote.get("week52_low") is None and fallback.get("week52_low") is not None:
            quote["week52_low"] = fallback["week52_low"]
        if not quote.get("sector") and fallback.get("sector"):
            quote["sector"] = fallback["sector"]
        if not quote.get("market_status") and fallback.get("market_status"):
            quote["market_status"] = fallback["market_status"]
        if not quote.get("extended") and fallback.get("extended"):
            quote["extended"] = fallback["extended"]

    # Always prefer Naver live regular price if regular market is currently OPEN
    if naver_data and naver_data.get("price") is not None:
        if naver_data.get("market_status") == "OPEN" or quote.get("price") is None:
            quote["price"] = naver_data["price"]
            quote["change"] = naver_data.get("change")
            quote["change_pct"] = naver_data.get("change_pct")
        if naver_data.get("extended"):
            quote["extended"] = naver_data["extended"]
        if naver_data.get("market_status"):
            quote["market_status"] = naver_data["market_status"]

    quote["session_state"] = _compute_session_state(
        quote.get("market_status") or "",
        quote.get("extended"),
    )

    # Merge news: prioritize rich Korean/Reuters articles WITH real body summaries, plus top US breaking news
    rich_news = naver_news[:6] + [n for n in yf_data["yf_news"] if n.get("snippet")][:4]
    fallback_news = yf_data["yf_news"] + kr_news_rss[:3] + news_rss[:4]
    news_items = _dedupe_items(rich_news + fallback_news, limit=10)
    sns_items = _dedupe_items(rd_items + st_items + sns_rumor_rss, limit=12)

    # Merge structured analyst ratings (Yahoo + Finviz fallback!) then analyst news
    analyst_structured = yf_data["analyst_items"] or (finviz_data.get("analyst_items") or [])
    analyst_news = _dedupe_items(analyst_rss, limit=5)
    analyst_items = analyst_structured[:8] + analyst_news

    payload = {
        "symbol": sym,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "quote": quote,
        "news": news_items,
        "sns": sns_items,
        "analyst": analyst_items,
        "sources_status": {
            "yahoo_finance": bool(quote.get("price") is not None),
            "google_news": bool(news_rss or kr_news_rss or sns_rumor_rss or analyst_rss),
            "stocktwits": bool(st_items),
            "reddit": bool(rd_items),
        },
    }
    _CACHE[sym] = (now, payload)
    return payload


def _norm_search(text: str) -> str:
    return re.sub(r"[\s\-_.'&]+", "", (text or "").lower())


def _normalize_us_symbol(code: str) -> str:
    # e.g. "BRK B" -> "BRK-B", "BRK.B" -> "BRK-B"
    s = re.sub(r"\s+", "-", (code or "").strip().upper())
    if re.fullmatch(r"[A-Z]{1,4}\.[A-B]", s):
        s = s.replace(".", "-")
    return s


async def _search_naver_us_stocks(client: httpx.AsyncClient, query: str) -> list[dict[str, str]]:
    """Query Naver Stock Autocomplete (covers all S&P 500 & thousands of US stocks in Korean)."""
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    queries = [query]
    # Handle Korean compound names like "프록터앤겜블" / "존슨앤존슨" by also checking the first word
    if re.search(r"[가-힣]", query):
        m = re.split(r"앤드|앤|\s+", query)
        if len(m) >= 2 and len(m[0]) >= 2 and m[0] != query:
            queries.append(m[0])

    for q in queries:
        try:
            url = f"https://ac.stock.naver.com/ac?q={quote_plus(q)}&target=stock"
            resp = await client.get(url, timeout=4.5)
            if resp.status_code != 200:
                continue
            for item in resp.json().get("items") or []:
                if (item.get("nationCode") or "").upper() != "USA":
                    continue
                sym = _normalize_us_symbol(item.get("code") or "")
                if not sym or sym in seen:
                    continue
                kr_name = (item.get("name") or "").strip()
                exch = (item.get("typeCode") or "US").upper()
                results.append(
                    {
                        "symbol": sym,
                        "name": kr_name or sym,
                        "kr": kr_name,
                        "exchange": exch,
                    }
                )
                seen.add(sym)
        except Exception:
            continue
        if len(results) >= 6:
            break
    return results


async def _search_yahoo_us_stocks(client: httpx.AsyncClient, query: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    try:
        url = f"https://query2.finance.yahoo.com/v1/finance/search?q={quote_plus(query)}&quotesCount=10&newsCount=0"
        resp = await client.get(url, timeout=4.5)
        if resp.status_code != 200:
            return []
        for item in resp.json().get("quotes") or []:
            sym = _normalize_us_symbol(item.get("symbol") or "")
            qtype = (item.get("quoteType") or "").upper()
            exch = item.get("exchDisp") or item.get("exchange") or ""
            if not sym or sym in seen:
                continue
            if qtype not in ("EQUITY", "ETF"):
                continue
            # Exclude non-US listings (e.g., .KS, .NS, .TO, .F, .BA, .L)
            if "." in sym:
                continue
            results.append(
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
    return results


async def _infer_en_from_korean_query(client: httpx.AsyncClient, query: str) -> str:
    try:
        url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=ko&tl=en&q={quote_plus(query)}"
        resp = await client.get(url, timeout=4.0)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and data:
                en = (data[0][0] if isinstance(data[0], list) else str(data[0])).strip()
                if en and re.search(r"[A-Za-z]", en):
                    return en
    except Exception:
        pass
    return ""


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

    cache_key = q.lower()
    now = time.time()
    if cache_key in _SEARCH_CACHE:
        cached_at, cached_res = _SEARCH_CACHE[cache_key]
        if now - cached_at < SEARCH_CACHE_TTL_SECONDS:
            return cached_res

    q_low = q.lower()
    q_norm = _norm_search(q)
    has_korean = bool(re.search(r"[가-힣]", q))

    # Layer 1: Built-in curated S&P 500 / popular US stock Korean dictionary (space/punctuation insensitive)
    exact_matches: list[dict[str, str]] = []
    partial_matches: list[dict[str, str]] = []
    seen: set[str] = set()
    for s in POPULAR_STOCKS:
        sym = s["symbol"]
        kr_tokens = s["kr"].split()
        kr_norm_all = _norm_search(s["kr"])
        name_norm = _norm_search(s["name"])
        sym_norm = _norm_search(sym)

        is_exact = (
            q_norm == sym_norm
            or any(q_norm == _norm_search(tok) for tok in kr_tokens)
        )
        is_partial = (
            q_norm in sym_norm
            or q_norm in kr_norm_all
            or q_norm in name_norm
            or q_low in s["name"].lower()
        )
        if is_exact or is_partial:
            entry = {
                "symbol": sym,
                "name": s["name"],
                "kr": kr_tokens[0],
                "exchange": s["exchange"],
            }
            if is_exact:
                exact_matches.append(entry)
            else:
                partial_matches.append(entry)
            seen.add(sym)

    merged = exact_matches + partial_matches

    # Layer 2 & 3: Live Naver US Stock Korean Autocomplete + Yahoo Finance (+ Korean->English inference)
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        tasks = [_search_naver_us_stocks(client, q)]
        if re.search(r"[A-Za-z0-9]", q):
            tasks.append(_search_yahoo_us_stocks(client, q))
        else:
            tasks.append(asyncio.sleep(0, result=[]))

        if has_korean and len(merged) < 4:
            tasks.append(_infer_en_from_korean_query(client, q))
        else:
            tasks.append(asyncio.sleep(0, result=""))

        naver_res, yahoo_res, inferred_en = await asyncio.gather(*tasks)

        inferred_yahoo: list[dict[str, str]] = []
        if inferred_en and isinstance(inferred_en, str):
            inferred_yahoo = await _search_yahoo_us_stocks(client, inferred_en)

    # Merge remote results without duplicates, enriching Korean name if available
    by_symbol: dict[str, dict[str, str]] = {item["symbol"]: item for item in merged}
    for group in (naver_res, yahoo_res, inferred_yahoo):
        for item in group:
            sym = item["symbol"]
            if sym in by_symbol:
                # Prefer real English company name over duplicated Korean name if Yahoo provided it
                if item.get("name") and re.search(r"[A-Za-z]", item["name"]) and not re.search(r"[A-Za-z]", by_symbol[sym].get("name", "")):
                    by_symbol[sym]["name"] = item["name"]
                if item.get("kr") and not by_symbol[sym].get("kr"):
                    by_symbol[sym]["kr"] = item["kr"]
                continue
            by_symbol[sym] = item
            merged.append(item)

    final_results = merged[:10]
    _SEARCH_CACHE[cache_key] = (now, final_results)
    return final_results
